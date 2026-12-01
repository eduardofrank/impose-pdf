# Copyright (c) 2026 Eduardo Frank. MIT licensed; see LICENSE.

# pylint: disable=missing-class-docstring,missing-function-docstring

"""The reference watchers, run from Python on a folder of their own.

`tests/test_unattended.py` is the command run by something other than a
person. This is the two scripts that do the running: what they refuse at
startup, what they take out of an inbox and what they leave, where a file is
filed and under which name, and what they say about it. It was one module
with that one until the watchers' half passed six hundred lines.

The event source is stubbed with one that exits at once, so every run here
gets through its checks, sweeps, and leaves. The live event loop is
`tests/shell/watch-inotify.bats`.
"""

import datetime
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from impose.hotfolder.cli import FILES as BUNDLED

from .support import make_pdf

#: The reference watchers, taken from what the package ships rather than from
#: a path spelled again here: these tests and `impose-hotfolder` have to be
#: talking about the same two files. Both of them, because the claim is
#: written out once per script -- they are copied to a server one file at a
#: time and share no library, so one of the two is exactly the thing that
#: drifts.
_WATCHERS = tuple(bundled.path for bundled in BUNDLED if bundled.name.endswith(".sh"))


def _runnable_watchers():
    """The watchers this machine can run, by the shebang each one carries.

    `/bin/bash` is not a given -- a minimal container has `/bin/sh` and
    nothing else -- and running a script whose interpreter is missing raises
    `FileNotFoundError` naming the *script*, which reads like the script is
    the thing that is absent. Skipping the one that cannot run says what is
    really going on, and still tests the other.
    """
    runnable = []
    for watcher in _WATCHERS:
        shebang = watcher.read_text(encoding="utf-8").splitlines()[0]
        interpreter = shebang.removeprefix("#!").split()[0]
        if pathlib.Path(interpreter).exists():
            runnable.append(watcher)
    return tuple(runnable)


class WatchedFolder(unittest.TestCase):
    """A folder for a reference watcher to run on, and a way to run it.

    The event source is stubbed out rather than relied on. A stub that exits
    at once ends the pipeline, so the script runs every check, sweeps, and
    leaves: deterministic on a machine that has inotify-tools or fswatch and
    on one that has neither. What that reaches is startup and the sweep. The
    live event loop is `tests/shell/watch-inotify.bats`, which needs bats and
    is not part of this suite.

    An event source that ends is a failure, and the watcher says so: exit 1
    and one sentence, which is therefore how every run here that got past
    its checks finishes. It used to be 0 and silence, which a service
    manager reads as a folder with nothing left to do.
    """

    #: What a watcher says when its event source goes away under it.
    ENDED = "the event source ended, so nothing is watching"

    def setUp(self):
        self.watchers = _runnable_watchers()
        if not self.watchers:
            self.skipTest("no interpreter for either reference watcher")
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        impose = pathlib.Path(sys.executable).parent / "impose"
        if not impose.exists():
            self.skipTest(f"no impose beside {sys.executable}")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "impose").symlink_to(impose)
        for stub in ("inotifywait", "fswatch"):
            path = self.bin / stub
            path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            path.chmod(0o755)

    #: What the scripts call before they reach the check, and nothing else:
    #: a PATH built from these has no event source on it whatever the machine
    #: has installed, which `PATH=...:/usr/bin` could not promise on Linux.
    TOOLS = (
        "mkdir",
        "find",
        "cat",
        "date",
        "rm",
        "ln",
        "mv",
        "awk",
        "sed",
        "sleep",
        "ps",
    )

    def bare_path(self):
        """A directory holding impose and the tools, and no event source."""
        bare = self.root / "bare"
        bare.mkdir()
        (bare / "impose").symlink_to(self.bin / "impose")
        for tool in self.TOOLS:
            found = shutil.which(tool)
            if found:
                (bare / tool).symlink_to(found)
        return bare

    def folder(self, name, **policy):
        """A watched folder, with *policy* over the top of the house one.

        The keywords are policy keys, spelled the way `policy.conf` spells
        them, because that file is the thing under test.
        """
        root = self.root / name
        root.mkdir()
        keys = {"SCHEMA": "nup", "OPTIONS": "--up 1x2 --expect-size A4", **policy}
        (root / "policy.conf").write_text(
            "".join(f"{key}={value}\n" for key, value in keys.items()),
            encoding="utf-8",
        )
        return root

    def start(self, watcher, root):
        """Run *watcher* on *root*, with the stubs ahead of anything real."""
        return subprocess.run(
            [str(watcher), str(root)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
            env={**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"},
        )


class TestOneOutboxOneFolder(WatchedFolder):
    """Two folders writing one directory, answered where it can still be seen.

    Measured before the watchers claimed the directory they write into: two
    runs with one `-o`, started together, both exit 0 and leave one press
    file, so a whole imposition is gone with nothing said about it. impose
    now refuses the second to finish at exit 4, but that is still a file in
    failed/ for every name the two folders share, and the mistake is made in
    a policy, so the folder's watcher is where it has to be answered.
    """

    def setUp(self):
        super().setUp()
        self.shared = self.root / "rip-in"
        self.shared.mkdir()

    @staticmethod
    def hold(directory, pid, folder):
        """Put a claim on *directory* in the name of *pid* and *folder*."""
        claim = directory / ".impose-writer.lock"
        claim.mkdir()
        (claim / "pid").write_text(f"{pid}\n", encoding="utf-8")
        (claim / "folder").write_text(f"{folder}\n", encoding="utf-8")
        return claim

    @staticmethod
    def reaped_pid():
        """A pid that is certainly not running: one started and waited for."""
        with subprocess.Popen([sys.executable, "-c", ""]) as child:
            child.wait()
        return child.pid

    def test_a_second_folder_on_one_outbox_is_refused_by_name(self):
        claim = self.hold(self.shared, os.getpid(), "/srv/impose/a4-nup")
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"second-{watcher.stem}", OUT=self.shared)
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 2, finished.stderr)
                self.assertIn(
                    f"{self.shared} is already the outbox of /srv/impose/a4-nup "
                    f"(pid {os.getpid()})",
                    finished.stderr,
                )
                self.assertIn("One outbox, one folder", finished.stderr)
                # And it leaves the holder's claim alone on the way out, which
                # is what the trap's `${x:+"$x"}` is for: a refusal that
                # cleaned up after itself would hand the folder to the next
                # one to start.
                self.assertEqual(
                    (claim / "pid").read_text(encoding="utf-8").strip(),
                    str(os.getpid()),
                )

    def test_a_shared_proof_directory_is_refused_the_same_way(self):
        self.hold(self.shared, os.getpid(), "/srv/impose/a4-nup")
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"proofs-{watcher.stem}", PROOF=self.shared)
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 2, finished.stderr)
                self.assertIn(
                    f"{self.shared} is already the proof directory of", finished.stderr
                )
                self.assertIn("One proof directory, one folder", finished.stderr)

    def test_a_claim_whose_holder_is_gone_is_cleared_and_taken(self):
        dead = self.reaped_pid()
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                shared = self.root / f"debris-{watcher.stem}"
                shared.mkdir()
                self.hold(shared, dead, "/srv/impose/whoever")
                root = self.folder(f"heir-{watcher.stem}", OUT=shared)
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 1, finished.stderr)
                self.assertIn(f"clearing a claim on {shared}", finished.stderr)
                self.assertIn(f"left by pid {dead}", finished.stderr)

    def test_a_folder_writing_its_own_out_claims_and_releases_it(self):
        # The default layout cannot collide -- one out/ per folder -- so the
        # claim must be invisible there: taken, and gone again afterwards, or
        # every restart would meet its own debris.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"own-{watcher.stem}")
                finished = self.start(watcher, root)
                # One line on stderr and it is the stub's doing: the checks
                # themselves had nothing to say.
                self.assertEqual(finished.returncode, 1, finished.stderr)
                self.assertEqual(
                    finished.stderr,
                    f"{watcher}: {self.ENDED} {root}.\n",
                )
                self.assertEqual(
                    sorted(path.name for path in (root / "out").iterdir()), []
                )
                self.assertFalse((root / ".watcher.lock").exists())


