# Copyright (c) 2026 Eduardo Frank. MIT licensed; see LICENSE.

# pylint: disable=missing-class-docstring,missing-function-docstring

"""A watched folder that looks through its inbox rather than being told.

Two ways of looking: `POLL` in the policy, for a folder that runs as a
service, and `--once`, for a run that takes what is there and leaves.

`POLL` in a policy is for an inbox on a network share, where inotify does not
hear a file another machine writes, and FSEvents is not to be relied on. These run the watchers for
real, with no event source on the PATH that would answer, and stop them the
way a service manager does.
"""

import os
import signal
import subprocess
import sys
import time

from .support import make_pdf
from .test_watched_folder import WatchedFolder


class PollingFolder(WatchedFolder):
    """A watcher run live, with event sources that say so if they are run."""

    def setUp(self):
        super().setUp()
        # An event source that says it was run, so that a folder which polls
        # and still reached for one is caught rather than quietly fed.
        for stub in ("inotifywait", "fswatch"):
            (self.bin / stub).write_text(
                f"#!/bin/sh\necho '{stub} was run' >&2\nexit 0\n", encoding="utf-8"
            )
        self.polling = tuple(
            watcher
            for watcher in self.watchers
            # BSD stat, which only a Mac has, is the macOS watcher's.
            if watcher.name != "watch-fswatch.sh" or sys.platform == "darwin"
        )

    def running(self, watcher, root):
        """Start *watcher* on *root* in a group of its own, as a service runs."""
        started = subprocess.Popen(  # pylint: disable=consider-using-with
            [str(watcher), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
            env={**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"},
        )
        self.addCleanup(self.stopped, started)
        return started

    @staticmethod
    def stopped(started):
        """Stop the whole group, as `systemctl stop` does, and give back its output."""
        if started.poll() is None:
            os.killpg(started.pid, signal.SIGTERM)
        stdout, stderr = started.communicate(timeout=60)
        return started.returncode, stdout, stderr

    @staticmethod
    def until(condition, seconds=30):
        deadline = time.monotonic() + seconds
        while not condition():
            if time.monotonic() > deadline:
                return False
            time.sleep(0.1)
        return True


class TestAFolderThatPolls(PollingFolder):
    """Taken from the listing, not from an event, and only once it holds still."""

    def test_what_arrives_is_taken_with_nothing_to_announce_it(self):
        # One file there before the start, one after, and a folder: what an
        # inbox on a share looks like to a watcher nobody tells anything.
        # Both watchers at once, since the waiting is wall-clock time.
        runs = []
        for watcher in self.polling:
            root = self.folder(f"poll-{watcher.stem}", OPTIONS="--up 1x1", POLL=1)
            (root / "in").mkdir()
            make_pdf(1).save(root / "in" / "before.pdf")
            runs.append((watcher, root, self.running(watcher, root)))
        for _, root, _ in runs:
            self.assertTrue(
                self.until(lambda r=root: (r / "done" / "before.pdf").exists())
            )
            make_pdf(1).save(self.root / "after.pdf")
            os.rename(self.root / "after.pdf", root / "in" / "after.pdf")
            (root / "in" / "job1").mkdir()
        for _, root, _ in runs:
            self.assertTrue(
                self.until(lambda r=root: (r / "done" / "after.pdf").exists())
            )
        # Two more looks, to see the folder is not named again.
        time.sleep(2.5)
        for watcher, root, started in runs:
            with self.subTest(watcher.name):
                status, stdout, stderr = self.stopped(started)
                self.assertEqual(status, 143, stderr)
                self.assertIn("before.pdf: done (0)", stdout)
                self.assertIn("after.pdf: done (0)", stdout)
                self.assertNotIn("was run", stderr)
                self.assertEqual(stderr.count("job1: a folder"), 1, stderr)

    def test_a_file_still_arriving_is_left_until_it_holds_still(self):
        # Written in six pieces a second apart, the way a slow share delivers
        # one. Taken early, impose refuses it at 3 and it is rejected; taken
        # once it has held still for three looks, it is done.
        make_pdf(2).save(self.root / "whole.pdf")
        data = (self.root / "whole.pdf").read_bytes()
        piece = len(data) // 6 + 1
        runs = []
        for watcher in self.polling:
            root = self.folder(f"slow-{watcher.stem}", OPTIONS="--up 1x1", POLL=1)
            (root / "in").mkdir()
            runs.append((watcher, root, self.running(watcher, root)))
        arriving = [(root / "in" / "slow.pdf").open("wb") for _, root, _ in runs]
        try:
            for start in range(0, len(data), piece):
                for written in arriving:
                    written.write(data[start : start + piece])
                    written.flush()
                time.sleep(1)
        finally:
            for written in arriving:
                written.close()
        for watcher, root, started in runs:
            with self.subTest(watcher.name):
                self.assertTrue(
                    self.until(lambda r=root: (r / "done" / "slow.pdf").exists())
                )
                # The line is logged after the file is filed, with nothing on
                # disk to wait for in between.
                time.sleep(1)
                status, stdout, stderr = self.stopped(started)
                self.assertEqual(status, 143, stderr)
                self.assertIn("slow.pdf: done (0)", stdout)
                self.assertNotIn("rejected", stdout)

    def test_poll_is_whole_seconds_or_a_refusal_to_start(self):
        for watcher in self.watchers:
            for value in ("2s", "0", "1.5"):
                with self.subTest(watcher.name, value=value):
                    root = self.folder(f"poll-{value}-{watcher.stem}", POLL=value)
                    finished = self.start(watcher, root)
                    self.assertEqual(finished.returncode, 2, finished.stderr)
                    self.assertIn(
                        f"POLL={value} is not a whole number of seconds",
                        finished.stderr,
                    )
                    self.assertFalse((root / ".watcher.lock").exists())


class TestOnceThrough(PollingFolder):
    """`--once`: take what is in the inbox, wait for it to hold still, and leave."""

    def once(self, watcher, root):
        # With SIGPIPE ignored, as systemd starts a service and as Python
        # leaves it for a child that does not restore it: the end of a run
        # then reaches the looking loop as a failed write, not as a signal.
        return subprocess.run(
            [str(watcher), "--once", str(root)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
            restore_signals=False,
            env={**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"},
        )

    def test_an_empty_inbox_is_a_run_with_nothing_to_do(self):
        for watcher in self.polling:
            with self.subTest(watcher.name):
                root = self.folder(f"empty-{watcher.stem}")
                finished = self.once(watcher, root)
                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertIn("so this run is over: 0 filed.", finished.stderr)
                self.assertNotIn("was run", finished.stderr)
                self.assertNotIn("write error", finished.stderr)
                self.assertFalse((root / ".watcher.lock").exists())
                self.assertFalse((root / "out" / ".impose-writer.lock").exists())

    def test_what_is_there_is_filed_including_what_is_still_arriving(self):
        # One whole PDF, one that is not a PDF at all, and one still being
        # written when the run starts, in six pieces a second apart. The run
        # waits for the last one rather than taking it half-written, files
        # all three, and leaves with 0: a rejection is the customer's to fix,
        # not a run that failed.
        make_pdf(2).save(self.root / "whole.pdf")
        data = (self.root / "whole.pdf").read_bytes()
        piece = len(data) // 6 + 1
        runs = []
        for watcher in self.polling:
            root = self.folder(f"once-{watcher.stem}", OPTIONS="--up 1x1")
            (root / "in").mkdir()
            make_pdf(1).save(root / "in" / "ready.pdf")
            (root / "in" / "notes.pdf").write_text("not a PDF", encoding="utf-8")
            slow = (root / "in" / "slow.pdf").open(
                "wb"
            )  # pylint: disable=consider-using-with
            slow.write(data[:piece])
            slow.flush()
            runs.append((watcher, root, slow, self.once_started(watcher, root)))
        for start in range(piece, len(data), piece):
            time.sleep(1)
            for _, _, slow, _ in runs:
                slow.write(data[start : start + piece])
                slow.flush()
        for watcher, root, slow, started in runs:
            slow.close()
            with self.subTest(watcher.name):
                stdout, stderr = started.communicate(timeout=120)
                self.assertEqual(started.returncode, 0, stderr)
                self.assertIn("ready.pdf: done (0)", stdout)
                self.assertIn("slow.pdf: done (0)", stdout)
                self.assertIn("notes.pdf: rejected (3)", stdout)
                self.assertIn("so this run is over: 3 filed.", stderr)
                self.assertEqual(sorted(p.name for p in (root / "in").iterdir()), [])
                self.assertFalse((root / ".watcher.lock").exists())

    def test_a_file_filed_to_failed_is_a_run_that_failed(self):
        # A press file already at the name is exit 4, the environment's
        # problem, and so failed/: the run says how many, and leaves with 1.
        for watcher in self.polling:
            with self.subTest(watcher.name):
                root = self.folder(f"failed-{watcher.stem}", OPTIONS="--up 1x1")
                (root / "in").mkdir()
                (root / "out").mkdir()
                make_pdf(1).save(root / "in" / "book.pdf")
                make_pdf(1).save(root / "out" / "book.pdf")
                finished = self.once(watcher, root)
                self.assertEqual(finished.returncode, 1, finished.stderr)
                self.assertIn("book.pdf: failed (4)", finished.stdout)
                self.assertIn("1 filed, 1 of them to failed/.", finished.stderr)

    def once_started(self, watcher, root):
        started = subprocess.Popen(  # pylint: disable=consider-using-with
            [str(watcher), "--once", str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
            env={**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"},
        )
        self.addCleanup(self.stopped, started)
        return started
