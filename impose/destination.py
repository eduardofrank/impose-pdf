# Copyright (c) 2026 Eduardo Frank. MIT licensed; see LICENSE.

"""Where the work gets written.

A press file appears under its final name the moment writing starts, and it
grows there for as long as the write takes. Anything watching that folder --
a RIP hot folder, a queue, the next step of a shop's own plumbing -- can
pick it up half written, and a half-written PDF is a file that opens and is
wrong, which is the expensive kind.

So a document is written beside its destination under a temporary name and
moved onto it when it is whole. The move is a rename within one directory,
which is the one filesystem operation that either happened or did not.

A stream is passed through untouched: a caller who handed over a buffer owns
the timing already. So is a device, because ``os.replace`` onto ``/dev/null``
would replace the device.
"""

from __future__ import annotations

import contextlib
import os
import pathlib
import shutil

import pikepdf

from . import DestinationError


def is_pass_through(destination) -> bool:
    """Whether *destination* is written directly rather than moved into place.

    A stream -- anything with ``write`` -- and an existing character device,
    fifo or block device. Everything else is a path this module will write
    beside and rename onto.
    """
    if hasattr(destination, "write"):
        return True
    path = pathlib.Path(destination)
    try:
        return path.is_char_device() or path.is_fifo() or path.is_block_device()
    except OSError:
        # A path we cannot stat is not a device we need to protect; let the
        # write itself produce the error, with its own errno in it.
        return False