def _identity(pid: int) -> str:
    """What a watcher stores beside a pid: its start time, then the boot."""
    started = subprocess.run(
        ["ps", "-p", str(pid), "-o", "lstart="],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "LC_ALL": "C"},
    ).stdout
    try:
        boot = pathlib.Path("/proc/sys/kernel/random/boot_id").read_text(
            encoding="utf-8"
        )
    except OSError:
        boot = ""
    return f"{' '.join(started.split())}\n{boot.strip()}\n"


class TestWhoHoldsALock(WatchedFolder):
    """A lock's holder is a process, and a pid is only its number for now.

    Measured before the start time was stored: a watcher run as a second user
    cleared a live watcher's lock as "no longer running", because `kill -0`
    is refused on another user's process; and a stale lock whose pid had come
    round again to something else kept the folder down until a person
    cleared it.
    """

    @staticmethod
    def lock(root, pid, started=None):
        """Put *root*'s folder lock in the name of *pid*."""
        lock = root / ".watcher.lock"
        lock.mkdir()
        (lock / "pid").write_text(f"{pid}\n", encoding="utf-8")
        if started is not None:
            (lock / "started").write_text(started, encoding="utf-8")
        return lock

    def someone_else(self):
        """A live process, running for as long as the test does."""
        child = subprocess.Popen(["sleep", "60"])  # pylint: disable=consider-using-with
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        return child.pid

    def test_another_users_live_watcher_is_not_taken_for_dead(self):
        # pid 1 stands for another user's process: kill -0 on it is EPERM
        # for anybody but root, which is exactly what used to read as dead.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"theirs-{watcher.stem}")
                lock = self.lock(root, 1, _identity(1))
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 2, finished.stderr)
                self.assertIn(
                    f"{root} is already being watched by pid 1.", finished.stderr
                )
                self.assertEqual((lock / "pid").read_text(encoding="utf-8"), "1\n")

    def test_another_users_outbox_claim_is_not_taken_for_dead(self):
        shared = self.root / "rip-in"
        shared.mkdir()
        claim = shared / ".impose-writer.lock"
        claim.mkdir()
        (claim / "pid").write_text("1\n", encoding="utf-8")
        (claim / "folder").write_text("/srv/impose/a4-nup\n", encoding="utf-8")
        (claim / "started").write_text(_identity(1), encoding="utf-8")
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"outbox-{watcher.stem}", OUT=shared)
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 2, finished.stderr)
                self.assertIn(
                    "is already the outbox of /srv/impose/a4-nup (pid 1)",
                    finished.stderr,
                )

    def test_a_pid_that_came_round_again_is_cleared(self):
        # The lock of a watcher from before a reboot, whose pid now belongs
        # to a process that started later.
        other = self.someone_else()
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"reused-{watcher.stem}")
                self.lock(root, other, "Mon Jan  5 09:00:00 2026\nnot-this-boot\n")
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 1, finished.stderr)
                self.assertIn(
                    f"clearing a lock left by pid {other}, which now belongs to "
                    "another process.",
                    finished.stderr,
                )

    def test_the_holder_itself_is_still_refused(self):
        other = self.someone_else()
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"same-{watcher.stem}")
                self.lock(root, other, _identity(other))
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 2, finished.stderr)
                self.assertIn(f"already being watched by pid {other}.", finished.stderr)

    def test_a_watcher_stores_who_it_is(self):
        # Read while it runs: the stub event source waits for the lock's
        # `started` file and copies it out before ending.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"stores-{watcher.stem}")
                copy = root / "seen"
                for stub in ("inotifywait", "fswatch"):
                    (self.bin / stub).write_text(
                        "#!/bin/sh\n"
                        f"cp -R '{root}/.watcher.lock' '{copy}'\n"
                        "exit 0\n",
                        encoding="utf-8",
                    )
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 1, finished.stderr)
                started, boot, _ = (
                    (copy / "started").read_text(encoding="utf-8").split("\n")
                )
                # When it started, as `ps` says it with the spacing evened
                # out, and the boot it started in where there is one to name.
                self.assertRegex(started, r"^\w{3} \w{3} \d+ \d\d:\d\d:\d\d \d{4}$")
                self.assertEqual(boot, _identity(os.getpid()).split("\n")[1])


