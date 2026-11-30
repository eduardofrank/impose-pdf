# Copyright (c) 2026 Eduardo Frank. MIT licensed; see LICENSE.

# pylint: disable=missing-function-docstring

"""How a file arrives at its destination: on disk, and never over another.

The refusals in ``test_unattended`` are the ones made before a run starts.
These are about the last moment of one -- the move from the temporary onto
the name -- which is where a power cut and a second writer both strike, and
where neither can be seen coming from the command line.
"""

import os
import pathlib
import stat
import tempfile
import unittest
from unittest import mock

import pikepdf

from impose import DestinationError
from impose.destination import writing
from impose.job import impose_document

from .support import make_pdf


def _write(target, text: bytes) -> None:
    pathlib.Path(target).write_bytes(text)


class TestANameTakenDuringTheRun(unittest.TestCase):
    """Two writers given one name: the second is refused, not silently lost."""

    def test_the_file_that_got_there_first_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            final = pathlib.Path(folder) / "sheet.pdf"
            with self.assertRaises(DestinationError) as refused:
                with writing(final) as target:
                    _write(target, b"this run")
                    final.write_bytes(b"the other run")
            self.assertEqual(final.read_bytes(), b"the other run")
            self.assertEqual(
                [p.name for p in pathlib.Path(folder).iterdir()], ["sheet.pdf"]
            )
        self.assertIn("appeared while this run was writing it", str(refused.exception))

    def test_asked_to_overwrite_it_replaces_it(self):
        with tempfile.TemporaryDirectory() as folder:
            final = pathlib.Path(folder) / "sheet.pdf"
            with writing(final, overwrite=True) as target:
                _write(target, b"this run")
                final.write_bytes(b"the other run")
            self.assertEqual(final.read_bytes(), b"this run")

    def test_a_symlink_taking_the_name_is_refused_and_not_followed(self):
        with tempfile.TemporaryDirectory() as folder:
            here = pathlib.Path(folder)
            elsewhere = here / "elsewhere.pdf"
            elsewhere.write_bytes(b"not ours")
            final = here / "sheet.pdf"
            with self.assertRaises(DestinationError):
                with writing(final) as target:
                    _write(target, b"this run")
                    final.symlink_to(elsewhere)
            self.assertEqual(elsewhere.read_bytes(), b"not ours")

    def test_a_dangling_symlink_is_a_name_already_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            here = pathlib.Path(folder)
            source = here / "book.pdf"
            make_pdf(8).save(source)
            output = here / "book-out.pdf"
            output.symlink_to(here / "nowhere.pdf")
            with self.assertRaises(DestinationError) as refused:
                impose_document(source, output, schema="nup")
            self.assertTrue(output.is_symlink())
        self.assertIn("is already there", str(refused.exception))

    def test_without_hard_links_it_still_looks_before_it_moves(self):
        # FAT, some SMB mounts: link() is refused outright. The look-then-
        # rename that stands in for it still catches a name taken by then.
        refused_link = OSError(1, "Operation not permitted")
        with tempfile.TemporaryDirectory() as folder:
            final = pathlib.Path(folder) / "sheet.pdf"
            with mock.patch("os.link", side_effect=refused_link):
                with self.assertRaises(DestinationError):
                    with writing(final) as target:
                        _write(target, b"this run")
                        final.write_bytes(b"the other run")
                self.assertEqual(final.read_bytes(), b"the other run")
                final.unlink()
                with writing(final) as target:
                    _write(target, b"this run")
            self.assertEqual(final.read_bytes(), b"this run")
            self.assertEqual(
                [p.name for p in pathlib.Path(folder).iterdir()], ["sheet.pdf"]
            )

    def test_a_press_file_imposed_onto_a_taken_name_is_refused(self):
        # Through the library, the way two folders sharing an outbox meet:
        # the name was free when the run was checked, and is not by the time
        # its sheets are done.
        with tempfile.TemporaryDirectory() as folder:
            here = pathlib.Path(folder)
            source = here / "book.pdf"
            make_pdf(8).save(source)
            output = here / "book-out.pdf"
            save = pikepdf.Pdf.save

            def meanwhile(pdf, target, *args, **kwargs):
                output.write_bytes(b"the other folder's press file")
                return save(pdf, target, *args, **kwargs)

            with mock.patch.object(pikepdf.Pdf, "save", meanwhile):
                with self.assertRaises(DestinationError):
                    impose_document(source, output, schema="nup")
            self.assertEqual(output.read_bytes(), b"the other folder's press file")
            self.assertEqual(
                sorted(p.name for p in here.iterdir()), ["book-out.pdf", "book.pdf"]
            )


class TestOnDiskBeforeItHasAName(unittest.TestCase):
    """The data is flushed before the move, and the directory after it.

    Without the first, a crash can keep the rename and lose the data: on ext4
    and XFS that is a zero-byte press file under the real name, which a RIP
    picks up and a resend cannot replace. A power cut is not something a test
    can arrange, so this is the order of the calls that prevents it.
    """

    def _calls(self, overwrite: bool) -> list[str]:
        seen: list[str] = []
        fsync, link, replace = os.fsync, os.link, os.replace

        def record_fsync(descriptor):
            is_directory = stat.S_ISDIR(os.fstat(descriptor).st_mode)
            seen.append("fsync directory" if is_directory else "fsync file")
            return fsync(descriptor)

        def record(name, real):
            def call(*args, **kwargs):
                seen.append(name)
                return real(*args, **kwargs)

            return call

        with tempfile.TemporaryDirectory() as folder:
            final = pathlib.Path(folder) / "sheet.pdf"
            with (
                mock.patch("os.fsync", record_fsync),
                mock.patch("os.link", record("link", link)),
                mock.patch("os.replace", record("replace", replace)),
            ):
                with writing(final, overwrite=overwrite) as target:
                    _write(target, b"whole")
            self.assertEqual(final.read_bytes(), b"whole")
        return seen

    def test_flushed_then_linked_then_the_directory_flushed(self):
        self.assertEqual(
            self._calls(overwrite=False), ["fsync file", "link", "fsync directory"]
        )

    def test_flushed_then_replaced_then_the_directory_flushed(self):
        self.assertEqual(
            self._calls(overwrite=True), ["fsync file", "replace", "fsync directory"]
        )


if __name__ == "__main__":
    unittest.main()
