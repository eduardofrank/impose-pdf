# Changelog

What changed between two versions of impose, written for whoever installs it:
the shop running a folder, more than the person reading the code. `impose
--version` says which version an install is. Each version is a git tag, `v`
followed by the number, on the commit that set it. The reasoning behind each
change is in that commit's message; this file says what a user will notice.

A line goes under **Unreleased** in the same commit as the change it
describes. A version is cut by moving those lines under a new heading, setting
the number in `pyproject.toml` and `impose/__init__.py`, and tagging that
commit. `tests/test_changelog.py` checks that the three agree. Nothing is
published to PyPI; an install is still from source.

Version numbers follow [Semantic Versioning](https://semver.org/). Before 1.0
a minor version may change behaviour a folder depends on, so read its section
before you upgrade. The things a folder depends on are the exit statuses, the
refusals, the options, and the watchers' buckets and log lines.

## Unreleased

### Changed: the watchers

- A folder dropped into `in/` is named in the log the moment it arrives,
  with a sentence saying nothing inside it is imposed. It used to get one
  line at the next restart. On macOS it is found by the watcher's listing of
  the inbox each second rather than by its event, and named once while it
  stays.
- A PDF whose name starts with a dot is named by the sweep. It used to be
  skipped with nothing said; a Mac's `._` files are still left out.
- The Linux watcher asks inotifywait for `create` events too, to hear a
  folder being made in the inbox.
- On macOS, a slow upload no longer holds up the files that arrive behind
  it. The watcher waits for every file in the inbox to stop growing at
  once, instead of one at a time, and looks through the inbox each second
  for a PDF no event announced.
- `POLL=SECONDS` in a policy, for an inbox on an NFS or SMB share, where
  inotify does not hear a file another machine uploads. The
  folder looks through `in/` that often instead, takes a PDF once it has
  held still for three looks, and needs no inotifywait or fswatch.
- `--once` before the folder: take what is in `in/`, wait for each PDF to
  hold still, file it, and leave — `0` when nothing went to `failed/`, `1`
  when something did. For cron or a systemd timer rather than a service.
- INSTALL.md: installing the command from a tag or a checkout, and a
  watched folder under systemd, under launchd, on a network share or from
  cron, with what each failure on the way looks like.
- `media/installing-impose-on-linux.mp4`: the Linux half of INSTALL.md
  as a four-minute animation, from a bare machine to a folder under
  systemd, with the share and cron variants and the failures on the way.
- `media/installing-impose-on-gentoo.mp4`: the same for Gentoo on a
  systemd profile, with `emerge` and Gentoo's own Python rules.

## 0.4.0 — 2026-12-02

Three changes a folder will see. The watchers need `ps` and refuse to start
without it. A file that appears at the destination while a run is writing it
is now exit 4 rather than replaced, so two runs given one output no longer
both succeed. And `--record` writes no job file for a run that was refused.
Everything else here a folder only notices by not losing work: a second user
can no longer take over a running folder, a press file is on disk before it
has its name, and a file stopped by `TIMEOUT` says so beside it.

### Changed: the folder and outbox locks

- A watcher started as another user no longer takes over a running folder.
  The lock's holder was checked with `kill -0`, which fails on another
  user's process, so the second watcher cleared a live lock as "no longer
  running" and both worked one `work/`, re-imposing each other's files.
- A lock whose pid now belongs to another process -- likely after a reboot
  -- is cleared with a sentence instead of keeping the folder down at exit 2
  until someone removes it. Locks now store their holder's start time, and
  on Linux the boot, beside the pid.
- The watchers need `ps`, and refuse to start without it.

### Changed: a run past `TIMEOUT`

- A file whose run passed the folder's `TIMEOUT` has a sentence beside it in
  `failed/` saying so, at `124` and at `137` -- a run that ignored being
  stopped and was killed ten seconds later. Before, a killed run reached
  `failed/` at `137` with no `.txt` at all. A `137` inside the limit, or with
  no limit set, gets a sentence too, naming memory as the likely cause.

### Changed: writing a file

- A press file, proof or job file is flushed to disk before it takes its
  name, and the directory after. A power cut just after a run could leave the
  press file at zero bytes on ext4 or XFS, which a RIP picks up and a resend
  is refused for.
- Without `--overwrite`, a file that appears at the destination while the
  run is writing is kept, and the run is refused at exit 4. Before, two runs
  given one output both exited 0 and one of the two impositions was lost.
  A dangling symlink at the destination is now refused like any other file
  there, unless `--overwrite`; it used to be replaced.

### Changed: recording a job

- `--record` writes the job file once the run has gone through. Before, it
  was written first, so a run that was then refused -- a section too big for
  the press, a cover with no `--paper-caliper` -- left a job file behind, and
  with `--overwrite` replaced the one that was there. A folder handed that
  file would refuse everything it was sent.

### Changed: speed

- Imposing takes time in proportion to the page count, where it took time
  in proportion to its square. 20000 pages at `--up 2x2` take 3.5 s on
  Linux, from 20 s, and 4000 take 0.7 s, from 1.3 s; memory is unchanged.
  A folder whose `TIMEOUT` was picked from the old figures has room to spare.

### Added: a promise about stored jobs

- The README says what a job file can rely on across versions: within
  `"version": 1` no key is renamed, removed or given another meaning, and a
  later edition does not stop the earlier one being read. The suite now
  imposes the job each schema's `--record` wrote at 0.3.0, on every run.

### Changed: the watchers

- A file whose run was going when the watcher went down twice running is
  filed in `failed/` at the next start, as `book.pdf: failed (-)` with a
  sentence beside it, instead of being run again. Before, a file that takes
  the whole service down with it — systemd-oomd, say — was run at every
  restart, and the files behind it were never reached. In JSON its `exit` and
  `duration` are `null`. A restart in the middle of an ordinary job still
  runs the file again, once.

## 0.3.0 — 2026-11-26

Two changes a folder will see. The watcher's own messages are JSON when the
policy asks for JSON, so a `jq` command copied from RUNNING.md before this
version needs the change described below. And a cover whose output names its
artwork is now refused at exit 4.

### Changed: the watchers

- A PDF the watcher cannot claim gets a log line,
  `book.pdf: cannot be claimed, so it stays in in/`, with the reason after it.
  Before, it stayed in `in/` and nothing was logged. On Linux, this happens
  when the upload belongs to an account the folder's user cannot write as.
- The macOS watcher looks through `in/` again when FSEvents says it dropped
  events, as the Linux one does on an inotify overflow. It logs a line saying
  so. Before, those files waited in `in/` for a restart.
- With `LOG_FORMAT=json`, the watcher's own messages are JSON objects too,
  still on stderr: `timestamp`, `folder`, `file` (or `null`) and `message`,
  with no `bucket` or `exit`. Before, they were prose in the same log, and
  `jq` stopped at the first one. RUNNING.md's morning-check `jq` commands now
  pick the file records out with `has("bucket")`; if you copied the old ones,
  change them the same way. A refusal that comes before the policy is read
  is still text.

### Changed: covers

- A cover whose `-o` or `--proof` names its `--artwork` file is refused at
  exit 4, with or without `--overwrite`, as one naming the text block already
  was. Called as a library, `impose_cover` refuses an output that names either
  file. Before, nothing compared the artwork's path with the output, and the
  library compared neither, so the sheets could be written over a file the
  run was made from.
- `impose cover --overwrite` replaces an existing press file or proof, as it
  does for every other schema. Before, it accepted the option, ignored it, and
  refused at exit 4.

## 0.2.0 — 2026-11-19

The fixes from an audit of the watched folder and the project. Several change
what a folder sees: a file 0.1.0 imposed at exit 0 may now be refused at
exit 3, and there is a new status, 70. Read this section before you upgrade a
folder.

### Changed: files that are now refused

- A page with no MediaBox, or one that is not four numbers, is refused at
  exit 3. 0.1.0 imposed the US Letter page QPDF put in its place, at exit 0.
  No option brings that back.
- A file whose page tree held something that is not a page is refused at
  exit 3, as a rebuilt page count already was. 0.1.0 imposed it a page short,
  at exit 0. `--damaged recover` imposes what can be read, with a note.
- A mark colour other than `registration` or `black` in a job file is refused
  at exit 1. 0.1.0 drew registration marks for any other word, `"blak"`
  included.

### Changed: exit statuses

- `70` is a fault in impose itself, followed by its traceback. 0.1.0 reported
  an unexpected exception as `1`, which a folder files as the customer's
  problem. A watcher files a `70` in `failed/`.
- A malformed file that used to stop impose with a traceback now gets a
  sentence and exit 3.

### Changed: the watchers

- A watcher whose event source ends, or is missing, exits 1 with a sentence,
  or refuses to start at exit 2. 0.1.0 exited 0, which a service manager does
  not restart.
- `systemctl stop` no longer leaves the unit marked failed.
- A resend under a name already filed goes beside the earlier file, with the
  time in its name. 0.1.0 replaced it.
- Any spelling of `.pdf` is taken, and only an ordinary file: a link or a pipe
  under a PDF's name is removed, not imposed. What is not artwork is left in
  `in/` and named once a sweep.
- `TIMEOUT` in `policy.conf` limits one run, so that one file cannot stop a
  folder.
- Under systemd, one file running out of memory no longer stops and restarts
  the whole watcher.
- A leftover whose press file is already there is explained, not just failed.
- On Linux, events the kernel dropped send the watcher back through `in/`.
- The macOS watcher hears a file renamed into the folder.

### Changed: requirements

- pikepdf 10 or later. 0.1.0 said 9, but failed 19 tests on 9.0.0, and on
  10.0.0 could not write to a device such as `/dev/stdout`.
- Type information ships with the package (`py.typed`).

## 0.1.0 — 2026-11-15

The first version given a number. Every install before 0.2.0 reports it, and
`v0.1.0` tags the commit the audit was run against. This is what it does.

### Imposing

- Eight schemas: `saddle`, `perfect`, `nup`, `cutstack`, `steprepeat`,
  `signature`, `gang` and `cover`, plus `fit`, which says how many fit on a
  sheet and what the leftovers cost. `run` imposes a stored job file.
- Everything in PDF points. Sizes accept mm, cm, in, pt and pc.
- Press profiles, or a press of your own given by sheet, border and gripper
  edge.
- Creep per leaf, bindery limits, signature folding, folded sections for
  perfect binding, and several copies of a bound job on one sheet.
- Cut, fold and registration marks, a colour bar, a cutter path on an ISO 19593
  Cutting layer, a control strip, and a slug line set in the bundled typeface,
  subset and embedded.
- PDF/X OutputIntent and conformance keys carried through to the press file.
- `--dry-run` describes the job that would run, without writing it.
- Job files with the same fields as the command. A job file with no source is
  a watched folder's policy.

### Refusing rather than guessing

- Mixed page sizes, orientations and offsets are refused, and the page is
  named.
- A page with no TrimBox is refused. `--trim-from mediabox` opts in to using
  the MediaBox. `--expect-size` refuses work that is not the finished size a
  folder is for.
- If QPDF had to rebuild the page count, the file is refused rather than
  imposed short. `--damaged recover` opts in to imposing it anyway.

### Running unattended

- Exit statuses a watcher can route on: `0` done, `1` the job, `2` the
  arguments, `3` the source, `4` the destination.
- The press file appears whole or not at all, and nothing is overwritten
  unless asked. A run stopped by SIGTERM or Ctrl-C leaves no temporary file
  behind.
- Reference watchers for Linux (inotify) and macOS (fswatch), a systemd
  template and a launchd plist, shipped with the package. `impose-hotfolder`
  hands them out.
- A watched folder's `policy.conf` sets a schema, options and
  `LOG_FORMAT=json`. Each folder has one watcher and one outbox, and both are
  enforced.
- Files are filed in `done/`, `rejected/` or `failed/` by exit status, with
  impose's sentence beside each one.
- A restart sweeps up what is left in `in/` and `work/`.

### Requirements

- Python 3.10 to 3.14, and pikepdf 9 or later, the only runtime dependency.