class TestTheEventSource(WatchedFolder):
    """A folder with nothing to tell it a file arrived is not a running folder.

    Both ways of having no event source used to end the same way: exit 0 and
    nothing said. Measured under systemd 255 with `inotifywait` killed
    beneath a running unit -- "Deactivated successfully", `NRestarts=0`, and
    the next file left in the inbox. `Restart=on-failure` and launchd's
    `SuccessfulExit=false` are both told that 0 needs no restart, so 0 is the
    one status a watcher must never leave with.
    """

    def test_a_machine_without_one_is_refused_before_anything_is_claimed(self):
        bare = self.bare_path()
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"bare-{watcher.stem}")
                finished = subprocess.run(
                    [str(watcher), str(root)],
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                    env={**os.environ, "PATH": str(bare)},
                )
                self.assertEqual(finished.returncode, 2, finished.stderr)
                self.assertIn("on the PATH this runs with", finished.stderr)
                # Refused before the lock and before the outbox claim, so
                # there is nothing for the next start to clear.
                self.assertFalse((root / ".watcher.lock").exists())
                self.assertFalse((root / "out" / ".impose-writer.lock").exists())

    def test_one_that_ends_is_a_failure_and_a_sentence(self):
        # The stub is an event source that starts and stops at once, which is
        # what a crash looks like from the reader's end of the pipe.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"ended-{watcher.stem}")
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 1, finished.stderr)
                self.assertIn(f"{self.ENDED} {root}.", finished.stderr)
                # It still lets go on the way out, or the restart this status
                # asks for would meet its own lock.
                self.assertFalse((root / ".watcher.lock").exists())

    def dropped(self, watcher, stub, announce, notice):
        """Run *watcher* through a lost event, and give back its run.

        The stub, installed as *stub*, announces one file and waits until it
        is filed, so the startup sweep is long over. Then it drops a second
        file into the inbox without a word and sends *notice*, the event
        source's way of saying events were lost. Nothing but a fresh look at
        the inbox ever names that second file. *announce* and *notice* are
        shell words; `$inbox` is the inbox the watcher asked to watch.
        """
        root = self.folder(f"dropped-{watcher.stem}", OPTIONS="--up 1x1")
        make_pdf(1).save(self.root / "announced.pdf")
        make_pdf(1).save(self.root / "lost.pdf")
        (self.bin / stub).write_text(
            "#!/bin/sh\n"
            "for inbox; do :; done\n"
            f"mv '{self.root}/announced.pdf' \"$inbox/announced.pdf\"\n"
            f"{announce}\n"
            "tries=0\n"
            f"until [ -e '{root}/done/announced.pdf' ]; do\n"
            "    tries=$((tries + 1)); [ $tries -lt 600 ] || exit 0\n"
            "    sleep 0.1\n"
            "done\n"
            f"mv '{self.root}/lost.pdf' \"$inbox/lost.pdf\"\n"
            f"{notice}\n",
            encoding="utf-8",
        )
        finished = self.start(watcher, root)
        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertEqual(sorted(p.name for p in (root / "in").iterdir()), [])
        self.assertTrue((root / "done" / "lost.pdf").exists(), finished.stderr)
        return finished

    def test_events_the_kernel_dropped_send_it_back_to_the_inbox(self):
        # inotify's queue holds 16384 events, and past that the kernel drops
        # the rest and says so once, as a line with no name on it.
        watcher = next(w for w in _WATCHERS if w.name == "watch-inotify.sh")
        finished = self.dropped(watcher, "inotifywait", "echo announced.pdf", "echo")
        self.assertIn("dropped by the kernel", finished.stderr)

    def test_a_rescan_fsevents_asks_for_sends_it_back_to_the_inbox(self):
        # FSEvents says it lost events by naming a directory to look through
        # rather than a file, flagged so that fswatch calls it
        # PlatformSpecific, and by its real path: under /var, which is where
        # a temporary directory is on macOS, that is /private/var, with a
        # trailing slash. Before it, the stub sends what a file leaving the
        # inbox makes FSEvents say about the inbox -- measured in CI -- which
        # must not be read as the same thing. So: one rescan, not two.
        if sys.platform != "darwin":
            self.skipTest("the macOS watcher waits for a file to settle with BSD stat")
        watcher = next(w for w in _WATCHERS if w.name == "watch-fswatch.sh")
        real = '"$(cd "$inbox" && pwd -P)"'
        finished = self.dropped(
            watcher,
            "fswatch",
            "printf '%s Created,IsFile\\0' \"$inbox/announced.pdf\"",
            f"printf '%s Created,AttributeModified,IsDir\\0' {real}\n"
            f"printf '%s/ PlatformSpecific\\0' {real}",
        )
        self.assertEqual(finished.stderr.count("looked through again"), 1)

    def test_no_folder_given_is_a_refusal_to_start(self):
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                finished = subprocess.run(
                    [str(watcher)], capture_output=True, text=True, check=False
                )
                self.assertEqual(finished.returncode, 2, finished.stderr)
                self.assertIn("usage:", finished.stderr)


