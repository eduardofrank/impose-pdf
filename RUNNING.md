# How we run impose in this shop

The operating procedure for the folders: what they are called, what goes in a
policy and what is left alone, what a status means at seven in the morning,
how to clear a stuck lock, how to add a folder, and what more a folder needs
when it takes files from outside the shop.

This page is what you do. [README.md](README.md) is why — [Running from a
watched folder](README.md#running-from-a-watched-folder) has the measurements
behind every refusal named here, and [A job the shop can
store](README.md#a-job-the-shop-can-store) has the full list of job keys.
Nothing on this page is enforced by impose: it is this shop's convention. The
one part a machine cares about is the folder's name, which the unit file turns
into the service's.

## One folder, one schema, one policy

A folder's options are statements about what arrives in *that* folder.
`--expect-size A4` is one, and a folder that takes two finished sizes cannot
make it. Two sizes is two folders, and folders are cheap: a directory, a
four-line policy, and a `systemctl enable`.

So: nothing is ever imposed by hand into a watched folder's `out/`, and no
folder is ever taught a second schema. If a job does not fit a folder we have,
it gets one — see [Adding a folder](#adding-a-folder).

## What the folders are called

`<finished size>-<schema>`, in lowercase letters, digits and hyphens, with a
third part when we do the same schema two ways:

```
a4-nup   a6-saddle   a5-perfect   card-steprepeat   a5-perfect-uncoated
```

The name is not decoration. It becomes the service, so it is the name in every
start, stop and log line:

| | |
|---|---|
| the folder, on Linux  | `/srv/impose/a4-nup` |
| the folder, on macOS | `/Users/Shared/impose/a4-nup` |
| the unit | `systemctl restart impose-folder@a4-nup` |
| the launchd label | `impose-folder.a4-nup` |
| the journal | `journalctl -fu impose-folder@a4-nup`, tagged `impose-a4-nup` |

Keep to those characters. A systemd instance name takes letters, digits and
hyphens literally; a space or a slash has to go through `systemd-escape`
first, and a name nobody can type is a folder nobody restarts. That part is
from the systemd documentation rather than measured here — see the caveat in
[One folder, one service](README.md#one-folder-one-service).

Inside the folder you write one file. The watcher makes the rest on its first
start:

| directory | what it holds |
|---|---|
| `policy.conf` | what this folder is for. The only file you write |
| `in/` | the inbox. The only directory anything outside this folder writes to |
| `work/` | a claimed file, for exactly as long as impose is reading it |
| `out/` | press files. Outside the watch path, which is the point |
| `proof/` | proofs, if the policy asks for them. Never in `out/` |
| `done/` | the artwork, imposed |
| `rejected/` | the artwork, turned away: the file or the job |
| `failed/` | the artwork, not imposed: the environment |
| `.watcher.lock/` | held by the one watcher working this folder |
| `out/.impose-writer.lock/` | this folder's claim on its outbox, and the same inside `proof/` |

No file is ever in two of them, and which of the last three a file is in *is*
the answer to what happened to it. A file lands beside a `book.pdf.txt` holding
what impose said about it, so `rejected/` answers its own question without
anybody opening a log.

## What goes where: policy, ticket, default

Three places a setting can live, and the choice is not a matter of taste.

**`policy.conf`, and nowhere else: the three per-run options.** `--trim-from`,
`--damaged` and `--overwrite` are judgements somebody makes about a file, and
a job file is forbidden to carry them. Put them in `OPTIONS`, which is where
somebody chose them for this folder:

```
SCHEMA=nup
OPTIONS=--up 1x2 --trim-from mediabox --expect-size A4
PROOF=proof
```

A job file that names one is refused, and says which:

```console
$ impose run a4-nup.json minutes.pdf -o out/minutes.pdf
impose: a4-nup.json has 'trim_from', which is not a field of a job.
```

`OPTIONS` reaches impose split on whitespace, so an option whose value has a
space in it wants the ticket instead.

**`TIMEOUT`, in every folder somebody else fills.** Whole seconds one file may
take before its run is stopped and the file goes to `failed/` at `124`, or
`137` if the run would not stop and was killed ten seconds later. It is
in the policy because the right number is a fact about the folder: the
largest job it is meant to take, with room. Unset is no limit, and a folder
with no limit is stopped by the first file that never finishes. It needs GNU
`timeout`, and a folder that asks for a limit nothing can enforce refuses to
start.

**`POLL`, where the inbox is a network share.** Whole seconds between looks
through `in/`. inotify does not hear what another machine writes to an NFS
or SMB share — inotify(7) says so — and FSEvents is not to be relied on
there either, so a folder whose uploads arrive that way
must look rather than listen. A PDF is taken once it has held still for
three looks. Unset is to be told, which is right for a local disk.

**`LOG_FORMAT`, where the log is read by something rather than somebody.**
The default is a sentence a file — `book.pdf: done (0)` — and it is the right
thing for a folder somebody watches. A folder whose journal feeds a dashboard,
a nightly count or an alert wants `LOG_FORMAT=json` in its policy instead:
one object a file, on one line, carrying the folder, the file, the bucket,
impose's exit status, how long impose took and what it said. The watcher's
own sentences become objects too, so every line of the log parses. It goes in the
policy and not in the ticket, because who reads this folder's log is a fact
about the folder. The fields are in the README.

**The job ticket: everything the bindery told us, and anything too long for a
line.** `JOB=` in the policy, a JSON file beside it. What belongs there:

- `expect_size` — **in every folder, one way or the other**: `--expect-size`
  in `OPTIONS` where the policy is a schema and a line, `expect_size` in the
  ticket where it is a file. It is the only check a job carries, and it is what
  makes `--trim-from mediabox` safe to stand: stored,
  `trim_from` would mean *assume a finished size for every file this folder is
  ever handed*, where `expect_size` means *refuse any file that is not this
  size*. One of those stops being checked; the other is the check.
- `press`, `sheet` — only when the folder is not for the house default.
- `paper_caliper`, `section_pages`, `grind`, `lap`, `hinge`, `cover_caliper` —
  bindery figures. They come from the bindery, never from the file.
- `gutters`, `marks` — only where the knife or the cutter wants something the
  default does not give.

**Everything else: left alone.** These are what a run decides when nobody asks
it to decide anything, and a folder that writes them down has frozen them at
today's value for good:

| key | default |
|---|---|
| `press` | `indigo-5000` |
| `bleed` | 2 mm (5.669 pt) |
| `marks` | registration colour, 2 mm offset, 3 mm long, 0.25 pt wide |
| `page` | `imageable` |
| `lay` | `center` |
| `orientation` | `auto` |
| `fold` | `auto` |
| `max_nested_sheets` | 15 |
| `paper_caliper`, `grind`, `lap` | 0 |
| `registration`, `colour_bar`, `cut`, `slug` | off |
| `cut_name` | `CutContour` |
| `slug_size` | 8 pt |

**Write the ticket by hand. Do not `--record` it into a folder.** `--record`
writes the job it just ran *in full*: for the A4 n-up policy above, 24 keys,
defaults and all. That is the right tool for finding out what a run actually
decided, and the wrong file to leave in a folder, because every default it
froze stops following impose. Written by hand the same policy is four keys —

```json
{
  "version": 1,
  "schema": "nup",
  "up": "1x2",
  "expect_size": "210mmx297mm"
}
```

— and imposes the same sheets. Measured on an 8-page A4 export: both give
`n-up: 8 pages onto 2 sheet(s) at 2 up (1 × 2 turned), page 310 × 450 mm on
indigo-5000; finished page 210 × 297 mm`, and the two sheets carry the same
forty operators each, differing only in the generated names of the resources
they place.

`--record` does say what it is leaving out, which is worth reading once:

```console
$ impose nup minutes.pdf -o out/rec.pdf --up 1x2 --trim-from mediabox \
    --expect-size A4 --record a4-nup.json -q
impose: warning: --trim-from mediabox applies to this run only and is not in
a4-nup.json. That job will refuse a page with no TrimBox, as any stored job
does.
```

## What the exit codes mean in practice

The status is the whole of what the watcher knows, and it is what decides the
bucket. There are six, and the split is about who fixes it:

| exit | bucket | whose problem | what you do |
|---|---|---|---|
| `0` | `done/` | nobody's | nothing |
| `1` | `rejected/` | the way the job is described, or artwork for another job | read the `.txt`, send the file back |
| `2` | — | the policy | the watcher refuses to start; see below |
| `3` | `rejected/` | the file: missing, unreadable, still copying, no pages, a page with no size | ask for the file again |
| `4` | `failed/` | a shelf somebody has to clear | clear it, move the file back to `in/` |
| `70` | `failed/` | impose: a bug in it | send the `.txt` to whoever maintains impose |

Only `4` is worth running again unchanged. A `70` is the one whose `.txt` is
long: a sentence saying the fault is impose's, then a Python stack trace,
which is the part a maintainer needs. The file is not at fault as far as
anybody knows, and it will do the same thing if it is run again. The first
five measured on the same folder:

```console
$ impose nup minutes.pdf -o out/minutes.pdf --up 1x2 --trim-from mediabox --expect-size A4
impose: warning: No TrimBox on all 8 pages: the finished size 210 × 297 mm was
taken from the MediaBox, as this run asked. Check it is the finished page and
not the sheet the artwork was drawn on, which carries whatever bleed and marks
came with it.
n-up: 8 pages onto 2 sheet(s) at 2 up (1 × 2 turned), page 310 × 450 mm on indigo-5000; finished page 210 × 297 mm
wrote out/minutes.pdf
proof proof/minutes.pdf                                                        # 0

$ impose nup flattened.pdf -o out/flattened.pdf --up 1x2 --trim-from mediabox --expect-size A4
impose: Page 1 is 216 × 303 mm taken from its MediaBox, and this run expects
210 × 297 mm. Either this is not artwork for that job, or the size this run was
told to expect is wrong.                                                       # 1

$ impose nup minutes.pdf -o out/x.pdf --up 1x2 --expect-size A$
impose nup: error: argument --expect-size: Cannot read 'A$' as a paper size.
Use a name such as A4 or SRA3, or WIDTHxHEIGHT such as 320mmx450mm.            # 2

$ impose nup missing.pdf -o out/missing.pdf --up 1x2 --expect-size A4
impose: No such file: missing.pdf                                              # 3

$ impose nup minutes.pdf -o out/minutes.pdf --up 1x2 --trim-from mediabox --expect-size A4
impose: out/minutes.pdf is already there, and that press file is not replaced
without being asked: the file now at that name may be the one already on the
press. Write to another name, or ask for it to be overwritten.                 # 4
```

Five more statuses a folder produces, none of which is impose deciding
anything:

- **`2` never reaches a file.** It is the watcher refusing to start, and the
  only status a refusal uses, which is why the unit carries
  `RestartPreventExitStatus=2`: a policy that is wrong now is wrong in five
  seconds. Read the sentence at the top of `journalctl -u impose-folder@NAME`.
  No `inotifywait` on the service's `PATH` is one of these.
- **`1` on the unit, with no file named, is the event source ending.**
  `inotifywait` crashed, was killed, or lost its watch with the mount under
  it. The watcher says so and leaves, and the unit starts it again in five
  seconds; the sweep takes whatever arrived in between. Once is a restart.
  Every few minutes is something wrong with the mount.
- **`127` is `impose` not being on the service's `PATH`.** This is the
  commonest way a folder fails, because systemd and launchd each hand a job a
  `PATH` of their own, and the folder works perfectly from your terminal.
  The startup check turns it into one sentence at boot instead of a `failed/`
  bucket holding a copy of everything the folder was ever sent.
- **`143` and `130` are a stop**, SIGTERM and Ctrl-C, `128 +` the signal.
  They go to `failed/`, which is right: nothing was wrong with the file.
- **`124` is the folder's own `TIMEOUT`.** The run took longer than the
  policy allows and was stopped. `137` after at least `TIMEOUT` seconds is
  the same, for a run that ignored being asked and was killed; the sentence
  beside the file says which. A `137` sooner than that is a kill from
  outside, in practice memory, and its sentence says that instead. Either the limit is too small for that
  job — a 20000-page book is a few seconds — or the file is one impose
  does not finish, which is worth sending to whoever maintains it. Raise
  the limit and `mv failed/book.pdf in/`, or don't.

A warning is not a status. A book too thick to staple, a colour bar left off,
a MediaBox taken as the finished size — all of those go to the journal and the
file still lands in `done/`. `--expect-size` is how a folder turns the ones
that matter into refusals, since there is nobody at the terminal to read a
warning.

## The morning check

```bash
systemctl status 'impose-folder@*'                      # all of them, at once
ls /srv/impose/*/failed /srv/impose/*/rejected          # anything to answer for
journalctl -u impose-folder@a4-nup --since yesterday
```

What each thing you find means:

- **A file in `work/` and the service running.** Normal: that is a file being
  imposed. The same file ten minutes later is not — it was imposed but could
  not be filed, which is a full disk or a bucket somebody chmodded. The
  sentence is in the journal, and the next restart sweeps the file up.
- **A file in `rejected/`.** Read `book.pdf.txt` beside it; that is what
  impose said. Send the file back with that sentence. Do not resend it
  unchanged: a `1` or a `3` is not going to come out differently.
- **A file in `failed/`.** The environment. Clear whatever it names, then
  `mv failed/book.pdf in/` — and `rm failed/book.pdf.txt` with it, or
  yesterday's reason sits in the bucket after the file has gone.
- **Something in `in/` that is not a PDF.** Left there on purpose: the folder
  takes a name ending in `.pdf`, in any case, and moves nothing else, because
  the usual stranger is an upload under its temporary name. Anything still
  there at a restart is named in the journal — `notes.txt: left in in/`,
  and a PDF whose name starts with a dot is named the same way. A directory
  is the common one: somebody sent a job as a folder of files. It is named
  when it arrives — `job1: a folder, and in/ imposes only the PDFs put in it
  directly` — and nothing inside it is imposed. Move the PDFs out of it into
  `in/` and take the folder away by hand.
- **`events for …/in were dropped by the kernel; looking through it again`**
  in the journal on Linux, or **`FSEvents asked for …/in to be looked through
  again`** on macOS. More arrived at once than could be queued, or
  the folder was stuck on one file while they did. Nothing is lost: the
  watcher swept `in/` again there and then. Often is a sign the folder is
  being fed faster than one file at a time can keep up with.
- **Files in `in/` and the service up.** The event source is running and
  hearing nothing, which is a share remounted under it, or an inbox on a
  share that other machines write to, more often than anything else. An
  event source that *ends* is not this case — the watcher leaves with `1`
  and is restarted. `systemctl restart impose-folder@NAME`; the sweep takes
  everything already sitting there, which is exactly what the sweep is for.
  If the uploads come from another machine over NFS or SMB, they will never
  be announced: set `POLL=2` in the policy, and the folder looks for them.
- **`done/book.20261116T095411Z.pdf` beside `done/book.pdf`.** A resend: the
  name was already filed, so the new file went in beside it rather than over
  it, stamped with when its run started. The plain name is the earlier one.
  The same in `rejected/` and `failed/`.
- **A file in `failed/` at `4`, first thing after a restart.** Look at the
  journal line above it. If the watcher said `out/` already held a press file
  of that name, the earlier run was probably stopped after writing the press
  file and before filing the artwork — a reboot, a `systemctl stop`, a kill.
  impose moves a press file into place whole or not at all, so the one in
  `out/` is complete. Check it is the job you expect, then
  `mv failed/book.pdf done/` and remove the `.txt`.
- **A resend of a name already in `out/`.** Exit `4`, by design. Move the old
  press file aside, or put `--overwrite` in that folder's `OPTIONS` if the
  folder is one where the latest file always wins.
- **A folder that will not start, naming another folder's outbox.** Two
  policies have been pointed at one directory. Give this one its own, under
  the shared directory if a RIP reads that. Nothing is lost by the refusal;
  it is the configuration that would have lost a press file.
- **A press file that vanished with nobody reporting a failure.** If `OUT` is
  shared with anything that is not one of these watchers — the RIP writing
  back, somebody copying by hand, another shop's tool — no claim covers it,
  and the last writer of a name wins. A directory impose writes press files
  into is impose's to write.
- **`cannot be claimed, so it stays in in/`.** The watcher could not
  hard-link the file into `work/`, and it has not touched it. The line after
  says why. Most often the file belongs to another account that the folder's
  user cannot write as, which is what an upload service with the wrong
  umask produces. Fix the ownership or the umask, then restart the folder,
  and the sweep picks the file up.

For a folder that carries `LOG_FORMAT=json`, the second and third commands
above are one command:

```bash
journalctl -u impose-folder@a4-nup --since 06:00 -o cat |
    jq -r 'select(has("bucket") and .bucket != "done") | "\(.file): \(.bucket) (\(.exit))"'

journalctl -u impose-folder@a4-nup --since 06:00 -o cat |
    jq -rs 'map(select(has("bucket"))) | group_by(.bucket)[] | "\(.[0].bucket) \(length) files"'
```

What the watcher said on its own account, which is the rest of what the third
command shows, has one of its own:

```bash
journalctl -u impose-folder@a4-nup --since 06:00 -o cat |
    jq -r 'select(has("bucket") | not) | "\(.file // "folder"): \(.message)"'
```

`-o cat` is what leaves the line as the watcher wrote it, with systemd's own
prefix off the front. `has("bucket")` is what tells a file's record from one
of the watcher's own sentences, which are objects too and have no bucket. All
three jq programs were run against the lines a folder writes; the `journalctl`
in front of them is the part this laptop cannot try.

## Keeping it running

Four things a folder needs that are not the folder, and that nothing in the
package does for you. Each recipe below was run on systemd 255 unless it says
otherwise.

**Something has to empty the buckets.** `done/` and `rejected/` keep every
file the folder was ever sent, by design, and nothing here removes one. On
Linux that is a line each for `systemd-tmpfiles`, which already runs daily:

```
# /etc/tmpfiles.d/impose.conf
e /srv/impose/*/done     - - - 30d
e /srv/impose/*/rejected - - - 30d
```

`e` cleans what is inside a directory and leaves the directory, and the glob
covers every folder. Measured with the age set to five seconds: the files
older than that gone with their `.txt`, the one filed since still there, the
service untouched. The age is counted from when the watcher filed the file,
not from the date the artwork arrived with: a file dated 2020 and filed a
moment ago survived a one-hour rule, measured, because filing changes its
status time and tmpfiles goes by the newest time a file has.

Not `failed/`. A file there is waiting for a person, and a bucket that
empties itself after thirty days is one nobody had to look at. Not `out/`
either, unless nothing collects from it — if a RIP does, the RIP empties it.
On macOS the same thing is `find ~/impose/*/done -type f -mtime +30 -delete`
from a LaunchAgent on a calendar interval; that one has not been run here.

**Something has to say so when a folder needs a person.** There are two
events worth being told about, and systemd has a hook for each. A unit that
fails — a policy that will not start, an event source that died — is
`OnFailure=`; a file arriving in `failed/` is a path unit.

```ini
# /etc/systemd/system/impose-notify@.service
[Unit]
Description=Tell somebody about %i

[Service]
Type=oneshot
ExecStart=/usr/local/libexec/impose-notify %i
```

```ini
# /etc/systemd/system/impose-failed@.path        enable one per folder
[Path]
PathChanged=/srv/impose/%i/failed
Unit=impose-notify@failed-%i.service

[Install]
WantedBy=multi-user.target
```

```ini
# /etc/systemd/system/impose-folder@.service.d/notify.conf
[Unit]
OnFailure=impose-notify@unit-%i.service
```

`impose-notify` is yours to write, because how a shop is told is the shop's:
mail, a chat hook, a light on a wall. It is handed `failed-a4-nup` or
`unit-a4-nup`. Two things measured that are worth knowing before writing it.
`PathChanged` and not `DirectoryNotEmpty`: the second fires again every time
the notifier finishes for as long as the bucket has anything in it, five
times in a few seconds for one file and then the path unit gives up with a
start limit. And `PathChanged` fires when a file leaves the bucket as well as
when one arrives, so have the script look and say nothing about an empty one
— with that, two failures were two notifications and clearing the bucket was
none. `OnFailure` fires on every failure, including the one a restart is
about to fix: an event source killed under the unit notified once and the
folder was running again five seconds later.

For a count rather than an alarm, a folder with `LOG_FORMAT=json` answers it
from the journal: the commands are under [the morning check](#the-morning-check).

**The log has to be rotated where there is no journal.** journald does its
own. The launchd agent writes to a file, `/usr/local/var/log/impose/NAME.log`,
which grows a line a file for ever. One line in `/etc/newsyslog.d/impose.conf`
is the usual answer on macOS —

```
/usr/local/var/log/impose/*.log    644  7  1000  *  GJ
```

— seven compressed generations, rotated at a megabyte. That line is from
the manual page and has not been run here: `newsyslog` will not even do a dry
run without root.

**Read the changelog first.** `impose --version` says what is installed, and
[CHANGELOG.md](CHANGELOG.md) has a section for every version after it. Before
1.0 a version may change what a folder sees — 0.2.0 refuses at `3` some files
0.1.0 imposed at `0`, and adds status `70` — so read each section between the
two, and install a tag (`git checkout v0.4.0` in the checkout) rather than
whatever `main` holds that day. The tickets come through an upgrade as they
are: a job file is read by every later version, and the README's [A stored job
keeps working](README.md#a-stored-job-keeps-working) says what that covers and
the one thing it does not.

**Upgrading impose is two things, because the watcher is a copy.**
`pip install -U` replaces the package in its environment. It does not replace
`/usr/local/libexec/impose-watch` or the unit in `/etc/systemd/system`, which
are copies somebody made and may have edited, and a fix to a watcher is not
installed until the copy is.

```bash
/opt/impose/.venv/bin/pip install -U /path/to/impose       # or however it was installed
cmp "$(impose-hotfolder --path watch-inotify.sh)" /usr/local/libexec/impose-watch
diff "$(impose-hotfolder --path 'impose-folder@.service')" /etc/systemd/system/impose-folder@.service
```

Silence from both is nothing to do. A difference is either the new version's
change or your own edit, and `diff` is how to tell which before installing
over it. Then `systemctl daemon-reload` if the unit changed, and
`systemctl restart 'impose-folder@*'`.

Restarting in the middle of a job loses nothing. Measured with a 20000-page
file part way through: the restart stopped impose, which took its half-written
press file with it; the artwork was still in `work/`; and the new watcher's
first line was `big.pdf: left over from an earlier run; imposing it now`,
followed by `done (0)`.

That is once. A file whose run was going when the watcher went down, and
whose second run went down with the restart after that, is not run a third
time: it goes to `failed/` as `book.pdf: failed (-)`, with a sentence beside
it, and the next file is imposed. The shipped unit already keeps the watcher
up when the kernel kills impose alone for memory (`failed (137)`), so what
reaches this is something that takes the whole service down with the file —
systemd-oomd, which acts on a unit's whole cgroup, or the machine itself.
Before this, such a file was run at every start, every five seconds for
good, and nothing behind it was reached. The journal says what stopped the
watcher; send the file again once that is dealt with.

**A lock clears itself when its holder is gone.** Both locks are directories
holding a `pid` file and a `started` file: when that process started, as
`ps -p <pid> -o lstart=` prints it, and on Linux the boot it started in.
`.impose-writer.lock` also holds a `folder` file naming the folder that took
it. A watcher that finds a lock clears it with a sentence when the pid is not
running (`clearing a lock left by pid 1882, which is no longer running.`),
when it is running but started at another time or in another boot — the pid
came round again, which after a reboot is likely — (`... which now belongs to
another process.`), and when it is the watcher's own pid. Otherwise the
holder is alive, whoever it runs as, and the start is refused at exit `2`:
`/srv/impose/a4-nup is already being watched by pid 1882.` for
`.watcher.lock`, or
`/srv/rip/in/a4-nup is already the outbox of /srv/impose/a4-nup (pid 1882).`
for `.impose-writer.lock`. That refusal is the lock working: two watchers, or
two folders, want one directory, and the fix is in a unit or a policy, not in
the lock. Look at who holds it:

```bash
cat /srv/impose/a4-nup/.watcher.lock/pid /srv/impose/a4-nup/.watcher.lock/started
cat /srv/rip/in/a4-nup/.impose-writer.lock/pid /srv/rip/in/a4-nup/.impose-writer.lock/folder
ps -p 1882 -o pid,user,lstart,args
systemctl status 'impose-folder@*'
```

The watcher needs `ps` for this, and refuses to start without it (it is in
procps, which a minimal container can lack). A lock written by a watcher
from 0.3.0 or earlier has no `started` file, so a running pid is taken at its
word: the refusal above, even for a pid that has come round again. That lock
is cleared by hand, in this order:

1. **Stop the folder.** Run `systemctl stop impose-folder@a4-nup`, or
   `launchctl bootout` on a Mac, so that no restart races you.
2. **Remove the writer locks next.** Do this in `OUT`, then in `PROOF` if the
   policy has one, and only where `folder` names *this* folder. A writer
   lock naming another folder belongs to that folder: check its watcher
   before you touch the lock. Command: `rm -r /srv/rip/in/a4-nup/.impose-writer.lock`.
3. **Remove the folder lock last.** Command:
   `rm -r /srv/impose/a4-nup/.watcher.lock`. While it is there, a second start
   is still refused and nothing can sweep `work/` with the cleanup half done.
   Remove nothing else: a file in `work/` is a claimed job, and the next
   start imposes it.
4. **Start the folder.** The journal should show the usual startup and none of
   the refusal above.

A writer-lock refusal leaves only that lock behind. The watcher releases
`.watcher.lock` on its way out at exit `2`, measured, so in that case step 3
has nothing to remove.

**A folder that is not a service: `--once`.** Either watcher, given
`--once` before the folder, takes what is in `in/`, waits for each PDF to
hold still for three looks a second apart (or `POLL` apart), files it, and
leaves — `0` when nothing went to `failed/`, `1` when something did, with a
line saying how many were filed. It takes the folder's lock like a service
does, so a once-through run on a folder that is already being watched is
refused at `2`; run one or the other. It needs neither inotifywait nor
fswatch. For a nightly batch, or an inbox on a share that a timer empties:

```
# crontab of the folder's user: at two in the morning, and the line in the mail
PATH=/opt/impose/.venv/bin:/usr/local/bin:/usr/bin:/bin
0 2 * * * /usr/local/libexec/impose-watch --once /srv/impose/a4-nup
```

The `PATH` line is not optional. cron gives a job `/usr/bin:/bin`, and with
only that the watcher cannot find `impose` and refuses at `2` with
`impose: command not found` — measured, running `--once` under `env -i
PATH=/usr/bin:/bin`. With impose's directory first it ran and left at `0`.
The crontab itself has not been run here; the run it makes is tested.

## Adding a folder

Seven steps. Every transcript below was measured on a real folder, bar the
`systemctl` lines in step 7 — there is no systemd on the machine this was
written on. `impose` throughout is the one on the service's `PATH`, not the one
on yours, and `impose-watch` is whichever of the two watcher scripts suits the
platform, installed under that name. One copy of the watcher serves every
folder, and installing it is a thing you do once per machine rather than once
per folder. Both scripts ship inside the package, and `impose-hotfolder`
prints where they are, so there is no checkout to find:

```bash
sudo install -m 755 "$(impose-hotfolder --path watch-inotify.sh)" \
    /usr/local/libexec/impose-watch   # Linux
sudo install -m 755 "$(impose-hotfolder --path watch-fswatch.sh)" \
    /usr/local/libexec/impose-watch   # macOS
```

`impose-hotfolder` on its own lists the four files and marks the two this
machine can use; `impose-hotfolder --install DIRECTORY` takes copies of all
four, which is what you want before changing one.

**1. Settle the grid before the folder exists.** `impose fit` answers with
what fits and what the leftovers cost:

```console
$ impose fit 90mmx55mm -n 500
90 × 55 mm on indigo-5000, imageable 310 × 450 mm
  21 up, 3 × 7 upright, form 278 × 409 mm  ->  24 sheet(s), 4 wasted   <- run this
  20 up, 5 × 4 turned, form 291 × 372 mm  ->  25 sheet(s), 0 wasted

  4 surplus piece(s) are imaged on the last sheet and discarded, which is ink spent on nothing. The sheets are already being run, so raising the order to 504 costs no more press time.
```

**2. Impose one real file by hand**, with the exact options the folder will
use, and look at the sheets. This is the only step where somebody checks the
imposition with their eyes, and it is cheaper here than after a folder has
run a week.

**3. Make the directory and start the watcher once.** It writes the policy and
stops, because the alternative is guessing, and a guess here is somebody's
work imposed to a policy nobody chose:

```console
$ mkdir /srv/impose/a6-saddle
$ impose-watch /srv/impose/a6-saddle
impose-watch: wrote /srv/impose/a6-saddle/policy.conf. Say what this folder is
for, then start it again.
```

**4. Say what the folder is for.** The commented file it just wrote lists every
key. Two forms, and both is a mistake rather than a merge:

```
SCHEMA=saddle
OPTIONS=--expect-size A6 --paper-caliper 0.1mm
PROOF=proof
```

```
JOB=a6-saddle.json
OPTIONS=--trim-from mediabox
```

Set `OUT` to the RIP's own hot folder if there is one, and nothing has to copy
anything afterwards — but **give this folder its own directory under it**,
`OUT=/srv/rip/in/a6-saddle` rather than `OUT=/srv/rip/in`. One outbox, one
folder: two folders writing one directory write one press file for every name
that arrives in both, and the second run to reach that name is refused and
its artwork filed in `failed/`. The watcher claims `OUT` and `PROOF` at startup and
refuses a directory another folder already holds, so this is a rule you find
out about at boot rather than in a month. Leave `PROOF` out and the folder
makes no proofs.

**5. Start it by hand again and read the refusal, if there is one.** Every
policy problem is caught before a file is touched, and the policy is *tried*
once against a filename that is not there — so what comes back is the sentence
impose itself would have given. Four of them, with the usage block argparse
prints ahead of the first one left out:

```console
$ impose-watch /srv/impose/a6-saddle            # OPTIONS=--expect-size A5x
impose-watch: /srv/impose/a6-saddle/policy.conf does not describe a run this
impose can make (exit 2):
impose saddle: error: argument --expect-size: Cannot read 'A5x' as a paper
size. Use a name such as A4 or SRA3, or WIDTHxHEIGHT such as 320mmx450mm.

$ impose-watch /srv/impose/a6-saddle            # SHEET=SRA3
impose-watch: /srv/impose/a6-saddle/policy.conf: SHEET is not a key of a policy.
Known: SCHEMA, JOB, OPTIONS, OUT, PROOF, LOG_FORMAT, TIMEOUT, POLL.

$ impose-watch /srv/impose/a6-saddle            # SCHEMA and JOB both
impose-watch: /srv/impose/a6-saddle/policy.conf says both SCHEMA (saddle) and
JOB (a6-saddle.json). One of them is the policy; pick which.

$ impose-watch /srv/impose/a6-saddle            # OUT=/srv/rip/in, already a4-nup's
impose-watch: /srv/rip/in is already the outbox of /srv/impose/a4-nup (pid 4131).
One outbox, one folder: two folders writing one directory
write one file for every name that arrives in both, and the
second run to reach that name is refused and filed in failed/.
Give this folder a directory of its own -- under that one, if a
RIP reads it.
```

**6. Drop a sample in `in/` and start it one more time.** The sweep runs before
the first event, so a folder can be tested without anything arriving — two
files, one good and one that is artwork for another job:

```console
$ impose-watch /srv/impose/a6-saddle
minutes.pdf: rejected (1)
novel.pdf: done (0)
```

```
a6-saddle/
├── policy.conf
├── in/
├── work/
├── out/novel.pdf
├── proof/novel.pdf
├── done/novel.pdf, novel.pdf.txt
├── rejected/minutes.pdf, minutes.pdf.txt
└── failed/
```

Read `rejected/minutes.pdf.txt`. If it says what you expect it to say about
that file, the folder is right.

**7. Install the service.** One per folder, enabled and stopped without
touching any other:

```bash
sudo install -m 644 "$(impose-hotfolder --path impose-folder@.service)" \
    /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now impose-folder@a6-saddle
systemd-analyze verify impose-folder@a6-saddle.service
journalctl -fu impose-folder@a6-saddle
```

If the folder's `OUT` or `PROOF` point outside the folder, add them to
`ReadWritePaths` in the unit first — the service runs with a read-only
filesystem apart from what it is given, so every file would fail at exit `4`
with a permission error naming the output directory, which is the one place
the fix is not.

On macOS it is one plist per folder, copied from the package with its
`Label` and its folder changed:

```bash
cp "$(impose-hotfolder --path impose-folder.plist)" \
   ~/Library/LaunchAgents/impose-folder.a6-saddle.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/impose-folder.a6-saddle.plist
launchctl bootout gui/$(id -u)/impose-folder.a6-saddle
```

launchd has no `RestartPreventExitStatus`, so a folder whose policy is wrong
restarts every `ThrottleInterval` and writes its sentence to the log each
time. Loud rather than silent, which is the best available there.

## A hardened inbox

For a folder that takes files from outside the shop: FTP, WebDAV, SFTP, or a
share a customer mounts. Do the seven steps above first, then these four.
[A folder anybody can drop into](SECURITY.md#a-folder-anybody-can-drop-into)
has the measurements behind each one.

**1. A user of its own.** The shipped unit runs every folder as `impose`, and
that user can read every other folder's inbox and policy. An exposed folder
gets its own user, plus a group for whatever does the uploading:

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin impose-a4-nup
sudo groupadd drop-a4-nup                  # then add the FTP/SFTP account to it
sudo chown -R impose-a4-nup:impose-a4-nup /srv/impose/a4-nup
sudo chown impose-a4-nup:drop-a4-nup /srv/impose/a4-nup /srv/impose/a4-nup/in
sudo chmod 0710 /srv/impose/a4-nup         # the uploader can pass through, not look
sudo chmod 2770 /srv/impose/a4-nup/in      # and write here, and nowhere else
```

The watcher claims a file by hard-linking it out of `in/`. On Linux,
`fs.protected_hardlinks` refuses that link to a user who neither owns the file
nor can read and write it. The file then stays in `in/`, and the journal
says `book.pdf: cannot be claimed, so it stays in in/` with the reason after
it. So the uploader has to create files the folder's user can read and write:
run the upload service with umask `007`, or have it upload as the folder's
user. We have not measured this on a real FTP server. Upload one file and
check that it gets imposed.

**2. Two ceilings, in a drop-in, leaving the shipped template alone:**

```ini
# /etc/systemd/system/impose-folder@a4-nup.service.d/exposed.conf
[Service]
User=impose-a4-nup
Group=impose-a4-nup
MemoryMax=2G
TasksMax=32
```

`MemoryMax` comes from the largest job the folder is meant to take. A
20000-page book peaked at 412 MB, and SECURITY.md has the table. A file over
the ceiling is killed, exits `137` and goes to `failed/` with a sentence
naming memory as the likely cause, and the watcher keeps running. `TasksMax=32` is generous: a busy folder uses five tasks, or eight with
`POLL`, and anything under about six (eight with `POLL`) stops it working. Then:

```bash
sudo systemctl daemon-reload
sudo systemctl restart impose-folder@a4-nup
systemd-analyze verify impose-folder@a4-nup.service
```

**3. A `TIMEOUT` in the policy**, in seconds, again from the largest job. A
folder works one file at a time, so a file that never finishes blocks the
folder for everyone else. systemd has no limit on that; the policy is the
only place one can go.

**4. No `--damaged recover`.** In a policy it can only appear in `OPTIONS`. On
an exposed folder, that line keeps the default, `refuse`, and there is no
exception. A cut-off upload reads short. In the measured case, a 16-page book
truncated in transit was imposed as 11 pages and logged as `done (0)`.
`recover` is for files our own prepress sends, where somebody who knows the
job checks the page count. A customer's file is never fixed by recovering it in
the folder. Ask them to send it again, or recover it by hand and check it
yourself.

The audit:

```bash
grep -l -- '--damaged[= ]*recover' /srv/impose/*/policy.conf
systemctl show -p User -p MemoryMax -p TasksMax impose-folder@a4-nup
```

The first command must not list any exposed folder. The second should print
the folder's own user and two numbers, not `impose`, `infinity` and
`infinity`. impose does not enforce any of this. The
unit and the policy are ours, and these two commands are the only check.

## Where the reasoning is

- [Running from a watched folder](README.md#running-from-a-watched-folder) —
  every refusal on this page, with what it was measured against.
- [A job the shop can store](README.md#a-job-the-shop-can-store) — every key a
  ticket may carry.
- [Exit codes](README.md#exit-codes) — the full table, and why the numbers come
  from the kind of failure and never from the message.
- [One folder, one service](README.md#one-folder-one-service) — what is in the
  unit and the plist, and the one caveat about the unit.
- [A folder anybody can drop into](SECURITY.md#a-folder-anybody-can-drop-into)
  — what a folder open to people outside the shop needs, which is more than
  this page asks for: a user per folder, a memory and a task ceiling, and a
  policy that keeps the damaged-file refusal.