@contextlib.contextmanager
def writing(destination, *, overwrite: bool = False):
    """Yield what to write to, leaving *destination* whole or untouched.

    For a path: a temporary file beside it, moved onto the destination when
    the block completes, and removed if the block raises. Nothing ever
    observes the destination at a partial size.

    The temporary is a dotfile ending ``.tmp`` in the destination's own
    directory -- it has to share the filesystem for the move to be atomic
    -- so a watcher on that directory should match the extension it wants
    rather than everything that appears.

    Whole means on disk, not only in the page cache. The temporary is flushed
    before it is moved, and the directory after: a rename can reach the
    journal before the data it names does, and on ext4 and XFS a power cut
    in that window leaves the destination at zero bytes. An empty press file
    is worse than none -- a RIP picks it up, and the resend is refused
    because the name is taken.

    Unless *overwrite*, the move cannot replace anything. :func:`reserve`
    refuses a name that is taken before the run starts; this refuses one
    taken while it ran, by publishing with a hard link, which fails rather
    than replace. Before it, two concurrent runs with one output path both
    exited 0 with one press file between them; measured after, the second
    is exit 4 and the first one's sheets are what is there. A filesystem
    with no hard links -- FAT, some SMB mounts -- gets a look and a rename,
    which narrows that window and does not close it.
    """
    if hasattr(destination, "write"):
        yield destination
        return
    if is_pass_through(destination):
        # Opened here and handed over as a stream, rather than handed over
        # as a path: pikepdf 10.0 saves to a path through a temporary of its
        # own beside it, and a temporary cannot be made in /dev. Measured on
        # 10.0.0, `-o /dev/null` was exit 4, "Operation not permitted" on
        # /dev/.pikepdf.null...; later releases look before they do that,
        # and a stream needs neither of them to.
        with open(destination, "wb") as stream:
            yield stream
        return
    final = pathlib.Path(destination)
    temporary = final.parent / f".{final.name}.impose-{os.getpid()}.tmp"
    try:
        # Exclusive creation: two runs of ours in one directory get distinct
        # names from the pid, and anything already at this name is a leftover
        # we should not silently write over.
        os.close(os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
    except OSError as error:
        raise DestinationError(
            f"Cannot write beside {final}: {error}. The press file is written "
            f"to a temporary name in its own directory and moved into place, "
            f"so that directory has to be writable."
        ) from error
    try:
        yield temporary
        _flush(temporary)
        if overwrite:
            if final.exists():
                # Keep the mode and times of the file being replaced: a shop
                # that has set permissions on an output folder means them.
                shutil.copystat(final, temporary)
            os.replace(temporary, final)
        else:
            _publish(temporary, final)
        _flush_directory(final.parent)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _publish(temporary: pathlib.Path, final: pathlib.Path) -> None:
    """Give *temporary* the name *final*, refusing if the name is taken."""
    try:
        os.link(temporary, final)
    except FileExistsError as error:
        raise _taken(final) from error
    except OSError:
        # No hard links here. Look, then rename: the gap between the two is
        # the race this was meant to close, kept as small as it can be.
        if os.path.lexists(final):
            raise _taken(final) from None
        os.replace(temporary, final)
        return
    temporary.unlink()


def _taken(final: pathlib.Path) -> DestinationError:
    return DestinationError(
        f"{final} appeared while this run was writing it, and is not replaced "
        f"without being asked: something else is writing that name -- most "
        f"likely another run given the same output. This run's file has been "
        f"removed; the one at that name is the other writer's."
    )


def _flush(path: pathlib.Path) -> None:
    """Push *path*'s contents to disk.

    Opened by name rather than through the block's own handle, because the
    block may not have one: pikepdf saves to a path through a temporary of
    its own and renames it onto ours, so the file here is not the one it
    opened.
    """
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _flush_directory(directory: pathlib.Path) -> None:
    """Push *directory*'s entries to disk, so the new name survives a crash.

    Best effort: some filesystems refuse to sync a directory (EINVAL), and
    the file itself is already safe by then -- what can be lost is the name,
    which leaves the destination as it was before the run.
    """
    try:
        descriptor = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


#: How each path of a run is named in a refusal, by the keyword it arrives as.
_ROLES = {
    "source": "file being imposed",
    "artwork": "cover artwork",
    "output": "press file",
    "proof": "proof",
    "record": "job file",
}

#: The roles a run reads rather than writes. Two of them naming one file is
#: odd but harmless, since nothing is written over either.
_INPUTS = frozenset({"source", "artwork"})


def reserve(destination, *, what: str = "press file", overwrite: bool = False) -> None:
    """Refuse *destination* if something is already there.

    A shop resends a job under the name it sent it under the first time, and
    the second arrival is usually a correction -- but sometimes the first one
    is already on the press, and replacing it silently loses the only record
    of what was printed. So an existing file is a refusal, not a decision to
    make quietly.

    A stream and a device are never a clobber, and pass.
    """
    if overwrite or destination is None or is_pass_through(destination):
        return
    path = pathlib.Path(destination)
    # The link and not what it points at: a symlink to nowhere is still a
    # name taken, and the publish would refuse it -- better here, before the
    # run, than after it with a sentence about something appearing.
    if not os.path.lexists(path):
        return
    raise DestinationError(
        f"{path} is already there, and that {what} is not replaced without "
        f"being asked: the file now at that name may be the one already on "
        f"the press. Write to another name, or ask for it to be overwritten."
    )


def check_distinct(**paths) -> None:
    """Refuse a run that names one file for two jobs.

    Chiefly ``-o`` pointing at the input, which imposed the artwork over the
    top of itself and reported success -- the renderer builds a fresh
    document, so nothing underneath noticed that the file it had read was the
    file it was writing. A cover reads two files, the text block and its
    artwork, and either one named as a destination is the same mistake.
    """
    # Only things that name a place on disk. An output may be a buffer, which
    # cannot collide with a path and is not one to compare.
    named = [
        (role, pathlib.Path(value))
        for role, value in ((role, _where(value)) for role, value in paths.items())
        if isinstance(value, (str, os.PathLike))
    ]
    for index, (role, path) in enumerate(named):
        for other_role, other in named[index + 1 :]:
            if {role, other_role} <= _INPUTS or not _same_file(path, other):
                continue
            if _INPUTS & {role, other_role}:
                raise DestinationError(
                    f"{path} is both the {_ROLES[role]} and the "
                    f"{_ROLES[other_role]}. Imposing it would write the "
                    f"sheets over the artwork they are made from, and there "
                    f"is no undo."
                )
            raise DestinationError(
                f"{path} is named as both the {_ROLES[role]} and the "
                f"{_ROLES[other_role]}. One of them would survive the run."
            )


def _where(value):
    """Where *value* lives, for a document that was handed over open.

    A caller who opens the file first is the case pikepdf's own guard against
    writing a file it read cannot see either, and it is not an exotic one:
    reading the boxes before deciding what to do with a job is the obvious
    way to drive this as a library. An open document knows its own filename,
    so there is no reason to be blind to it.
    """
    if not isinstance(value, pikepdf.Pdf):
        return value
    name = value.filename
    # A document built in memory reports a description rather than a path.
    return name if name and pathlib.Path(name).exists() else None


def _same_file(path: pathlib.Path, other: pathlib.Path) -> bool:
    """Whether two paths are one file.

    ``samefile`` when both exist, because that follows links and mount
    points; the resolved names otherwise, since a file not yet written
    cannot be compared by inode.
    """
    try:
        if path.exists() and other.exists():
            return path.samefile(other)
    except OSError:
        return False
    return path.resolve() == other.resolve()