class TestFiling(WatchedFolder):
    """What is filed under a name stays there, and says only what is its own.

    The artwork in `done/` is the shop's record of what was printed. Measured
    while the buckets were filled with `mv`: `book.pdf` sent, its press file
    collected, a corrected `book.pdf` sent after it -- two lines saying
    `done (0)`, one file in `done/`, and the first artwork gone with nothing
    said. A resend under the same name is the ordinary case, not the odd one.

    The files go into `work/`, as in :class:`TestJsonLog`, so both watchers
    are measured without the fswatch script's wait for a file to settle.
    """

    def run_over(self, watcher, name, pages, tag, **policy):
        """A folder with a *pages*-page file already claimed as *name*."""
        policy = {"OPTIONS": "--up 2x2", **policy}
        root = self.folder(f"{tag}-{watcher.stem}", **policy)
        (root / "work").mkdir()
        make_pdf(pages).save(root / "work" / name)
        return root

    def test_a_name_already_filed_is_kept_and_the_new_one_goes_beside_it(self):
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.run_over(watcher, "book.pdf", 4, "resend")
                (root / "done").mkdir()
                first = root / "done" / "book.pdf"
                first.write_bytes(b"the artwork that was printed")
                (root / "done" / "book.pdf.txt").write_text("its sentence\n")
                finished = self.start(watcher, root)

                self.assertEqual(first.read_bytes(), b"the artwork that was printed")
                self.assertEqual(
                    (root / "done" / "book.pdf.txt").read_text(), "its sentence\n"
                )
                beside = sorted(
                    path.name
                    for path in (root / "done").iterdir()
                    if path.name not in {"book.pdf", "book.pdf.txt"}
                )
                # One more file and its own sentence, the name carrying when
                # its run started: book.20261116T101502Z.pdf.
                self.assertEqual(len(beside), 2, beside)
                self.assertRegex(beside[0], r"^book\.\d{8}T\d{6}Z\.pdf$")
                self.assertEqual(beside[1], beside[0] + ".txt")
                self.assertIn(
                    f"book.pdf: done/ already holds a file of that name, so this "
                    f"one is filed as {beside[0]}",
                    finished.stderr,
                )
                self.assertIn("book.pdf: done (0)", finished.stdout)
                self.assertEqual(list((root / "work").iterdir()), [])

    def test_a_second_resend_in_the_same_second_still_has_a_name(self):
        # The stamp is to the second, so the suffix alone is not a promise.
        # Every name the stamp could give for a minute either side is taken
        # here, which leaves only the counter.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.run_over(watcher, "book.pdf", 4, "twice")
                (root / "done").mkdir()
                (root / "done" / "book.pdf").write_bytes(b"first")
                now = datetime.datetime.now(datetime.timezone.utc)
                for offset in range(-60, 61):
                    moment = now + datetime.timedelta(seconds=offset)
                    taken = f"book.{moment:%Y%m%dT%H%M%SZ}.pdf"
                    (root / "done" / taken).write_bytes(b"second")
                self.start(watcher, root)
                counted = [
                    path.name
                    for path in (root / "done").iterdir()
                    if path.name.endswith("-2.pdf")
                ]
                self.assertEqual(len(counted), 1, counted)

    def test_a_run_that_said_nothing_leaves_nobody_else_s_sentence(self):
        # `-q` in the policy and a clean run: impose says nothing, so there is
        # nothing to put beside the file -- and a sentence already at that
        # name, left when somebody took an earlier file and not its `.txt`,
        # must not be read as this file's.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.run_over(
                    watcher, "book.pdf", 4, "quiet", OPTIONS="--up 2x2 -q"
                )
                (root / "done").mkdir()
                stale = root / "done" / "book.pdf.txt"
                stale.write_text("what impose said about another file\n")
                self.start(watcher, root)
                self.assertTrue((root / "done" / "book.pdf").exists())
                self.assertFalse(stale.exists())


