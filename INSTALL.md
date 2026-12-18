# Installing impose

impose comes in two halves, and most machines want only the first.

- **The command and the library.** `impose`, the program that turns a PDF
  into press sheets, and `import impose` for anybody calling it from Python.
  One Python package with one dependency, the same on Linux, macOS and
  Windows.
- **The watched folder.** A shell script that imposes every PDF dropped into
  a directory, plus a systemd unit or a launchd agent that keeps it running.
  These scripts ship inside the package. Setting them up is a step of its own,
  for Linux and macOS only.

Sections 1 to 3 are the command. Sections 4 to 8 are the folder. Section 9 is
for when something goes wrong.

impose is **not on PyPI**: `pip install impose-pdf` does not work. Every
install below is from the GitHub repository, either straight from a version
tag or from a checkout.

Every timing and transcript below was measured, and each says where. The
systemd steps are the exception: the machine this guide was written on has no
systemd, so those commands come from the unit file and from
[RUNNING.md](RUNNING.md) and are marked as not run here. The unit itself was
measured on systemd 255; [README.md](README.md#one-folder-one-service) has
those measurements.

**To watch it first.** Two animations walk through the Linux half of this
guide, from a bare machine to a folder running under systemd, with the share
and cron variants and the failures you might meet on the way. Neither has
sound, and each runs about four minutes:

- [Installing impose on Linux](media/installing-impose-on-linux.mp4), with
  Debian's `apt`. This is sections 1 to 3, 5, 7 and 8 of this guide, in the
  same order.
- [Installing impose on Gentoo](media/installing-impose-on-gentoo.mp4), with
  `emerge`, on a systemd profile. Gentoo's default init system is OpenRC, and
  impose ships no OpenRC script, so on OpenRC the command half applies as
  shown and a folder runs from cron with `--once`. The Gentoo commands in it
  follow Gentoo's package names and were not run on a Gentoo machine.

---

## 1. What you need

| | needed for | notes |
|---|---|---|
| Python 3.10 to 3.14 | everything | CI tests all five. 3.9 and older do not work; see [section 9](#9-when-it-goes-wrong) for how they fail. |
| `pip` and `venv` | everything | Part of Python. On Debian and Ubuntu, `venv` is a separate package: `apt install python3-venv`. |
| `git` | installing from a checkout | Also used by pip when installing straight from a tag. |
| `inotify-tools` | the Linux watcher | Not needed when the folder's policy sets `POLL`, or when it runs with `--once`. |
| `fswatch` | the macOS watcher | Same exceptions as `inotify-tools`. |
| GNU `timeout` | a folder whose policy sets `TIMEOUT` | Part of coreutils on Linux. On macOS it is `gtimeout`: `brew install coreutils`. |

Nothing else. No Ghostscript, no QPDF headers, no compiler, no fonts. pikepdf,
the one dependency, ships QPDF inside its wheel, and the slug-line font is
bundled in the package.

**On a Mac, check which Python you have first.** `/usr/bin/python3` on macOS
15.8 is 3.9.6, which is too old. Install a current Python from python.org or
Homebrew (`brew install python`) and use that one.

```bash
python3 --version        # 3.10 or newer
```

## 2. Install the command

Give impose a virtual environment of its own. A watched folder's service
points at that environment's `bin/` by path, so pick a place that will
outlive whoever installed it. The service templates assume `/opt/impose`:

```bash
sudo python3 -m venv /opt/impose/.venv
sudo /opt/impose/.venv/bin/pip install --upgrade pip
```

Then install one of two ways.

**From a version tag.** This is the way for a production machine: every
version is a git tag, `v` and the number, and a folder should run a version
somebody chose.

```bash
sudo /opt/impose/.venv/bin/pip install \
    "git+https://github.com/eduardofrank/impose-pdf.git@v0.4.0"
```

Measured into a fresh Python 3.11 virtual environment on macOS: 8.9 seconds,
and `impose --version` answered `impose 0.4.0`.

**From a checkout.** This is the way to install `main`, or to read the code
before installing it:

```bash
git clone https://github.com/eduardofrank/impose-pdf.git
cd impose-pdf
git checkout v0.4.0             # leave this out to install main
sudo /opt/impose/.venv/bin/pip install .
```

Measured into a fresh Python 3.10 virtual environment on macOS, from a clone:
6.4 seconds. This is a normal install, not an editable one, so the checkout
can be deleted afterwards. With the clone removed, `impose --version` still
answered `impose 0.4.0`.

The environment ends up with impose and pikepdf, plus `lxml`, `Pillow` and
`packaging`. Those three come with pikepdf and impose does not use them
directly.

For your own shell, put the command on your `PATH`, or link it somewhere
already on it:

```bash
sudo ln -s /opt/impose/.venv/bin/impose /usr/local/bin/impose
sudo ln -s /opt/impose/.venv/bin/impose-hotfolder /usr/local/bin/impose-hotfolder
```

A service does not use your `PATH`. Its own `PATH` is set in the unit or the
plist; see sections 5 and 6.

## 3. Check it

```console
$ impose --version
impose 0.4.0
$ impose fit 90mmx55mm -n 500
90 × 55 mm on indigo-5000, imageable 310 × 450 mm
  21 up, 3 × 7 upright, form 278 × 409 mm  ->  24 sheet(s), 4 wasted   <- run this
  20 up, 5 × 4 turned, form 291 × 372 mm  ->  25 sheet(s), 0 wasted
  ...
```

`impose fit` needs no input file, so it is a quick check that impose and
pikepdf both load. Both transcripts above are from the Python 3.10 install in
section 2. Then impose one of your own files with the options you mean to use,
and look at the sheets:

```bash
impose nup brochure.pdf -o sheets.pdf --up 2x2
```

The rest of the command line is in [README.md](README.md#command-line), and
`impose SCHEMA --help` lists the options for each schema.

### Upgrading, pinning and removing

- **Upgrade:** run the same `pip install` with the new tag. Read that
  version's section of [CHANGELOG.md](CHANGELOG.md) before moving a folder to
  it, then restart the folder's service so the watcher picks up the new
  impose.
- **Pin:** a tag is already a pin. `impose --version` tells you what a machine
  runs.
- **Remove:** `sudo /opt/impose/.venv/bin/pip uninstall impose-pdf`, or delete
  `/opt/impose`. That removes nothing outside the environment, because
  installing impose put nothing outside it. A watcher you copied to
  `/usr/local/libexec`, and the unit or plist, are yours to delete.

### For development

Working on impose itself is a different install: an editable one, with the
linters, and run from the checkout:

```bash
git clone https://github.com/eduardofrank/impose-pdf.git
cd impose-pdf
python3 -m venv .venv && ./.venv/bin/pip install -e ".[dev]"
./.venv/bin/python -m unittest discover -s tests -t .
```

[CONTRIBUTING.md](CONTRIBUTING.md) has the full gate, including `shellcheck`
and `bats`, which the shell tests need.

---

## 4. The watched folder: what gets installed where

The folder half is already on disk once the command is installed:

```console
$ impose-hotfolder
The hot-folder files are in this install, in
/opt/impose/.venv/lib/python3.10/site-packages/impose/hotfolder:

  watch-inotify.sh        the watcher, for Linux; needs inotify-tools
  watch-fswatch.sh        the watcher, for macOS; needs fswatch        <- this machine
  impose-folder@.service  a systemd unit, one instance per folder
  impose-folder.plist     a launchd agent, one copy per folder         <- this machine
```

The `<-` marks the two files this machine can use. The transcript is from the
macOS install in section 2, with the path shortened to `/opt/impose`.
`impose-hotfolder --path NAME` prints one file's path, and
`impose-hotfolder --install DIRECTORY` copies all four somewhere you can read
and change them. Nothing is put into `/etc` or `/usr/local` for you: these
files are worked examples, and you copy them into place yourself, once you
have read them.

When you are done, a folder is made of three things:

| what | where (Linux) | where (macOS) | how many |
|---|---|---|---|
| the watcher script | `/usr/local/libexec/impose-watch` | `/usr/local/libexec/impose-watch` | one per machine |
| the service | `/etc/systemd/system/impose-folder@.service` | `~/Library/LaunchAgents/impose-folder.NAME.plist` | one template on Linux, one plist per folder on macOS |
| the folder | `/srv/impose/NAME` | `/Users/Shared/impose/NAME` | one per job type |

Those paths are the ones the templates already name. Use others if you like,
but then change them in the template as well.

## 5. A watched folder on Linux (systemd)

**Not run here:** no systemd on this machine. The commands follow the unit
file and RUNNING.md.

**1. The event source, and a user for the service.**

```bash
sudo apt install inotify-tools          # dnf install inotify-tools on Fedora/RHEL
sudo useradd --system --no-create-home --shell /usr/sbin/nologin impose
```

The unit runs every folder as `impose`. A folder that takes files from
outside the shop should get a user of its own instead; see
[A hardened inbox](RUNNING.md#a-hardened-inbox).

**2. The watcher, once per machine.** Call `impose-hotfolder` by its full path
here, because `sudo` has a `PATH` of its own:

```bash
sudo install -m 755 \
    "$(/opt/impose/.venv/bin/impose-hotfolder --path watch-inotify.sh)" \
    /usr/local/libexec/impose-watch
```

**3. The folder.** Start the watcher on an empty directory. It writes a
commented `policy.conf` listing every key, then stops. It will not guess what
the folder is for:

```bash
sudo mkdir -p /srv/impose/a4-nup
sudo chown impose:impose /srv/impose/a4-nup
sudo -u impose /usr/local/libexec/impose-watch /srv/impose/a4-nup
```

Edit `/srv/impose/a4-nup/policy.conf` to say what the folder does. Either give
a schema and its options:

```
SCHEMA=nup
OPTIONS=--up 2x2 --expect-size A4
PROOF=proof
```

or point it at a stored job (`JOB=a4-nup.json`; see
[A job the shop can store](README.md#a-job-the-shop-can-store)). The keys are
`SCHEMA`, `JOB`, `OPTIONS`, `OUT`, `PROOF`, `LOG_FORMAT`, `TIMEOUT` and `POLL`.
[RUNNING.md](RUNNING.md#adding-a-folder) walks through choosing them.

**4. Try it by hand, with the service's `PATH`.** The watcher tries the policy
against impose before it touches a file, so a mistake is one sentence on the
terminal, not a folder full of failures:

```bash
sudo -u impose env PATH=/opt/impose/.venv/bin:/usr/bin:/bin \
    /usr/local/libexec/impose-watch /srv/impose/a4-nup
```

Drop a real PDF into `/srv/impose/a4-nup/in/` and look for `done (0)`, the
press file in `out/` and the source in `done/`. `rejected (1)` means the file
is not what the policy expects, and the sentence beside it in `rejected/` says
how. Measured with the policy above and A6 pages: `Page 1 is 105 × 148 mm from
its TrimBox, and this run expects 210 × 297 mm.` Stop the watcher with Ctrl-C:
it leaves with `130` and releases the folder's lock on the way out, so the
service can take the folder next.

**5. The service.** The unit is a template: the instance name is the folder's
name.

```bash
sudo install -m 644 \
    "$(/opt/impose/.venv/bin/impose-hotfolder --path impose-folder@.service)" \
    /etc/systemd/system/
```

Open `/etc/systemd/system/impose-folder@.service` and check the three lines
that are yours to set:

| line | default | change it when |
|---|---|---|
| `ExecStart=` | `/usr/local/libexec/impose-watch /srv/impose/%i` | the watcher or the folders live somewhere else |
| `Environment=PATH=` | `/opt/impose/.venv/bin:/usr/local/bin:/usr/bin:/bin` | impose is installed somewhere else |
| `ReadWritePaths=` | `/srv/impose/%i` | the folders live elsewhere, or the policy's `OUT` or `PROOF` point outside the folder: add those directories here too, or every file fails at `4` |

If you move the folders, also change `RequiresMountsFor=` to match.

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now impose-folder@a4-nup
systemd-analyze verify impose-folder@a4-nup.service
journalctl -fu impose-folder@a4-nup
```

`systemd-analyze verify` should print nothing about the unit. The journal
shows one line per file: `book.pdf: done (0)`.

**6. Each further folder** is step 3, then:

```bash
sudo systemctl enable --now impose-folder@a6-saddle
```

The watcher and the unit are already there.

**If a folder works by hand but not as a service**, look first at the
`MemoryDenyWriteExecute` and `SystemCallFilter` lines in the unit. They were
measured on one machine, Ubuntu 24.04 on aarch64, and the unit says to comment
them out first if your system disagrees. A file that fails with
`Operation not permitted`, or a core dump in the journal, is the sign.

## 6. A watched folder on macOS (launchd)

The agent below was loaded and run on this machine against a test folder.
Measured: it picked up the plist's `PATH`, swept the inbox, filed the file and
logged `done (0)`.

**1. The event source.**

```bash
brew install fswatch
brew install coreutils                  # only if a policy will set TIMEOUT
```

**2. The watcher, once per machine.**

```bash
sudo mkdir -p /usr/local/libexec
sudo install -m 755 \
    "$(/opt/impose/.venv/bin/impose-hotfolder --path watch-fswatch.sh)" \
    /usr/local/libexec/impose-watch
```

**3. The folder,** the same way as on Linux: start the watcher once to write
the policy, edit it, then start it again by hand and drop a test file in.

```bash
mkdir -p /Users/Shared/impose/a4-nup
/usr/local/libexec/impose-watch /Users/Shared/impose/a4-nup     # writes policy.conf
# edit policy.conf, then:
PATH=/opt/impose/.venv/bin:/usr/bin:/bin \
    /usr/local/libexec/impose-watch /Users/Shared/impose/a4-nup  # Ctrl-C to stop
```

Keep the folder out of Desktop, Documents and Downloads. Those need Full Disk
Access before FSEvents will report anything in them, and the watcher is then
never told a file arrived.

**4. The agent, one plist per folder.** Name the file after its label:

```bash
cp "$(/opt/impose/.venv/bin/impose-hotfolder --path impose-folder.plist)" \
   ~/Library/LaunchAgents/impose-folder.a4-nup.plist
sudo mkdir -p /usr/local/var/log/impose
sudo chown "$(id -un)" /usr/local/var/log/impose
```

In the copy, change:

- `Label`: `impose-folder.a4-nup`, matching the file name;
- the second `ProgramArguments` string, which is the folder;
- `PATH` under `EnvironmentVariables`, if impose is not in
  `/opt/impose/.venv/bin`;
- `StandardOutPath` and `StandardErrorPath`, which are the folder's log.

launchd will not create the log directory, which is why the commands above
make it first. Then:

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/impose-folder.a4-nup.plist
launchctl print gui/$(id -u)/impose-folder.a4-nup
tail -f /usr/local/var/log/impose/a4-nup.log
```

To stop it: `launchctl bootout gui/$(id -u)/impose-folder.a4-nup`.

An agent runs only while that user is logged in. For a Mac that runs folders
unattended, make it a LaunchDaemon in `/Library/LaunchDaemons` with a
`UserName` of its own. The plist's opening comment says what changes.

launchd cannot be told "do not restart on exit 2" the way systemd can. So a
folder whose policy is wrong restarts every 30 seconds and writes its refusal
to the log each time. If the log repeats one sentence, that sentence is the
fix.

## 7. An inbox on a network share

inotify does not see a file that another machine writes into an NFS or SMB
share, and FSEvents cannot be relied on to see one either. A folder whose `in/`
is on such a share needs one more line in its `policy.conf`:

```
POLL=2
```

The watcher then lists `in/` every two seconds instead of waiting to be told.
It takes a PDF once its size and modification time have not changed on three
looks running, so with `POLL=2` a file waits at least six seconds after its
last write. A folder with `POLL` set needs neither `inotify-tools` nor `fswatch`.
[README.md](README.md#running-from-a-watched-folder) has the details.

On Linux, make sure the share is mounted before the service starts. The unit's
`RequiresMountsFor=` waits for the mount that holds the folder, provided the
mount is in `/etc/fstab` or is a systemd mount unit.

## 8. A folder run by a timer, not a service

`--once` before the folder takes whatever is in `in/`, waits for each PDF to
stop changing, files it, and exits. The exit status is `0` when nothing went
to `failed/` and `1` when something did. It takes the folder's lock, so it is
refused at `2` while a service is watching the same folder. Run one or the
other.

```
# crontab -e, as the folder's user
PATH=/opt/impose/.venv/bin:/usr/local/bin:/usr/bin:/bin
0 2 * * * /usr/local/libexec/impose-watch --once /srv/impose/a4-nup
```

Keep the `PATH` line. cron gives a job `/usr/bin:/bin`, and with only that
the watcher cannot find impose. Measured under `env -i PATH=/usr/bin:/bin`:
refused at `2`, `impose: command not found`. With impose's directory added,
the same run exited `0` and said
`nothing is left in .../in to take, so this run is over: 0 filed.` The
crontab itself has not been run here.

## 9. When it goes wrong

| what you see | what it means | what to do |
|---|---|---|
| `No matching distribution found for pikepdf>=10` | The Python is older than 3.10. Measured with macOS's own Python 3.9.6. | Install Python 3.10 or newer and make the environment with it. |
| an error installing `setuptools>=77`, before impose is even built | The Python is far too old. Measured with 3.7. | The same. |
| `pip install impose-pdf` finds nothing | impose is not on PyPI. | Install from the tag, as in [section 2](#2-install-the-command). |
| `impose: command not found` in your shell | The environment's `bin/` is not on your `PATH`. | Use the full path, or the symlinks in section 2. |
| a folder works by hand, but as a service it refuses at startup, or files everything at exit `127` | The service's `PATH` does not include impose. | Fix `Environment=PATH=` in the unit, or `PATH` in the plist. |
| `there is no inotifywait on the PATH` / `no fswatch on the PATH`, exit `2` | The event source is missing. | Install it, or set `POLL` if the inbox is on a share. |
| `sets TIMEOUT, and there is no GNU timeout on the PATH` | `TIMEOUT` needs GNU `timeout`. | Linux: coreutils. macOS: `brew install coreutils`. |
| `wrote .../policy.conf. Say what this folder is for` | The folder had no policy, so the watcher wrote one. | Edit it, then start again. |
| `... is already being watched by pid N` | Another watcher, or a `--once` run, holds the folder. | Stop that one. [RUNNING.md](RUNNING.md) has what to do with a lock whose holder is gone. |
| every file goes to `failed/` at `4` with a permission error, as a service only | `OUT` or `PROOF` is outside the folder and not in `ReadWritePaths`. | Add the directory to `ReadWritePaths` in the unit. |
| files sit in `in/` and nothing happens | On a share: the event never arrives. On macOS: the folder is under Desktop, Documents or Downloads. | `POLL` in the policy, or move the folder. |
| `Operation not permitted`, or a core dump, as a service only | The unit's system-call lines disagree with your system. | Comment out `MemoryDenyWriteExecute` and the `SystemCallFilter` lines, then report it. |

What each exit status means for a file is in
[RUNNING.md](RUNNING.md#what-the-exit-codes-mean-in-practice).

## Windows

The command and the library should install on Windows the same way as in
section 2: impose is pure Python, and pikepdf publishes Windows wheels.
**This has not been tried, and CI does not run on Windows.** There is no
watcher for Windows: both scripts are POSIX shell. A Windows machine can
run `impose` by hand or from its own scheduler, or read a share that a Linux
or macOS folder writes into.

## Where to go next

- [README.md](README.md): what impose does, every schema and option, and
  why each watcher refusal is a refusal.
- [RUNNING.md](RUNNING.md): the day-to-day procedure for folders — the morning
  check, emptying the buckets, being notified of failures, and locking down a
  folder that takes files from outside.
- [SECURITY.md](SECURITY.md): what a folder exposed to strangers needs, with
  the measurements behind it.
- [CHANGELOG.md](CHANGELOG.md): what changed between two versions.
