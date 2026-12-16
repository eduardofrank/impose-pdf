#!/bin/bash
# Copyright (c) 2026 Eduardo Frank. MIT licensed; see LICENSE.
#
# bash, not sh: reading fswatch's null-separated output needs `read -d`, and
# a filename is the one thing a hot folder cannot promise is well behaved.
#
# Impose every PDF dropped into a folder, on macOS, with fswatch.
#
#     impose-watch ~/impose/a4-nup
#
# The companion to watch-inotify.sh, which carries the commentary on the
# folder layout, the lock, the claim and the invocation. This one differs in
# exactly one place, and it is the important one: fswatch has no close event.
#
#     brew install fswatch
#
# -- unless the policy says POLL, which on a Mac only spaces out the look
# through the inbox this script takes every second anyway, and takes away
# the fswatch it no longer needs: FSEvents is not to be relied on for what
# another machine writes to a share, and the look is.
#
# What the folder is for is written in the folder, in `policy.conf`, and not
# in this script; the first start of a folder writes a commented one and
# stops. See watch-inotify.sh.
#
# It ships inside the package, which `impose-hotfolder` is the way into, and
# is a worked example to adapt rather than a supported product. Put it under
# launchd -- `impose-folder.plist`, beside it, is an agent for one folder.
#
# Exit 2 is this script refusing to start, and nothing else is: the folder is
# not set up, and starting it again changes nothing until that is fixed. Exit
# 1 is the event source ending under a folder that was running. It never
# leaves with 0, which launchd is told means there is nothing to restart --
# except with `--once`, which takes what is in in/ and leaves, 0 when
# nothing went to failed/ and 1 when something did: see watch-inotify.sh.

set -eu

once=
if [ "${1:-}" = --once ]; then
    once=yes
    shift
fi

# Asked rather than left to `${1:?}`, whose status is the shell's and is 1
# under bash: see watch-inotify.sh.
if [ -z "${1:-}" ]; then
    printf 'usage: %s [--once] FOLDER\n' "$0" >&2
    exit 2
fi
root=$1
in="$root/in"
work="$root/work"

# Five directories, each of them one question answered: see watch-inotify.sh.
# Where the press file goes is the policy's to say, so it is made further
# down.
if ! trouble=$(mkdir -p "$in" "$work" "$root/done" "$root/rejected" \
    "$root/failed" 2>&1); then
    printf '%s: cannot lay out %s:\n%s\n' "$0" "$root" "$trouble" >&2
    exit 2
fi

policy="$root/policy.conf"

# A folder with no policy has not been set up yet, so write the form and
# stop rather than guess: see watch-inotify.sh, which carries the commentary
# on the policy, the keys and the check at the end of this block.
if [ ! -f "$policy" ]; then
    cat >"$policy" <<'FORM'
# What this folder is for. One folder, one schema, one policy.
#
# Lines are KEY=value. The watcher reads them itself rather than sourcing
# this file, so there is no quoting and no substitution: a value is the rest
# of its line as it stands, and a line starting with # is a comment.
#
# Say either SCHEMA, with the options that go with it, or JOB, naming a job
# file beside this one -- a job file can carry a press, gutters and marks,
# which is more than fits on a line. Both is a mistake rather than a merge.

# SCHEMA=nup
# OPTIONS=--up 2x2 --expect-size A4

# JOB=a4-nup.json
# OPTIONS=--trim-from mediabox

# OPTIONS reaches impose as it stands, split on whitespace, so an option
# whose value has a space in it needs a job file instead. --trim-from,
# --damaged and --overwrite are the three options a job file may not carry:
# they belong here, where somebody chose them for this folder.

# Where the press files go. Default out, beside this file; an absolute path
# for a RIP's own hot folder somewhere else. Anywhere but inside in/.
# OUT=/srv/rip/in

# Where the proofs go, if this folder makes them. Empty means it does not.
# Keep them out of OUT: a RIP watching that folder would print them.
# PROOF=proof

# How this folder says what it did, one line per file either way. The
# default, text, is `book.pdf: done (0)`, written for whoever is reading the
# log. json is one object per file -- when it ran, which folder, which file,
# which bucket, impose's exit status, how long impose took, and what it said
# -- for when something other than a person is reading. The watcher's own
# sentences become objects too, with no bucket.
# LOG_FORMAT=json

# How long one file may take, in whole seconds, before its run is stopped and
# the file goes to failed/ at status 124 -- 137 if it would not stop and was
# killed -- with a sentence saying so. Unset is no limit. Pick it from the
# largest job this folder is meant to take, not from a typical one: 20000
# pages is a few seconds. Needs GNU timeout, which is coreutils.
# TIMEOUT=600

# Look through in/ every so many whole seconds rather than be told. For an
# inbox on an NFS or SMB share: a machine is told only of what it writes
# there itself, so a file another machine uploads is never announced, and
# waits for the next restart. A PDF is taken once its size and time have not changed on
# three looks running. Unset is to be told, which is immediate.
# POLL=2
FORM
    printf '%s: wrote %s. Say what this folder is for, then start it again.\n' \
        "$0" "$policy" >&2
    exit 2
fi

# A policy anybody can rewrite is a command anybody can choose. The inbox is
# the only part of a hot folder that wants to be open to all comers.
if [ -n "$(find "$policy" -perm -0002 2>/dev/null)" ]; then
    printf '%s: %s is writable by anybody, and it is the command this folder\n' \
        "$0" "$policy" >&2
    printf 'runs on everything it is sent. Only in/ should be that open.\n' >&2
    exit 2
fi