class TestWhatTheInboxTakes(WatchedFolder):
    """Which names are artwork, and what becomes of the ones that are not.

    Measured on the watcher as it was: `Mixed.Pdf` sat in the inbox for good,
    because only `.pdf` and `.PDF` matched, and so did a text file, an
    archive and a directory -- each of them with no line anywhere to say it
    had been seen and passed over.
    """

    #: The test of a name, as both scripts spell it.
    ARTWORK = (
        '    case "$name" in\n'
        "    .*) return 0 ;;\n"
        "    *.[Pp][Dd][Ff]) ;;\n"
        "    *) return 0 ;;\n"
        "    esac\n"
    )

    def test_any_spelling_of_the_extension_is_a_pdf(self):
        # Through `in/`, because the test of a name is in what handles an
        # arrival. Only the inotify script is run: the fswatch one waits four
        # seconds for a file's size to hold still before it will touch it,
        # with a BSD `stat` that a Linux runner does not have -- so it is held
        # to the same words instead, below.
        for watcher in self.watchers:
            if watcher.name != "watch-inotify.sh":
                continue
            root = self.folder("spelling", OPTIONS="--up 2x2")
            (root / "in").mkdir()
            make_pdf(2).save(root / "in" / "Mixed.Pdf")
            finished = self.start(watcher, root)
            self.assertIn("Mixed.Pdf: done (0)", finished.stdout)
            self.assertTrue((root / "done" / "Mixed.Pdf").exists())

    def test_both_scripts_ask_the_same_thing_of_a_name(self):
        for watcher in _WATCHERS:
            with self.subTest(watcher.name):
                self.assertIn(self.ARTWORK, watcher.read_text(encoding="utf-8"))

    def test_what_is_not_artwork_is_left_alone_and_named(self):
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"strays-{watcher.stem}", OPTIONS="--up 2x2")
                inbox = root / "in"
                inbox.mkdir()
                (inbox / "notes.txt").write_text("a quotation\n", encoding="utf-8")
                (inbox / "book.pdf.part").write_bytes(b"%PDF-1.7 half of an upload")
                (inbox / "job1").mkdir()
                (inbox / "folder.pdf").mkdir()
                (inbox / ".DS_Store").write_bytes(b"")
                (inbox / "._book.pdf").write_bytes(b"what a Mac leaves on a share")
                finished = self.start(watcher, root)

                # Nothing moved: an upload under its temporary name is about
                # to be renamed by the client that is writing it.
                self.assertEqual(
                    sorted(path.name for path in inbox.iterdir()),
                    [
                        ".DS_Store",
                        "._book.pdf",
                        "book.pdf.part",
                        "folder.pdf",
                        "job1",
                        "notes.txt",
                    ],
                )
                for bucket in ("done", "rejected", "failed"):
                    self.assertEqual(list((root / bucket).iterdir()), [], bucket)
                # And each one that can be seen is said, once.
                for name in ("notes.txt", "book.pdf.part", "job1", "folder.pdf"):
                    self.assertIn(f"{name}: left in in/", finished.stderr)
                self.assertNotIn(".DS_Store", finished.stderr)
                self.assertNotIn("._book.pdf", finished.stderr)

    def test_a_link_or_a_pipe_under_a_pdf_s_name_is_not_a_file(self):
        # Measured on the watcher as it was: a symbolic link in the inbox was
        # imposed as the file it points at -- `done (0)`, for a file that was
        # never sent here and is read with the service's permissions -- and a
        # pipe was opened and waited on for good, with every later file
        # behind it. Neither is opened now, and what a link points at is not
        # touched.
        outside = self.root / "somebody-else.pdf"
        make_pdf(2).save(outside)
        before = outside.read_bytes()
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"odd-{watcher.stem}", OPTIONS="--up 2x2")
                inbox = root / "in"
                inbox.mkdir()
                (inbox / "link.pdf").symlink_to(outside)
                os.mkfifo(inbox / "pipe.pdf")
                finished = self.start(watcher, root)

                self.assertTrue((inbox / "link.pdf").is_symlink())
                self.assertTrue((inbox / "pipe.pdf").is_fifo())
                for bucket in ("done", "rejected", "failed", "out"):
                    self.assertEqual(list((root / bucket).iterdir()), [], bucket)
                for name in ("link.pdf", "pipe.pdf"):
                    self.assertIn(f"{name}: left in in/", finished.stderr)
                self.assertEqual(outside.read_bytes(), before)

    def test_one_that_reached_work_is_removed_and_never_opened(self):
        # The look and the claim are two steps, so what is in `work/` is
        # looked at again. A link there is taken away; its target is not.
        outside = self.root / "target.pdf"
        make_pdf(2).save(outside)
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"swapped-{watcher.stem}", OPTIONS="--up 2x2")
                (root / "work").mkdir()
                (root / "work" / "link.pdf").symlink_to(outside)
                os.mkfifo(root / "work" / "pipe.pdf")
                finished = self.start(watcher, root)

                self.assertEqual(list((root / "work").iterdir()), [])
                self.assertEqual(list((root / "done").iterdir()), [])
                self.assertTrue(outside.exists())
                self.assertIn("link.pdf: not an ordinary file", finished.stderr)
                self.assertIn("pipe.pdf: not an ordinary file", finished.stderr)

    def test_an_empty_inbox_has_nothing_to_say(self):
        # The pattern itself must not be reported as a file called `*`.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"empty-{watcher.stem}")
                finished = self.start(watcher, root)
                self.assertNotIn("left in in/", finished.stderr)


