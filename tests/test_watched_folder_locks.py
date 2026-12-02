# Copyright (c) 2026 Eduardo Frank. MIT licensed; see LICENSE.

# pylint: disable=missing-class-docstring,missing-function-docstring

"""The watchers' two locks: one watcher a folder, and one folder an outbox.

Each is a directory made with `mkdir` and holding the pid that made it, and
the hard part of both is deciding when one has been left behind. Split out
of `tests/test_watched_folder.py`, whose `WatchedFolder` these use, when that
module passed pylint's line cap.
"""

import os
import pathlib
import subprocess
import sys

from .test_watched_folder import WatchedFolder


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