SCHEMA=
JOB=
OPTIONS=
OUT=
PROOF=
LOG_FORMAT=
TIMEOUT=
POLL=
cr=$(printf '\r')
while IFS= read -r line || [ -n "$line" ]; do
    # A share edited from Windows leaves carriage returns behind.
    line=${line%"$cr"}
    case "$line" in
    '' | '#'*) continue ;;
    *=*) ;;
    *)
        printf '%s: %s: this is not KEY=value: %s\n' "$0" "$policy" "$line" >&2
        exit 2
        ;;
    esac
    value=${line#*=}
    case "${line%%=*}" in
    SCHEMA) SCHEMA=$value ;;
    JOB) JOB=$value ;;
    OPTIONS) OPTIONS=$value ;;
    OUT) OUT=$value ;;
    PROOF) PROOF=$value ;;
    LOG_FORMAT) LOG_FORMAT=$value ;;
    TIMEOUT) TIMEOUT=$value ;;
    POLL) POLL=$value ;;
    *)
        printf '%s: %s: %s is not a key of a policy.\n' \
            "$0" "$policy" "${line%%=*}" >&2
        printf 'Known: SCHEMA, JOB, OPTIONS, OUT, PROOF, LOG_FORMAT, TIMEOUT, POLL.\n' >&2
        exit 2
        ;;
    esac
done <"$policy"

if [ -n "$SCHEMA" ] && [ -n "$JOB" ]; then
    printf '%s: %s says both SCHEMA (%s) and JOB (%s). One of them is the\n' \
        "$0" "$policy" "$SCHEMA" "$JOB" >&2
    printf 'policy; pick which.\n' >&2
    exit 2
fi
if [ -z "$SCHEMA" ] && [ -z "$JOB" ]; then
    printf '%s: %s says neither SCHEMA nor JOB, so nobody has said what this\n' \
        "$0" "$policy" >&2
    printf 'folder is for yet.\n' >&2
    exit 2
fi

# A format nobody implements is named rather than ignored, and the clock is
# settled once rather than per file: see watch-inotify.sh for both.
case $LOG_FORMAT in
'' | text) log_json= ;;
json) log_json=yes ;;
*)
    printf '%s: %s: LOG_FORMAT=%s is not a format this writes.\n' \
        "$0" "$policy" "$LOG_FORMAT" >&2
    printf 'Say text, the default, which is one line a file for a person; or\n' >&2
    printf 'json, which is one object a file for whatever reads the log.\n' >&2
    exit 2
    ;;
esac

# One string as a JSON string, quotes and all, and what the watcher says on its
# own account, in the format the policy asked for: see watch-inotify.sh, which
# carries the commentary on escaping, on why the value reaches awk through the
# environment, and on what a json line from `say` holds.
json_string() {
    IMPOSE_JSON_RAW=$1 awk '
    BEGIN {
        for (i = 1; i < 32; i++) {
            escaped[sprintf("%c", i)] = sprintf("\\u%04x", i)
        }
        escaped["\b"] = "\\b"
        escaped["\t"] = "\\t"
        escaped["\n"] = "\\n"
        escaped["\f"] = "\\f"
        escaped["\r"] = "\\r"
        escaped["\""] = "\\\""
        escaped["\\"] = "\\\\"
        raw = ENVIRON["IMPOSE_JSON_RAW"]
        out = ""
        for (i = 1; i <= length(raw); i++) {
            c = substr(raw, i, 1)
            out = out ((c in escaped) ? escaped[c] : c)
        }
        printf "\"%s\"", out
    }'
}

say() {
    local file=$1 format=$2 text
    shift 2
    if [ -n "$log_json" ]; then
        format=$(printf '%s' "$format" | sed 's/\\n/ /g')
    fi
    # The format is this script's own, never a filename or anything sent.
    # shellcheck disable=SC2059
    text=$(printf "$format" "$@")
    if [ -z "$log_json" ]; then
        printf '%s: %s\n' "${file:-$0}" "$text" >&2
        return 0
    fi
    if [ -n "$file" ]; then
        file=$(json_string "$file")
    else
        file=null
    fi
    printf '{"timestamp":"%s","folder":%s,"file":%s,"message":%s}\n' \
        "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(json_string "$root")" \
        "$file" "$(json_string "$text")" >&2
}

# A limit on one run, enforced by GNU timeout: see watch-inotify.sh for why
# that and not a watchdog written here. On macOS it is `gtimeout`, from
# Homebrew's coreutils.
limiter=
case $TIMEOUT in
'') ;;
*[!0-9]* | 0*)
    say "" '%s: TIMEOUT=%s is not a whole number of seconds.' \
        "$policy" "$TIMEOUT"
    exit 2
    ;;
*)
    for candidate in timeout gtimeout; do
        if "$candidate" --foreground 5 true 2>/dev/null; then
            limiter=$candidate
            break
        fi
    done
    if [ -z "$limiter" ]; then
        say "" '%s sets TIMEOUT, and there is no GNU timeout on the PATH this\nruns with to enforce it. Install coreutils -- gtimeout, from Homebrew,\nis the same thing -- or take the line out.' \
            "$policy"
        exit 2
    fi
    ;;
esac

case $(date +%N 2>/dev/null) in
*[0-9]*)
    clock='%s.%N'
    places=3
    ;;
*)
    clock='%s'
    places=0
    ;;
esac