class TestALimitOnOneRun(WatchedFolder):
    """`TIMEOUT`: how long one file may take before its run is stopped.

    A folder works one file at a time, so a run that never ends is the whole
    folder stopped behind a service that looks idle. The one known cause, a
    pipe under a PDF's name, is refused; this is the bound on the next one.
    """

    SLOW = (
        "#!/bin/sh\n"
        "# The policy is tried against a file that is not there: answer that\n"
        "# as impose does, and take for ever over anything else.\n"
        'case "$*" in *.impose-policy-check.pdf*) exit 3 ;; esac\n'
        "exec sleep 60\n"
    )

    def needs_gnu_timeout(self):
        """Skip where there is nothing to enforce a limit with."""
        if not (shutil.which("timeout") or shutil.which("gtimeout")):
            self.skipTest("no GNU timeout on this machine to enforce one with")

    def claimed(self, watcher, tag, **policy):
        """A folder holding one two-page file, already claimed."""
        root = self.folder(f"{tag}-{watcher.stem}", OPTIONS="--up 2x2", **policy)
        (root / "work").mkdir()
        make_pdf(2).save(root / "work" / "book.pdf")
        return root

    def test_a_run_past_it_is_stopped_and_filed_as_failed(self):
        self.needs_gnu_timeout()
        (self.bin / "impose").unlink()
        (self.bin / "impose").write_text(self.SLOW, encoding="utf-8")
        (self.bin / "impose").chmod(0o755)
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.claimed(watcher, "slow", TIMEOUT=1)
                finished = self.start(watcher, root)
                # 124 is timeout saying it stopped the run, which is neither
                # the file nor the job: `failed/`, where somebody looks.
                self.assertIn("book.pdf: failed (124)", finished.stdout)
                self.assertTrue((root / "failed" / "book.pdf").exists())
                self.assertEqual(list((root / "work").iterdir()), [])
                said = (root / "failed" / "book.pdf.txt").read_text(encoding="utf-8")
                self.assertIn("took longer than this folder's TIMEOUT=1", said)

    def test_a_run_that_ignores_being_stopped_is_killed_and_says_so(self):
        # Measured before the sentence: `failed (137)` and no .txt at all,
        # because a killed process says nothing. Both watchers at once, since
        # the kill comes ten seconds after the limit.
        self.needs_gnu_timeout()
        (self.bin / "impose").unlink()
        (self.bin / "impose").write_text(
            self.SLOW.replace("exec sleep 60", "trap '' TERM\nexec sleep 60"),
            encoding="utf-8",
        )
        (self.bin / "impose").chmod(0o755)
        env = {**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
        runs = []
        for watcher in self.watchers:
            root = self.claimed(watcher, "deaf", TIMEOUT=1)
            runs.append(
                (
                    watcher,
                    root,
                    subprocess.Popen(  # pylint: disable=consider-using-with
                        [str(watcher), str(root)],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        env=env,
                    ),
                )
            )
        for watcher, root, started in runs:
            with self.subTest(watcher.name):
                stdout, _ = started.communicate(timeout=120)
                self.assertIn("book.pdf: failed (137)", stdout)
                said = (root / "failed" / "book.pdf.txt").read_text(encoding="utf-8")
                self.assertIn("took longer than this folder's TIMEOUT=1", said)
                self.assertIn("killed 10 seconds later", said)

    def test_a_kill_from_outside_the_limit_is_not_blamed_on_it(self):
        # 137 inside the limit is somebody else's SIGKILL -- the memory
        # ceiling, in practice -- and saying TIMEOUT would send whoever reads
        # it to raise the wrong number.
        (self.bin / "impose").unlink()
        (self.bin / "impose").write_text(
            self.SLOW.replace("exec sleep 60", "kill -9 $$"), encoding="utf-8"
        )
        (self.bin / "impose").chmod(0o755)
        limits = {"limited": {"TIMEOUT": 60}, "unlimited": {}}
        if not (shutil.which("timeout") or shutil.which("gtimeout")):
            del limits["limited"]
        for tag, policy in limits.items():
            for watcher in self.watchers:
                with self.subTest(watcher.name, policy=tag):
                    root = self.claimed(watcher, f"oom-{tag}", **policy)
                    finished = self.start(watcher, root)
                    self.assertIn("book.pdf: failed (137)", finished.stdout)
                    said = (root / "failed" / "book.pdf.txt").read_text(
                        encoding="utf-8"
                    )
                    self.assertIn("killed (SIGKILL) by something outside it", said)
                    self.assertNotIn("TIMEOUT", said)

    def test_a_run_inside_it_is_none_the_wiser(self):
        self.needs_gnu_timeout()
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.claimed(watcher, "quick", TIMEOUT=60)
                finished = self.start(watcher, root)
                self.assertIn("book.pdf: done (0)", finished.stdout)

    def test_a_limit_that_is_not_seconds_is_refused(self):
        for value in ("5m", "0", "-3", "1.5", "soon"):
            for watcher in self.watchers:
                with self.subTest(watcher.name, value=value):
                    root = self.folder(f"n{value}-{watcher.stem}", TIMEOUT=value)
                    finished = self.start(watcher, root)
                    self.assertEqual(finished.returncode, 2, finished.stderr)
                    self.assertIn(
                        f"TIMEOUT={value} is not a whole number of seconds",
                        finished.stderr,
                    )

    def test_a_limit_nothing_can_enforce_is_refused_at_startup(self):
        # Refused, rather than run without it: a folder whose policy says ten
        # minutes and whose runs are unbounded is a policy somebody believes
        # is in force.
        bare = self.bare_path()
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"unenforced-{watcher.stem}", TIMEOUT=600)
                finished = subprocess.run(
                    [str(watcher), str(root)],
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                    env={**os.environ, "PATH": str(bare)},
                )
                self.assertEqual(finished.returncode, 2, finished.stderr)
                self.assertIn("there is no GNU timeout on the PATH", finished.stderr)


class TestStoppedBetweenWritingAndFiling(WatchedFolder):
    """A run killed after its press file was written and before it was filed.

    impose moves the press file into place whole, and the watcher files the
    artwork afterwards. Between the two there is a finished press file in
    `out/` and a claim in `work/`, and a kill there is what the next start
    finds. It imposes the claim again, impose refuses to replace the press
    file -- exit 4, correctly -- and the artwork is filed as failed for a job
    that succeeded. The watcher cannot tell that from a real conflict, so it
    says what to look at.
    """

    def test_the_leftover_is_failed_and_the_reason_is_said_first(self):
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"midway-{watcher.stem}", OPTIONS="--up 2x2")
                (root / "work").mkdir()
                (root / "out").mkdir()
                make_pdf(2).save(root / "work" / "book.pdf")
                (root / "out" / "book.pdf").write_bytes(b"the press file, whole")
                finished = self.start(watcher, root)

                self.assertIn("book.pdf: failed (4)", finished.stdout)
                self.assertIn(
                    f"book.pdf: {root / 'out'} already holds a press file of that name",
                    finished.stderr,
                )
                self.assertEqual(
                    (root / "out" / "book.pdf").read_bytes(), b"the press file, whole"
                )

    def test_an_ordinary_leftover_gets_no_such_sentence(self):
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"plain-{watcher.stem}", OPTIONS="--up 2x2")
                (root / "work").mkdir()
                make_pdf(2).save(root / "work" / "book.pdf")
                finished = self.start(watcher, root)
                self.assertIn("book.pdf: done (0)", finished.stdout)
                self.assertNotIn("already holds a press file", finished.stderr)