# A job file is named beside the policy that names it, so a folder moves in
# one piece. An absolute path is taken as given, here and for the two
# directories below.
case $JOB in
'' | /*) job=$JOB ;;
*) job=$root/$JOB ;;
esac
case ${OUT:=out} in
/*) out=$OUT ;;
*) out=$root/$OUT ;;
esac
case $PROOF in
'' | /*) proofs=$PROOF ;;
*) proofs=$root/$PROOF ;;
esac

# Neither of them inside the inbox, or the folder would fire on its own
# output: a press file written into `in/` matches *.pdf, gets claimed, and is
# imposed again as though it were artwork.
for written in "$out" "$proofs"; do
    case ${written:-/dev/null} in
    "$in" | "$in"/*)
        say "" '%s writes to %s, which is the inbox or inside it. The\nfolder would impose its own press files as artwork.' \
            "$policy" "$written"
        exit 2
        ;;
    esac
done

# And not the same directory as each other: the proof and the press file take
# the arriving file's name, so one directory for both is one name for both.
if [ -n "$proofs" ] && [ "$proofs" = "$out" ]; then
    say "" '%s writes the proofs and the press files both to %s, where\nthey would be one name. A proof wants a directory of its own --\nand out of the way of whatever is watching for press files.' \
        "$policy" "$out"
    exit 2
fi

# Made, not assumed: a proof directory exists only for a folder that asked
# for proofs, and a press file is not written into a directory nobody made.
if ! trouble=$(mkdir -p "$out" ${proofs:+"$proofs"} 2>&1); then
    say "" 'cannot make somewhere to write in %s:\n%s' "$root" "$trouble"
    exit 2
fi


# The run, under the limit if the policy set one. 124 is timeout's own status
# for a run it stopped; `-k` is for one that ignored being asked, killed
# `grace` seconds later, and that is 137.
grace=10
limited() {
    if [ -n "$limiter" ]; then
        "$limiter" --foreground -k "$grace" "$TIMEOUT" "$@"
    else
        "$@"
    fi
}

# The sentence for a run that a signal ended, ahead of whatever impose said.
# A run stopped by the limit used to reach failed/ with nothing beside it when
# impose did not answer SIGTERM: measured, a run that ignored it was killed
# at the grace, `failed (137)`, and no .txt, because a killed process says
# nothing. 124 with a limit set is always the limit. 137 is the limit when the
# run lasted at least TIMEOUT; before that, the kill came from outside it, and
# the likely one is memory.
explain() {
    local explain_status=$1 explain_duration=$2 explain_said=$3 explained=
    case $explain_status in
    124)
        [ -n "$limiter" ] &&
            explained="This run took longer than this folder's TIMEOUT=$TIMEOUT allows, in seconds, and was stopped."
        ;;
    137)
        if [ -n "$limiter" ] && awk -v took="$explain_duration" -v limit="$TIMEOUT" \
            'BEGIN { exit !(took + 0 >= limit + 0) }'; then
            explained="This run took longer than this folder's TIMEOUT=$TIMEOUT allows, in seconds. It did not stop when asked, so it was killed $grace seconds later."
        else
            explained="impose was killed (SIGKILL) by something outside it. The likely cause is memory -- the service's MemoryMax, or the kernel's out-of-memory killer -- and the journal will say which. Send the file again once that is dealt with."
        fi
        ;;
    esac
    case $explain_status:$explained in
    124:?* | 137:This*)
        explained="$explained Either the limit is too small for this job -- a 20000-page book is a few seconds -- or this is a file impose does not finish, which is worth sending to whoever maintains it. Raise TIMEOUT and move the file back to in/, or don't."
        ;;
    esac
    if [ -z "$explained" ]; then
        printf '%s' "$explain_said"
    elif [ -z "$explain_said" ]; then
        printf '%s' "$explained"
    else
        printf '%s\n%s' "$explained" "$explain_said"
    fi
}

# The invocation, assembled from the policy. OPTIONS is split on whitespace
# by `set --`, which inside a function sets that function's own positional
# parameters, with globbing off across the split.
impose_it() {
    local claimed=$1 press_file=$2 proof_file=$3
    set -f
    # The splitting is the point of this line, and `set -f` is what makes it
    # safe, so the quotes shellcheck asks for here would break it.
    # shellcheck disable=SC2086
    set -- $OPTIONS
    set +f
    if [ -n "$proof_file" ]; then
        set -- "$@" --proof "$proof_file"
    fi
    if [ -n "$job" ]; then
        limited impose run "$job" "$claimed" -o "$press_file" "$@"
    else
        limited impose "$SCHEMA" "$claimed" -o "$press_file" "$@"
    fi
}

# Try the policy before trusting it to everything this folder is ever sent:
# a source that is not there is exit 3, so anything else is the options, the
# job file, or impose not being on this service's PATH. One sentence now
# rather than a `failed/` bucket with a copy of every file in it. launchd in
# particular hands a job a PATH of its own, which is how a watcher that works
# in a terminal files everything into failed/ as a service.
status=0
trouble=$(impose_it "$root/.impose-policy-check.pdf" /dev/null "" 2>&1) || status=$?
if [ "$status" != 3 ]; then
    say "" '%s does not describe a run this impose can make (exit %s):\n%s' \
        "$policy" "$status" "$trouble"
    exit 2
fi

# How often to look through in/: a whole number of seconds, like TIMEOUT.
# The look is what `tick` does, once a second when nothing is said; a folder
# that polls has no fswatch, and looks every POLL seconds.
case $POLL in
'') interval= ;;
*[!0-9]* | 0*)
    say "" '%s: POLL=%s is not a whole number of seconds.' "$policy" "$POLL"
    exit 2
    ;;
*) interval=$POLL ;;
esac

# The event source, looked for before anything is claimed: see
# watch-inotify.sh. Without it the pipeline at the bottom sweeps once and
# stops, and the folder is never watched.
if [ -z "$interval" ] && [ -z "$once" ] && ! command -v fswatch >/dev/null 2>&1; then
    say "" 'there is no fswatch on the PATH this runs with, and it is\nwhat says a file has arrived. brew install fswatch -- or, for an inbox\non a network share, which FSEvents cannot hear, set POLL in the policy.'
    exit 2
fi

# Who a process is, and whether a lock's holder is still the process that
# took it: see watch-inotify.sh, where the measurement is. `ps` rather than
# `kill -0`, which reads another user's live process as dead.
identity() {
    local started boot
    started=$(LC_ALL=C ps -p "$1" -o lstart= 2>/dev/null) || return 1
    started=$(printf '%s' "$started" | awk '{ $1 = $1; print }')
    [ -n "$started" ] || return 1
    boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null || true)
    printf '%s\n%s\n' "$started" "$boot"
}

# Sets `held` and, when the holder is gone, `gone`: globals, for the caller's
# sentence.
alive() {
    local now
    held=$(cat "$1/pid" 2>/dev/null || true)
    case $held in
    '' | *[!0-9]*)
        gone="which is no longer running"
        return 1
        ;;
    esac
    if [ "$held" = "$$" ]; then
        gone="which is this watcher's own pid now, so it is from before a restart"
        return 1
    fi
    if ! now=$(identity "$held"); then
        gone="which is no longer running"
        return 1
    fi
    if [ -f "$1/started" ] && [ "$(cat "$1/started" 2>/dev/null || true)" != "$now" ]; then
        gone="which now belongs to another process"
        return 1
    fi
    return 0
}

if ! identity "$$" >/dev/null; then
    say "" 'cannot read this watcher'"'"'s own start time with ps -p %s -o lstart=.\nThe folder lock is checked with it, so find out why ps fails on the\nPATH this runs with.' "$$"
    exit 2
fi

# One watcher per folder: see watch-inotify.sh. The sweep below treats `work/`
# as the debris of a run that died, which is only true for as long as nothing
# else is working this folder.
lock="$root/.watcher.lock"
if ! mkdir "$lock" 2>/dev/null; then
    if alive "$lock"; then
        say "" '%s is already being watched by pid %s.' "$root" "$held"
        exit 2
    fi
    say "" 'clearing a lock left by pid %s, %s.' "${held:-unknown}" "$gone"
    rm -f "$lock/started"
fi
printf '%s\n' "$$" >"$lock/pid"
identity "$$" >"$lock/started"

# Cleanup on EXIT, and each signal's only job is to leave. A trap does not run
# while the shell waits on the pipeline at the bottom, so what stops this is a
# signal to the process group -- `launchctl bootout`, or Ctrl-C. The one that
# used to cover all four here deleted the lock during startup and carried on
# watching without it. See watch-inotify.sh.
# The two claims below are released the same way, and are empty until taken,
# so a signal during startup cannot remove a directory this run does not hold.
out_claim=
proof_claim=
trap 'rm -rf "$lock" ${out_claim:+"$out_claim"} ${proof_claim:+"$proof_claim"}' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

# Whether this run still holds the folder: see watch-inotify.sh. The loop
# below is a pipeline child and survives a SIGKILL of this script, after which
# the lock names a dead pid and the next watcher clears it; this is how the
# orphan finds out, instead of working a folder somebody else now holds.
owned() {
    [ "$(cat "$lock/pid" 2>/dev/null || true)" = "$$" ]
}

# One outbox, one folder. The lock above settles two watchers on one folder;
# this settles two folders on one outbox -- `OUT=/srv/rip/in` in two policies
# is one directory, and a filename arriving in both is one press file there.
# impose refuses that with exit 4, sequentially or concurrently, so every
# shared name is a file in failed/; claiming the outbox finds that out at
# startup instead, one artwork at a time being no way to. `mkdir` rather than `flock` around the
# impose call, which there is no `flock(1)` for on macOS anyway. See
# watch-inotify.sh for the whole of the reasoning. PROOF is claimed too: a
# proof takes the arriving name as well.
claim_written() {
    local directory=$1 role=$2 claim held holder trouble
    claim="$directory/.impose-writer.lock"
    if ! trouble=$(mkdir "$claim" 2>&1); then
        # A name already taken is another folder; anything else -- a read-only
        # mount, a directory somebody chmodded -- wants its errno instead.
        if [ ! -d "$claim" ]; then
            say "" 'cannot claim %s as this folder'"'"'s %s:\n%s' \
                "$directory" "$role" "$trouble"
            exit 2
        fi
        held=$(cat "$claim/pid" 2>/dev/null || true)
        holder=$(cat "$claim/folder" 2>/dev/null || true)
        if alive "$claim"; then
            say "" '%s is already the %s of %s (pid %s).\nOne %s, one folder: two folders writing one directory\nwrite one file for every name that arrives in both, and the\nsecond run to reach that name is refused and filed in failed/.\nGive this folder a directory of its own -- under that one, if a\nRIP reads it.' \
                "$directory" "$role" "${holder:-another folder}" "$held" "$role"
            exit 2
        fi
        say "" 'clearing a claim on %s left by pid %s, %s.' \
            "$directory" "${held:-unknown}" "$gone"
        rm -f "$claim/started"
    fi
    printf '%s\n' "$$" >"$claim/pid"
    printf '%s\n' "$root" >"$claim/folder"
    identity "$$" >"$claim/started"
}

claim_written "$out" outbox
out_claim="$out/.impose-writer.lock"
if [ -n "$proofs" ]; then
    claim_written "$proofs" "proof directory"
    proof_claim="$proofs/.impose-writer.lock"
fi

# The claim below is a hard link, so `in/` and `work/` have to support one.
# Most volumes do; some SMB mounts and exFAT do not, and there the claim would
# fail on every file and this script would skip the lot without saying why.
# Find out now instead, in one sentence, while somebody is still watching the
# terminal.
probe="$in/.impose-link-probe.$$"
: >"$probe"
if trouble=$(ln "$probe" "$work/.impose-link-probe.$$" 2>&1); then
    rm -f "$probe" "$work/.impose-link-probe.$$"
else
    rm -f "$probe"
    # Say what actually went wrong before explaining what it was for. The
    # likely causes are a filesystem with no hard links and a work/ somebody
    # cannot write to, and they want different fixes.
    say "" 'cannot claim a file in %s:\n%s\nA file is claimed by hard-linking its name from in/ into work/,\nso linking has to work. Some SMB mounts and exFAT cannot link at\nall. Put the folder on a filesystem that can, or replace the\nclaim with your own.' \
        "$root" "$trouble"
    exit 2
fi

# FSEvents reports that something changed, never that a writer finished, so
# there is no equivalent of inotify's close_write and this has to guess. Wait
# for the size to stop moving: four samples a second apart, the last three
# the same.
#
# It is a heuristic and it can be fooled -- a slow share that stalls for three
# seconds mid-copy looks exactly like a finished file. That is why it is not
# the only defence. `impose` refuses a file whose cross-reference table had to
# be reconstructed, which is what a half-copied PDF always needs, so a file
# this loop hands over too early is turned away rather than imposed short.
#
# The waiting is done for every file at once, by the loop at the bottom, and
# not by one file at a time. It used to be a `settled` that slept inside the
# event loop until its one file held still, so a large upload over a slow
# link held up every file behind it for as long as it took to arrive.
# Measured with a ten-second upload and a whole file dropped one second in:
# the whole file was done at 19 seconds, four after the upload; now it is
# done at 5, and the upload at 13 as before. Each name
# waiting is a row in three arrays -- name, last size, samples it has held
# for -- and `tick` samples them all once a second. Imposing is still one
# file at a time; what no longer queues is the waiting.
waiting_count=0
waiting_names=()
waiting_sizes=()
waiting_held=()

# The folders in the inbox already named, between slashes, which no name can
# hold: `/job1/job2/`. A folder is named once while it stays, and again if it
# goes and comes back. They are found by listing, in `tick`, rather than by
# their event: what FSEvents says about a folder made inside the inbox and
# filled at once is not what a stub says, and the live suite on a macOS
# runner never saw the line the stub's `Created,IsDir` produced. A listing
# a second later cannot miss one.
folders=/

# Name a folder in the inbox if it has not been named since it arrived.
folder_noticed() {
    case $folders in
    */"$1"/*) ;;
    *)
        folders=$folders$1/
        folder_sent "$1"
        ;;
    esac
}

# Take a name into the wait, once. Nothing is claimed yet: it is still the
# client's file until it has held still.
wait_for() {
    local i
    for ((i = 0; i < waiting_count; i++)); do
        [ "${waiting_names[$i]}" != "$1" ] || return 0
    done
    waiting_names[waiting_count]=$1
    waiting_sizes[waiting_count]=""
    waiting_held[waiting_count]=0
    waiting_count=$((waiting_count + 1))
}

# One sample of everything waiting, and every name that has held still for
# three handed over, in the order they arrived. A name gone from the inbox,
# or no longer an ordinary file, drops out of the wait without a word: it
# was renamed by its client, or is what `handle` would refuse anyway.
#
# Each tick also looks through the inbox for PDFs nothing announced, unless
# told `waiting-only`. That is cheap -- one directory listing a second -- and
# it means an event that never arrived, or one lost in the read that wakes
# this loop up (see below), costs a second and not a restart.
tick() {
    local path name size held i kept=0 ready_count=0 present=/ named
    local -a names sizes helds ready
    if [ "${1:-}" != waiting-only ]; then
        named=$folders
        for path in "$in"/*; do
            name=${path##*/}
            if [ -d "$path" ] && [ ! -L "$path" ]; then
                present=$present$name/
                case $named in
                */"$name"/*) ;;
                *) folder_sent "$name" ;;
                esac
                continue
            fi
            case $name in
            .*) ;;
            *.[Pp][Dd][Ff]) ! ordinary "$path" || wait_for "$name" ;;
            esac
        done
        folders=$present
    fi
    for ((i = 0; i < waiting_count; i++)); do
        name=${waiting_names[$i]}
        ordinary "$in/$name" || continue
        size=$(stat -f %z "$in/$name" 2>/dev/null) || continue
        held=0
        if [ "$size" = "${waiting_sizes[$i]}" ]; then
            held=$((waiting_held[i] + 1))
        fi
        if [ "$held" -ge 3 ]; then
            ready[ready_count]=$name
            ready_count=$((ready_count + 1))
            continue
        fi
        names[kept]=$name
        sizes[kept]=$size
        helds[kept]=$held
        kept=$((kept + 1))
    done
    waiting_count=$kept
    waiting_names=()
    waiting_sizes=()
    waiting_held=()
    for ((i = 0; i < kept; i++)); do
        waiting_names[i]=${names[$i]}
        waiting_sizes[i]=${sizes[$i]}
        waiting_held[i]=${helds[$i]}
    done
    for ((i = 0; i < ready_count; i++)); do
        owned || return 0
        take "${ready[$i]}" || true
    done
}

# How long the run took, and what this folder says about one file: see
# watch-inotify.sh, which carries the commentary on the clock.
elapsed() {
    awk -v from="$1" -v to="$2" -v places="$places" \
        'BEGIN { printf "%." places "f", to - from }'
}

log_line() {
    local name=$1 bucket=$2 status=$3 stamp=$4 duration=$5 message=$6

    if [ -z "$log_json" ]; then
        printf '%s: %s (%s)\n' "$name" "$bucket" "$status"
        return 0
    fi

    # No status and no duration for a file filed without a run of its own.
    case $status in '' | *[!0-9]*) status=null ;; esac
    case $duration in '' | -) duration=null ;; esac
    printf '{"timestamp":"%s","folder":%s,"file":%s,"bucket":"%s","exit":%s,"duration":%s,"message":%s}\n' \
        "$stamp" "$(json_string "$root")" "$(json_string "$name")" \
        "$bucket" "$status" "$duration" "$(json_string "$message")"
}

# Impose a file already claimed into `work/`, and file it by what happened.
impose_claimed() {
    local name=$1 status=0 message bucket proof_file="" clocked stamp started
    local duration
    if [ -n "$proofs" ]; then
        proof_file="$proofs/$name"
    fi

    # The pair brackets the impose run and nothing else -- not the wait for
    # the file to settle, which happens in `handle` before this is called,
    # because what a shop asks of this number is how long the job took.
    clocked=$(date -u +"%Y-%m-%dT%H:%M:%SZ $clock")
    stamp=${clocked% *}
    started=${clocked#* }
    # The tally of runs that started and did not come back: see
    # watch-inotify.sh, and `sweep` below.
    printf '%s\n' "$stamp" >>"$work/.$name.runs" 2>/dev/null || true
    message=$(impose_it "$work/$name" "$out/$name" "$proof_file" 2>&1) || status=$?
    duration=$(elapsed "$started" "$(date -u +"$clock")")
    rm -f "$work/.$name.runs" || true

    # The status says which bucket; the sentence says why. Both go with the
    # file, because whoever opens that folder wants to know without digging
    # through a log.
    #
    # Quoted, all three, because an unquoted `done` reads to shellcheck as
    # the end of a loop (SC1010) and the three are one set.
    case $status in
    0) bucket="done" ;;
    1 | 3) bucket="rejected" ;; # the file or the job: do not retry
    *) bucket="failed" ;;       # the environment: fix it and run it again
    esac
    message=$(explain "$status" "$duration" "$message")
    file_claimed "$name" "$bucket" "$status" "$stamp" "$duration" "$message"
}

# File a claimed name into its bucket and log it: see watch-inotify.sh.
filed_count=0
failed_count=0
file_claimed() {
    local name=$1 bucket=$2 status=$3 stamp=$4 duration=$5 message=$6
    local filed tries suffix
    filed_count=$((filed_count + 1))
    if [ "$bucket" = failed ]; then
        failed_count=$((failed_count + 1))
    fi

    # Guarded, and this is not pedantry: `set -eu` makes an unguarded failure
    # here exit the whole script, so one file that cannot be filed -- a full
    # disk, a folder somebody chmodded -- would stop the watcher dead and
    # quietly. Leave it in `work/` instead, say so, and carry on; the next
    # start sweeps it up.
    #
    # Filed with `ln` and not `mv`, for the reason the claim is: `mv` replaces
    # whatever already has the name and says nothing. See watch-inotify.sh for
    # what that cost. So a name that is taken is left alone and this file goes
    # in beside it, with the moment its run started in its name.
    filed=$name
    tries=1
    while ! ln "$work/$name" "$root/$bucket/$filed" 2>/dev/null; do
        if { [ ! -e "$root/$bucket/$filed" ] && [ ! -L "$root/$bucket/$filed" ]; } ||
            [ "$tries" -gt 99 ]; then
            say "$name" 'imposed with status %s, but cannot be filed into %s/ -- left in work/' \
                "$status" "$bucket"
            return 1
        fi
        suffix=$(printf '%s' "$stamp" | tr -d ':-')
        [ "$tries" -gt 1 ] && suffix="$suffix-$tries"
        case $name in
        *.*) filed="${name%.*}.$suffix.${name##*.}" ;;
        *) filed="$name.$suffix" ;;
        esac
        tries=$((tries + 1))
    done
    rm -f "$work/$name" || true
    if [ "$filed" != "$name" ]; then
        say "$name" '%s/ already holds a file of that name, so this one is filed as %s' \
            "$bucket" "$filed"
    fi

    # What impose said, beside the file -- and nothing beside it when impose
    # said nothing, which is `-q` in the policy. A sentence left there by an
    # earlier file of the same name would otherwise read as this one's.
    if [ -n "$message" ]; then
        printf '%s\n' "$message" >"$root/$bucket/$filed.txt"
    else
        rm -f "$root/$bucket/$filed.txt"
    fi
    log_line "$name" "$bucket" "$status" "$stamp" "$duration" "$message"
    return 0
}

# Whether a path is an ordinary file, and what becomes of a claimed one that
# is not: see watch-inotify.sh for what a link and a pipe each did here.
ordinary() {
    [ -f "$1" ] && [ ! -L "$1" ]
}

discard() {
    rm -f "$work/$1" "$work/.$1.runs"
    say "$1" 'not an ordinary file once claimed -- a link or a pipe under a PDF'"'"'s name. Removed, not imposed.'
}

# How many runs of impose on a claimed file never came back, and what becomes
# of a leftover with two: see watch-inotify.sh for the loop this ends.
unfinished() {
    if [ -f "$work/.$1.runs" ]; then
        awk 'END { print NR }' "$work/.$1.runs"
    else
        echo 0
    fi
}

abandon() {
    rm -f "$work/.$1.runs" || true
    say "$1" 'the watcher went down during each of the last two runs of impose on this file,\nso it goes to failed/ without a third.'
    file_claimed "$1" "failed" "-" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "-" \
        "The watcher went down while impose was running on this file, twice: once, and again on the restart that followed. It was not run a third time, because a file that takes the watcher down with it would do so at every restart and hold up every file behind it. Look in the journal for what stopped the watcher -- an out-of-memory kill is the likely one -- and send the file again once that is dealt with."
}

# A name the inbox may have taken: into the wait, if it is artwork. The sweep
# comes through here too, because a file already in the inbox when this
# starts may still be arriving.
handle() {
    local name=$1
    # Which names are artwork, and why the rest are left where they are: see
    # watch-inotify.sh.
    case "$name" in
    .*) return 0 ;;
    *.[Pp][Dd][Ff]) ;;
    *) return 0 ;;
    esac
    ordinary "$in/$name" || return 0
    wait_for "$name"
}

# A name that has held still: claim it and impose it.
take() {
    local name=$1 trouble
    ordinary "$in/$name" || return 0

    # `ln`, not `mv -n`: linking fails when the name is already claimed, which
    # is what makes it a claim. `mv -n` skips a taken destination and still
    # exits 0, so a duplicate event, or the ordinary resend of a filename
    # still being worked on, would sail past the check and impose a file this
    # run already holds. Whoever loses the link leaves the file alone.
    #
    # `-P`, because this `ln` follows a symbolic link unless told not to, and
    # a link swapped in after the look above would otherwise be claimed as the
    # file it points at. Then looked at again where nobody else can write.
    if ! trouble=$(ln -P "$in/$name" "$work/$name" 2>&1); then
        # A claim lost to an earlier claim of the same name is the folder
        # working, and so is a file gone before it could be linked: the client
        # renamed it, or a duplicate event came for a claim already made. Any
        # other failure leaves the file in in/, and it used to be silent there.
        # The case that is easy to meet: on Linux, fs.protected_hardlinks
        # refuses the link to a user who neither owns the file nor can read and
        # write it, which is an upload from another account with a 022 umask.
        if [ -e "$in/$name" ] && [ ! -e "$work/$name" ] &&
            [ ! -L "$work/$name" ]; then
            say "$name" 'cannot be claimed, so it stays in in/:\n%s\nA file is claimed by hard-linking it into work/. On Linux a link to\nsomebody else'"'"'s file is refused unless this folder'"'"'s user can read\nand write it (fs.protected_hardlinks), so check who owns the upload.' \
                "$trouble"
        fi
        return 0
    fi
    rm -f "$in/$name"
    ordinary "$work/$name" || {
        discard "$name"
        return 0
    }
    rm -f "$work/.$name.runs" || true
    impose_claimed "$name"
}

# What a restart has to pick up, because an FSEvent does not survive one.
# fswatch reports changes from the moment it starts watching and nothing about
# what is already there, so without this every file sitting in the inbox at
# login, after a `launchctl kickstart`, or after this script was killed is
# invisible -- permanently, since the arrival that would have been its event
# is long past.
sweep() {
    local path name
    # `work/` first. We hold the lock, so nothing else is working this folder
    # and anything here was claimed by a run that did not finish. It is still
    # claimed -- the name in `work/` *is* the claim -- so finish the job
    # rather than putting it back, which would risk landing on a resend that
    # arrived in the meantime.
    for path in "$work"/*; do
        [ -e "$path" ] || [ -L "$path" ] || continue
        name=${path##*/}
        ordinary "$path" || {
            discard "$name"
            continue
        }
        # Run again once, not twice: see watch-inotify.sh.
        if [ "$(unfinished "$name")" -ge 2 ]; then
            abandon "$name" || true
            continue
        fi
        say "$name" 'left over from an earlier run; imposing it now'
        # A run killed after writing its press file and before filing the
        # artwork: see watch-inotify.sh.
        if [ -e "$out/$name" ]; then
            say "$name" '%s already holds a press file of that name. If the earlier run was stopped\nafter writing it, that press file is whole and this will be failed (4): check it,\nand move the artwork from failed/ to done/ yourself.' \
                "$out"
        fi
        impose_claimed "$name" || true
    done
    sweep_inbox
}