class TestAFileThatTakesTheWatcherDown(WatchedFolder):
    """A leftover whose last two runs both ended with the watcher.

    Each run of impose starts a line in `work/.NAME.runs` and takes it away
    when the run comes back. What is left at a start is runs the watcher went
    down with. One is a restart in the middle of a job, and the file is run
    again; two is the file, and running it a third time is a restart every
    five seconds for good with every file behind it waiting. Measured before
    the tally, with a run that killed its own process group: five starts,
    five runs of the same file, and the next file in the inbox never reached.
    """

    #: An impose that must not be run: the test fails loudly if it is.
    NEVER = (
        "#!/bin/sh\n"
        'case "$*" in *.impose-policy-check.pdf*) exit 3 ;; esac\n'
        "echo 'run a third time' >&2\n"
        "exit 0\n"
    )

    def leftover(self, watcher, tag, runs, **policy):
        """A folder with `book.pdf` claimed, and *runs* runs unfinished."""
        root = self.folder(f"{tag}-{watcher.stem}", OPTIONS="--up 2x2", **policy)
        (root / "work").mkdir()
        make_pdf(2).save(root / "work" / "book.pdf")
        if runs:
            (root / "work" / ".book.pdf.runs").write_text(
                "2026-11-26T05:00:00Z\n" * runs, encoding="utf-8"
            )
        return root

    def test_two_unfinished_runs_go_to_failed_without_a_third(self):
        (self.bin / "impose").unlink()
        (self.bin / "impose").write_text(self.NEVER, encoding="utf-8")
        (self.bin / "impose").chmod(0o755)
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.leftover(watcher, "twice", 2)
                finished = self.start(watcher, root)

                self.assertIn("book.pdf: failed (-)", finished.stdout)
                self.assertNotIn("run a third time", finished.stdout)
                self.assertIn(
                    "went down during each of the last two runs", finished.stderr
                )
                self.assertTrue((root / "failed" / "book.pdf").exists())
                self.assertIn(
                    "It was not run a third time",
                    (root / "failed" / "book.pdf.txt").read_text(encoding="utf-8"),
                )
                self.assertEqual(list((root / "work").iterdir()), [])

    def test_one_unfinished_run_is_a_restart_and_is_run_again(self):
        # RUNNING.md: restarting in the middle of a job loses nothing.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.leftover(watcher, "once", 1)
                finished = self.start(watcher, root)
                self.assertIn(
                    "book.pdf: left over from an earlier run", finished.stderr
                )
                self.assertIn("book.pdf: done (0)", finished.stdout)
                self.assertEqual(list((root / "work").iterdir()), [])

    def test_a_run_that_finishes_leaves_no_tally(self):
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                # Claimed already, rather than sent: the run and its tally are
                # the same either way, and the macOS watcher would spend four
                # seconds a file waiting for one in in/ to settle.
                root = self.leftover(watcher, "clean", 0)
                (root / "work" / "short.pdf").write_bytes(b"not a PDF at all")
                finished = self.start(watcher, root)
                # Refused or imposed, a run that came back is no longer counted.
                self.assertIn("book.pdf: done (0)", finished.stdout)
                self.assertIn("short.pdf: rejected (3)", finished.stdout)
                self.assertEqual(list((root / "work").iterdir()), [])

    def test_in_json_the_status_and_duration_it_never_had_are_null(self):
        (self.bin / "impose").unlink()
        (self.bin / "impose").write_text(self.NEVER, encoding="utf-8")
        (self.bin / "impose").chmod(0o755)
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.leftover(watcher, "json", 2, LOG_FORMAT="json")
                finished = self.start(watcher, root)
                record = json.loads(finished.stdout.splitlines()[0])
                self.assertEqual(record["bucket"], "failed")
                self.assertIsNone(record["exit"])
                self.assertIsNone(record["duration"])