# Every file in the inbox, handled as if its event had just come. Run at each
# start, and again whenever FSEvents asks for the inbox to be looked at
# rather than naming a file in it: see the loop at the bottom.
sweep_inbox() {
    local path
    for path in "$in"/*; do
        # The pattern itself, when the inbox is empty.
        [ -e "$path" ] || [ -L "$path" ] || continue
        case ${path##*/} in
        *.[Pp][Dd][Ff])
            if ordinary "$path"; then
                handle "${path##*/}" || true
                continue
            fi
            ;;
        esac
        if [ -d "$path" ] && [ ! -L "$path" ]; then
            folder_noticed "${path##*/}"
            continue
        fi
        # Said once a sweep rather than once an event: an upload passing
        # through under its temporary name is not worth a line, and something
        # that is still here at the next start is.
        say "${path##*/}" 'left in in/, which takes an ordinary file whose name ends in .pdf and nothing else'
    done
    # The dot-names `*` leaves out. Two patterns, so that `.` and `..` are
    # not among them; each is itself when nothing matches.
    for path in "$in"/.[!.]* "$in"/..?*; do
        [ -e "$path" ] || [ -L "$path" ] || continue
        case ${path##*/} in
        ._*) ;;
        *.[Pp][Dd][Ff]) hidden_pdf "${path##*/}" ;;
        esac
    done
}

# A directory in the inbox is a job somebody sent as a folder of PDFs. The
# folder watches one level and opens nothing below it, so the files inside
# are never imposed; said when it arrives rather than at the next start,
# which is how it used to be found out about -- one line in the journal at a
# restart, for a customer who had been waiting since.
folder_sent() {
    say "$1" 'a folder, and in/ imposes only the PDFs put in it directly: nothing inside a folder is. Move the PDFs themselves into in/.'
}

# A name that starts with a dot is skipped, because it is what a Mac leaves
# beside a file on a share (`._book.pdf`) and what an upload is often called
# while it is still arriving. A sweep's `*` does not list one either, so a PDF
# named `.book.pdf` used to wait in the inbox with nothing anywhere saying so.
# Named by the sweep now, like any other name the folder will not take; the
# `._` files are still left out, being metadata rather than anybody's PDF.
hidden_pdf() {
    say "$1" 'left in in/: a name that starts with a dot is skipped, as an upload still arriving or a file a Mac left beside another. Rename it without the dot to impose it.'
}

# The sweep runs inside the reader, not before the pipeline, so that fswatch
# is already watching while it works: anything arriving during the sweep waits
# in the pipe instead of falling down the gap between listing the folder and
# starting to watch it. An event for a file the sweep already took finds the
# name gone and costs nothing.
#
# Four event names, and `Renamed` is the one that matters most. FSEvents has
# no "moved to": a file renamed into the folder is reported as `Renamed` and
# nothing else, measured with `fswatch -x` on macOS --
#
#     seen/copied.pdf Created IsFile Updated
#     seen/renamed.pdf IsFile Renamed
#
# -- and a rename is how a finished upload arrives from anything careful: a
# temporary name while it is written, then its own. This asked for `MovedTo`,
# which is inotify's word, and so never heard of one; every such file waited
# for the next restart to sweep it up. `MovedTo` stays for a monitor that
# does say it. A rename out of the folder is `Renamed` too, and costs a look
# at a name that is no longer there.
#
# `PlatformSpecific` is the fifth, and it is how a dropped event is heard.
# When FSEvents loses events -- its own queue or the kernel's filled -- it
# sends one event flagged MustScanSubDirs, with UserDropped or KernelDropped,
# naming a directory to look through rather than a file. fswatch 1.22.0 maps
# all three flags to `PlatformSpecific` (fsevents_monitor.cpp, read rather
# than measured: no drop could be caused here to watch one arrive), so
# without asking for it the notice is filtered out and the files it was
# about wait for a restart, as they did on Linux before `q_overflow`.
#
# So each event comes with its flags (`-x`, comma-separated, after the last
# space), and its path is sorted rather than cut down to its last part. A file
# directly in the inbox is handled. Something deeper is inside a directory
# somebody dropped there, which is never artwork. Anything else -- the inbox
# itself, with or without a trailing slash, or a directory above it -- is
# looked through again if it carries `PlatformSpecific`, and left alone if it
# does not. A path in a spelling of the inbox not matched here is treated as
# every path was before: its last part is taken as a name. The flag is what matters: a file taken out of the inbox makes
# FSEvents report the inbox too, as `Created,AttributeModified,IsDir`
# (measured in CI), and a rescan for every file would be a journal line for
# every file. FSEvents reports real paths, so a folder under /var is heard as
# /private/var, and both spellings are matched.
inbox=$(cd "$in" && pwd)
inbox_real=$(cd "$in" && pwd -P)
# What one record from fswatch means.
event() {
    local record=$1 path flags name
    path=${record% *}
    flags=,${record##* },
    # FSEvents may end a directory's path with a slash, as it does the
    # inbox's in a rescan; without it, `job1/` would sort as inside a folder.
    path=${path%/}
    name=${path##*/}
    case $path in
    "$inbox"/*/* | "$inbox_real"/*/*) return 0 ;;
    "$inbox"/?* | "$inbox_real"/?*)
        # A folder, by what is there rather than by the event's flags; one
        # renamed out is not there, and one already named is not named again.
        if [ -d "$in/$name" ] && [ ! -L "$in/$name" ]; then
            folder_noticed "$name"
            return 0
        fi
        handle "$name" || true
        return 0
        ;;
    esac
    case $flags in
    *,PlatformSpecific,*)
        say "" 'FSEvents asked for %s to be looked through again, as it does after dropping events; doing so' \
            "$in"
        sweep_inbox
        ;;
    *)
        # The inbox itself, which is nothing to do; or a spelling of its
        # path neither `pwd` gave, which is what this loop did with every
        # event before it sorted them: take the last part as a name, which
        # costs a look if it is not one.
        case $path in
        "$inbox" | "$inbox/" | "$inbox_real" | "$inbox_real/") ;;
        *) handle "$name" || true ;;
        esac
        ;;
    esac
}