class TestJsonLog(WatchedFolder):
    """`LOG_FORMAT=json`: the same record, for a reader that is not a person.

    What a watcher says about a file -- `book.pdf: done (0)` -- was written
    for whoever is tailing the journal, and it is three facts in a sentence.
    A shop that wants to count this morning's jobs, find the slow ones, or
    raise something when a bucket fills has to parse them back out of prose
    that nothing here promised to keep. So a folder may ask for one object a
    file instead, and two facts the sentence never carried come with it: when
    the run started, and how long impose took.

    The files go into `work/` rather than `in/`, which is the
    left-over-from-an-earlier-run path. It reaches `impose_claimed` without
    the fswatch script's three-second wait for a file to settle, so both
    watchers cost the same here. The live event path is
    `tests/shell/watch-inotify.bats`.
    """

    def sweep(self, watcher, files, **policy):
        """Run *watcher* over *files*, already claimed, and give back its run.

        A name whose value is `None` is a print-ready PDF; anything else is
        the bytes to write under that name.
        """
        root = self.folder(f"log-{watcher.stem}", OPTIONS="--up 2x2", **policy)
        work = root / "work"
        work.mkdir()
        for name, data in files.items():
            if data is None:
                make_pdf(2).save(work / name)
            else:
                (work / name).write_bytes(data)
        finished = self.start(watcher, root)
        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn(self.ENDED, finished.stderr)
        return root, finished

    def test_one_object_a_file_saying_what_happened_to_it(self):
        # A name with a quote, a backslash and a tab in it, because a hot
        # folder's filenames come from strangers and these are the three that
        # would otherwise write a line nothing can parse.
        odd = 'odd "name"\tand a \\ copy.pdf'
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root, finished = self.sweep(
                    watcher,
                    {"book.pdf": None, odd: None, "quote.pdf": b"not artwork\n"},
                    LOG_FORMAT="json",
                )
                lines = finished.stdout.splitlines()
                self.assertEqual(len(lines), 3, finished.stdout)
                # Escaped, not sent raw: a tab in a filename reaching the
                # line as a tab is a second field to whatever reads it.
                self.assertNotIn("\t", finished.stdout)

                logged = {}
                for line in lines:
                    entry = json.loads(line)
                    logged[entry["file"]] = entry
                self.assertEqual(sorted(logged), sorted(["book.pdf", odd, "quote.pdf"]))

                imposed = logged["book.pdf"]
                self.assertEqual(
                    sorted(imposed),
                    [
                        "bucket",
                        "duration",
                        "exit",
                        "file",
                        "folder",
                        "message",
                        "timestamp",
                    ],
                )
                self.assertEqual(imposed["folder"], str(root))
                self.assertEqual(imposed["bucket"], "done")
                self.assertEqual(imposed["exit"], 0)
                self.assertIn("n-up: 2 pages onto 1 sheet", imposed["message"])

                # The two facts the text line never carried. The duration is
                # whatever impose took and nothing else -- not the claim, not
                # the filing -- so it is small, and it is not negative.
                started = datetime.datetime.strptime(
                    imposed["timestamp"], "%Y-%m-%dT%H:%M:%SZ"
                ).replace(tzinfo=datetime.timezone.utc)
                self.assertLess(
                    abs(datetime.datetime.now(datetime.timezone.utc) - started),
                    datetime.timedelta(minutes=5),
                )
                self.assertGreaterEqual(imposed["duration"], 0)
                self.assertLess(imposed["duration"], 60)

                # The status and the bucket are the same decision the text
                # line reports, which is the whole point of the field.
                turned_away = logged["quote.pdf"]
                self.assertEqual(turned_away["exit"], 3)
                self.assertEqual(turned_away["bucket"], "rejected")
                self.assertTrue(
                    turned_away["message"].startswith("impose: "),
                    turned_away["message"],
                )

    def test_a_format_nobody_implements_is_refused_before_anything_is_imposed(self):
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"xml-{watcher.stem}", LOG_FORMAT="xml")
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 2, finished.stderr)
                self.assertIn(
                    "LOG_FORMAT=xml is not a format this writes", finished.stderr
                )
                # Before anything: no outbox, so no file was ever at risk of
                # being imposed and logged in a format nobody asked for.
                self.assertFalse((root / "out").exists())

    def test_the_default_is_still_the_line_a_person_reads(self):
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                _, finished = self.sweep(watcher, {"book.pdf": None})
                self.assertEqual(finished.stdout, "book.pdf: done (0)\n")

    def said(self, finished):
        """What a json folder said on its own account, one object a line."""
        lines = finished.stderr.splitlines()
        self.assertTrue(lines, "a json folder that said nothing at all")
        # Every line, not just the ones this test looks for: a single sentence
        # left in prose is a line whatever reads this log cannot parse.
        return [json.loads(line) for line in lines]

    def test_what_the_watcher_says_itself_is_an_object_too(self):
        # A leftover in work/, a name in in/ that is not artwork, and the end
        # of the event source: one sentence about a file it imposed, one about
        # a file it would not take, and one about the folder.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(
                    f"said-{watcher.stem}", OPTIONS="--up 2x2", LOG_FORMAT="json"
                )
                (root / "work").mkdir()
                make_pdf(2).save(root / "work" / "book.pdf")
                (root / "in").mkdir()
                (root / "in" / "notes.txt").write_text("not artwork\n")
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 1, finished.stderr)

                said = self.said(finished)
                for entry in said:
                    # The record of a file has a bucket and an exit status;
                    # these have neither, which is how a reader tells them
                    # apart.
                    self.assertEqual(
                        sorted(entry), ["file", "folder", "message", "timestamp"]
                    )
                    self.assertEqual(entry["folder"], str(root))
                    datetime.datetime.strptime(entry["timestamp"], "%Y-%m-%dT%H:%M:%SZ")
                about = {entry["file"]: entry["message"] for entry in said}
                self.assertIn("left over from an earlier run", about["book.pdf"])
                self.assertIn("left in in/", about["notes.txt"])
                self.assertIn(self.ENDED, about[None])
                # Neither the file nor this script's path in front of the
                # sentence: each has a field of its own now.
                self.assertTrue(about[None].startswith("the event source"))

                # And the record of the file it imposed is still on stdout.
                self.assertEqual(json.loads(finished.stdout)["bucket"], "done")

    def test_a_refusal_to_start_is_one_object_with_its_sentence_unwrapped(self):
        # Wrapped across three lines for a terminal; in json the breaks are
        # where a terminal wanted them and nothing else, so they go.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(f"wrap-{watcher.stem}", OUT="in", LOG_FORMAT="json")
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 2, finished.stderr)
                (refusal,) = self.said(finished)
                self.assertIsNone(refusal["file"])
                self.assertIn(
                    "which is the inbox or inside it. The folder would impose",
                    refusal["message"],
                )
                self.assertNotIn("\n", refusal["message"])

    def test_what_another_program_said_keeps_its_own_lines(self):
        # The policy check quotes impose, and impose's lines are what it said,
        # not a terminal's wrapping: they reach the object as \n, escaped.
        for watcher in self.watchers:
            with self.subTest(watcher.name):
                root = self.folder(
                    f"quoted-{watcher.stem}",
                    OPTIONS="--no-such-option",
                    LOG_FORMAT="json",
                )
                finished = self.start(watcher, root)
                self.assertEqual(finished.returncode, 2, finished.stderr)
                (refusal,) = self.said(finished)
                # The break this script wrapped at is a space; the one between
                # argparse's usage line and its error is still there.
                self.assertIn(
                    "does not describe a run this impose can make (exit 2): usage: ",
                    refusal["message"],
                )
                self.assertIn(
                    "\nimpose: error: unrecognized arguments: --no-such-option",
                    refusal["message"],
                )