# A run with --once has no event source: it sweeps, which puts every PDF in
# the inbox into the wait, and looks again every second -- or every POLL --
# until nothing is waiting, taking what has held still as it goes and
# anything that arrives meanwhile with it.
if [ -n "$once" ]; then
    sweep
    while owned && [ "$waiting_count" -gt 0 ]; do
        sleep "${interval:-1}"
        tick
    done
    if ! owned; then
        say "" '%s is held by another watcher now, so this one is leaving.' "$root"
        exit 1
    fi
    if [ "$failed_count" -gt 0 ]; then
        say "" 'nothing is left in %s to take, so this run is over: %s filed, %s of them to failed/.' \
            "$in" "$filed_count" "$failed_count"
        exit 1
    fi
    say "" 'nothing is left in %s to take, so this run is over: %s filed.' \
        "$in" "$filed_count"
    exit 0
fi

# The loop wakes once a second whether or not anything happened, so that
# `tick` can sample what is waiting: `read -t 1`. Two things about bash 3.2,
# which is /bin/bash on every Mac, shape it, both measured. A read that
# times out returns 1, the same as end of input, so the two are told apart
# by an explicit last record -- `ended`, which no path can be, since fswatch
# reports absolute ones -- written once fswatch has gone; and, as a backstop,
# by end of input failing at once where a timeout takes a second, five times
# running. Without both, an event source that died would be a loop failing
# instantly for ever, at full CPU. And a read that times out part way
# through a record throws the part away; the record is lost, which the
# inbox listing in `tick` makes a second's delay rather than a missed file.
{
    # A folder that polls says nothing here, for as long as the inbox is
    # there: the looks are the loop's, below.
    if [ -n "$interval" ]; then
        while [ -d "$in" ]; do sleep 1; done
    else
        fswatch -0 -x --event-flag-separator=, \
            --event Created --event MovedTo --event Renamed --event Updated \
            --event PlatformSpecific "$in" || :
    fi
    printf 'ended\0'
} | {
    sweep
    sampled=$SECONDS
    failed_fast=0
    while owned; do
        began=$SECONDS
        # `IFS=`, or `read` trims the record even with `-d`: see
        # watch-inotify.sh.
        if IFS= read -r -t 1 -d "" record; then
            failed_fast=0
            [ "$record" != ended ] || break
            event "$record"
        elif [ "$SECONDS" -eq "$began" ]; then
            failed_fast=$((failed_fast + 1))
            [ "$failed_fast" -lt 5 ] || break
        else
            failed_fast=0
        fi
        if [ $((SECONDS - sampled)) -ge "${interval:-1}" ]; then
            sampled=$SECONDS
            tick
        fi
    done
    # What was already waiting when the event source went is still the
    # client's to finish, and the inbox is nobody's to watch now: see the
    # names already taken in through to the end, for up to a minute, rather
    # than leave them for the restart. Nothing new is looked for.
    for ((drained = 0; drained < 60 && waiting_count > 0; drained++)); do
        owned || break
        sleep 1
        tick waiting-only
    done
}

# Reached only when the event source has gone away, and said with a status
# that is not 0: see watch-inotify.sh, where falling off this end was
# measured as a folder that stopped and reported success.
if owned; then
    say "" 'the event source ended, so nothing is watching %s.' "$root"
else
    say "" '%s is held by another watcher now, so this one is leaving.' "$root"
fi
exit 1
