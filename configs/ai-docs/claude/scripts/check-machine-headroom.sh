#!/usr/bin/env bash

# check-machine-headroom.sh - decides whether this machine has
# CPU/RAM/disk headroom to start a heavy command (test suite,
# build, lint) without starving the human co-tenant of this
# laptop.

# Usage:
#   check-machine-headroom.sh                 # check once
#   check-machine-headroom.sh --wait [MAX]    # retry until GO
#
#   check-machine-headroom.sh --wait && ./run-heavy-command.sh

# --wait re-checks on NO-GO until GO, UNKNOWN, or MAX seconds
# (default 540) of wall clock pass. 540 keeps the wait inside
# the Bash tool's 600s foreground cap, but a command chained
# with && gets only the time left: pass a smaller MAX.

# The first wait is 8s. Wait n >= 2 uses equal jitter: half
# of backoff = min(120, 8 * 2^(n-1)), plus a random share of
# the other half. Each wait is clipped to the budget left.

# Why equal jitter: full jitter can draw ~0s and re-check at
# once, spending a CPU sample on the same load; equal jitter
# keeps half the backoff as a floor and still spreads agents
# that hit NO-GO together.
#
# Why a 120s cap: load that clears is noticed within 2 minutes.
# Equal jitter is defined in AWS's "Exponential Backoff And
# Jitter": aws.amazon.com/blogs/architecture/
# exponential-backoff-and-jitter/

# Each NO-GO under --wait prints on stderr the readable block,
# then one line with the attempt number, the failing gates,
# the wait's length, start and end as clock times, and the
# seconds waited so far; exact lines are pinned in the tests.
#
# A spent budget exits 1 after a "giving up" line; UNKNOWN
# exits 2 at once, since waiting cannot fix an unmeasurable
# gate.

# Exit codes:
# - 0: GO, every gate passes.
# - 1: NO-GO, at least one gate fails.
#
# - 2: UNKNOWN, a gate could not be measured; treated as
#     NO-GO by any caller that only checks the exit code.
#

# The gates reserve a share of the machine for the human:
# - CPU: at least 16% of all cores' time stays free over the
#   sample window.
#
# - RAM: at least 16% of total memory stays available.
# - Disk: at least 5120 MB free on the current filesystem.

# stdout is one greppable line: HEADROOM=GO or HEADROOM=NO-GO,
# then space-separated key=value fields in this order:
# - CPU: cpu_busy_pct cpu_free_pct min_cpu_free_pct.
#
# - RAM: mem_total_mb mem_avail_mb mem_free_pct
#   min_mem_free_pct.
#
# - Swap: swap_total_mb swap_used_mb swap_used_pct.
# - Disk: disk_free_mb min_disk_mb.

# A NO-GO line ends with a reason joining each failing gate,
# e.g. reason="CPU 4.4% free, need >= 16%; RAM 11.7% free,
# need >= 16%". Full lines are pinned in
# tests/test-check-machine-headroom.sh.

# Swap is reported, never gated: macOS keeps swap nearly full
# on a healthy machine (92% used while RAM was 16% free on
# 2026-11-25), so a swap floor would block for nothing.
#
# No swap configured reads as 0.

# UNKNOWN example:
#   HEADROOM=UNKNOWN reason="neither /proc/stat nor sysctl
#   found; cannot measure CPU or memory"

# On NO-GO, stderr also carries a block for the human: one
# line per gate with its verdict, each followed by the top 3
# processes using that resource. GO and UNKNOWN keep stderr
# empty.

# Settings, all env-overridable:
# - HEADROOM_MIN_FREE_CPU_PCT: default 16 (free CPU, percent).
# - HEADROOM_MIN_FREE_MEM_PCT: default 16 (available RAM,
#   percent of total).
#
# - HEADROOM_MIN_FREE_DISK_MB: default 5120 (free disk, MiB).
# - HEADROOM_CPU_SAMPLE_SECONDS: default 1 (CPU sample window).
# - HEADROOM_JITTER_FRACTION: unset draws from $RANDOM; a
#   number from 0 to 1 pins the jitter, for tests.
#

# HEADROOM_PROC_ROOT overrides the /proc mount point, so tests
# can point the Linux code path at a fixture directory without
# touching the real /proc.

# CPU is a sampled percentage, never the load average.
#
# The load average also counts processes waiting on disk, and a
# load-per-core ratio means nothing a human can relate to "how
# busy is my machine" - the sampled busy/free share does.

# Percentages print with one decimal, and each gate compares
# that printed value, so the stdout line never shows a value
# that looks passing next to a failing verdict.

# Platform selection is existence-based, never
# `uname`/$OSTYPE: the Linux path is taken when
# $HEADROOM_PROC_ROOT/stat exists, and the macOS/sysctl path
# otherwise.

# A missing MemAvailable: line in /proc/meminfo (pre-3.14
# kernel) is reported UNKNOWN rather than reconstructed from
# MemFree, which undercounts reclaimable page cache and would
# report a confident false NO-GO.

# macOS "available" memory deliberately excludes `active`
# and `wired` pages - only free + inactive + speculative +
# purgeable count.
#
# Read the page size via `sysctl -n hw.pagesize`, never a
# hardcoded 4096: Apple Silicon uses 16384, and hardcoding
# is wrong by 4x.

# This script writes nothing to disk and caches nothing -
# headroom is a live-only signal, and a stale read is worse than
# no read.

set -uo pipefail

: "${HEADROOM_MIN_FREE_CPU_PCT:=16}"
: "${HEADROOM_MIN_FREE_MEM_PCT:=16}"
: "${HEADROOM_MIN_FREE_DISK_MB:=5120}"
: "${HEADROOM_CPU_SAMPLE_SECONDS:=1}"

# proc_root_path - the /proc mount point to read, or the
# HEADROOM_PROC_ROOT override tests use to point this at a
# fixture directory.
proc_root_path() {
  printf '%s\n' "${HEADROOM_PROC_ROOT:-/proc}"
}

# is_number - true when $1 is a bare non-negative integer or
# decimal (no sign, no exponent).
#
# Guards every value this script feeds into
# `awk`/`[ -gt ]` arithmetic, so a malformed or
# missing source value is caught before it can crash the script
# or silently coerce to zero.
is_number() {
  printf '%s' "$1" | grep -Eq '^[0-9]+(\.[0-9]+)?$'
}

# percent - $1 as a share of $2, in percent with one decimal.
percent() {
  awk -v part="$1" -v whole="$2" 'BEGIN { printf "%.1f\n", 100 * part / whole }'
}

# ----------------------------------------------------------
# Linux readers
# ----------------------------------------------------------

# linux_cpu_counters - "<idle> <total>" jiffies from the "cpu "
# line of $proc_root/stat: idle is idle + iowait, total is
# user through steal (guest time is already inside user).
#
# Fails when the line is missing or a counter is not a number.
linux_cpu_counters() {
  awk '/^cpu / {
    for (i = 2; i <= 9; i++) if ($i !~ /^[0-9]+$/) exit 1
    print $5 + $6, $2 + $3 + $4 + $5 + $6 + $7 + $8 + $9
    found = 1
    exit
  } END { exit !found }' "$1/stat" 2>/dev/null
}

# linux_cpu_free_pct - the idle share of CPU time between two
# reads of $proc_root/stat taken $2 seconds apart.
#
# Returns 1 when a read is malformed, 3 when the counters did
# not advance (a zero total would divide by zero).
linux_cpu_free_pct() {
  local proc_root="$1" sample="$2" before after
  before="$(linux_cpu_counters "$proc_root")" || return 1
  sleep "$sample"
  after="$(linux_cpu_counters "$proc_root")" || return 1
  awk -v before="$before" -v after="$after" 'BEGIN {
    split(before, b, " ")
    split(after, a, " ")
    total = a[2] - b[2]
    if (total <= 0) exit 3
    printf "%.1f\n", 100 * (a[1] - b[1]) / total
  }'
}

# linux_meminfo_kb - the kB value of the $2 line in
# $proc_root/meminfo; fails when that line is absent.
linux_meminfo_kb() {
  local kb
  kb="$(awk -v key="$2:" '$1 == key { print $2; exit }' "$1/meminfo" 2>/dev/null)"
  is_number "$kb" || return 1
  printf '%s\n' "$kb"
}

# linux_swap_mb - "<total> <used>" swap MiB from SwapTotal and
# SwapFree in $proc_root/meminfo; "0 0" when either is absent.
linux_swap_mb() {
  local total_kb free_kb
  if total_kb="$(linux_meminfo_kb "$1" SwapTotal)" &&
    free_kb="$(linux_meminfo_kb "$1" SwapFree)"; then
    printf '%s %s\n' $((total_kb / 1024)) $(((total_kb - free_kb) / 1024))
    return 0
  fi
  printf '0 0\n'
}

# ----------------------------------------------------------
# macOS readers
# ----------------------------------------------------------

# macos_cpu_free_pct - the idle percentage from the LAST
# "CPU usage:" line of `top -l 2 -n 0 -s <seconds>`.
#
# top's first sample covers no interval and reads near-idle on
# a busy machine, so only the second one is a real sample.
macos_cpu_free_pct() {
  local idle
  idle="$(top -l 2 -n 0 -s "$1" 2>/dev/null | awk '/^CPU usage:/ {
    for (i = 2; i <= NF; i++) if ($i ~ /^idle/) last = $(i - 1)
  } END { sub(/%$/, "", last); print last }')"
  is_number "$idle" || return 1
  awk -v idle="$idle" 'BEGIN { printf "%.1f\n", idle }'
}

# macos_mem_total_mb - `sysctl -n hw.memsize` bytes, in MiB.
macos_mem_total_mb() {
  local bytes
  bytes="$(sysctl -n hw.memsize 2>/dev/null)"
  is_number "$bytes" || return 1
  awk -v b="$bytes" 'BEGIN { printf "%d\n", b / 1048576 }'
}

# macos_swap_mb - "<total> <used>" swap MiB from `sysctl -n
# vm.swapusage`, which prints "total = 11264.00M  used =
# 10356.44M  free = ...".
#
# A "G" suffix is scaled to MiB; output that does not parse
# reads "0 0", since swap is reported and never gates.
macos_swap_mb() {
  sysctl -n vm.swapusage 2>/dev/null | awk '
    function mb(v) { return v ~ /G$/ ? v * 1024 : v + 0 }
    {
      for (i = 1; i + 2 <= NF; i++) {
        if ($i == "total" && $(i + 1) == "=") total = mb($(i + 2))
        if ($i == "used" && $(i + 1) == "=") used = mb($(i + 2))
      }
    }
    END { printf "%d %d\n", total, used }'
}

# macos_mem_avail_mb - (free + inactive + speculative +
# purgeable) pages from `vm_stat`, times the real page size
# from `sysctl -n hw.pagesize` (never hardcoded), in MiB.
#
# `active` and `wired` pages are deliberately
# excluded - they are not memory a new process can claim without
# contention.
macos_mem_avail_mb() {
  local pagesize vmstat_out free inactive spec purg v
  command -v vm_stat >/dev/null 2>&1 || return 1
  pagesize="$(sysctl -n hw.pagesize 2>/dev/null)"
  is_number "$pagesize" || return 1
  vmstat_out="$(vm_stat 2>/dev/null)" || return 1

  free="$(printf '%s\n' "$vmstat_out" | grep 'Pages free:' | grep -oE '[0-9]+')"
  inactive="$(printf '%s\n' "$vmstat_out" | grep 'Pages inactive:' | grep -oE '[0-9]+')"
  spec="$(printf '%s\n' "$vmstat_out" | grep 'Pages speculative:' | grep -oE '[0-9]+')"
  purg="$(printf '%s\n' "$vmstat_out" | grep 'Pages purgeable:' | grep -oE '[0-9]+')"

  for v in "$free" "$inactive" "$spec" "$purg"; do
    is_number "$v" || return 1
  done

  awk -v f="$free" -v i="$inactive" -v s="$spec" -v p="$purg" -v ps="$pagesize" \
    'BEGIN { printf "%d\n", (f + i + s + p) * ps / 1048576 }'
}

# ----------------------------------------------------------
# Shared: disk (identical logic on both platforms)
# ----------------------------------------------------------

# read_disk_free_mb - free space on the current working
# directory's filesystem, in MiB, from `df -Pk .`.
read_disk_free_mb() {
  df -Pk . 2>/dev/null | awk 'NR==2 { printf "%d\n", $4 / 1024 }'
}

# ----------------------------------------------------------
# Offenders: the processes using the most of each resource
# ----------------------------------------------------------

# top3 - reads "<number><TAB><label>" rows and prints the
# labels of the 3 largest numbers, joined with ", ".
#
# Rows at 0 are skipped, and nothing prints when none remain.
# The pick runs inside awk so the script needs no `sort`.
top3() {
  awk -F '\t' '$1 + 0 > 0 {
    k = $1 + 0
    for (i = 1; i <= 3; i++) if (!(i in key) || k > key[i]) break
    if (i > 3) next
    for (j = 3; j > i; j--) if ((j - 1) in key) { key[j] = key[j - 1]; lab[j] = lab[j - 1] }
    key[i] = k
    lab[i] = $2
  } END {
    for (i = 1; i <= 3 && (i in key); i++) printf "%s%s", (i > 1 ? ", " : ""), lab[i]
    if (1 in key) print ""
  }'
}

# ps_offenders - the top 3 rows of `ps -A -o
# pid=,pcpu=,rss=,comm=` on stdin: by CPU when $1 is cpu, by
# resident memory otherwise.
#
# comm is the last column and may hold spaces, so the name is
# what follows the third field, cut to its path basename.
ps_offenders() {
  awk -v by="$1" '{
    name = $0
    sub(/^ *[^ ]+ +[^ ]+ +[^ ]+ +/, "", name)
    n = split(name, part, "/")
    name = part[n]
    if (by == "cpu") printf "%s\t%s (pid %s) %s%%\n", $2, name, $1, $2
    else printf "%s\t%s (pid %s) %d MB\n", $3, name, $1, $3 / 1024
  }' | top3
}

# linux_swap_offenders - the top 3 processes by the VmSwap
# line of $proc_root/<pid>/status.
#
# grep reads every status file in one call and skips files of
# processes that exit meanwhile, where awk would abort on them.
linux_swap_offenders() {
  grep -H -E '^(Name|VmSwap):' "$1"/[0-9]*/status 2>/dev/null | awk '{
    at = index($0, "/status:")
    pid = substr($0, 1, at - 1)
    sub(/.*\//, "", pid)
    rest = substr($0, at + 8)
    if (rest ~ /^Name:/) { sub(/^Name:[ \t]*/, "", rest); name[pid] = rest }
    else { sub(/^VmSwap:[ \t]*/, "", rest); kb[pid] = rest + 0 }
  } END {
    for (p in kb) printf "%d\t%s (pid %s) %d MB\n", kb[p], name[p], p, kb[p] / 1024
  }' | top3
}

# macos_top_offenders - the top 3 processes by one column of
# `top -l 1 -stats pid,command,mem,cmprs` rows on stdin: MEM
# when $1 is mem, CMPRS otherwise.
#
# MEM is the footprint Activity Monitor shows; ps RSS misses
# compressed pages (the Virtualization VM read 450 MB RSS
# against 4105M MEM on 2026-11-25).
#
# macOS exposes no per-process swap, and compressed memory is
# what it pages out to swap first, so CMPRS stands in for it.
macos_top_offenders() {
  awk -v col="$1" '
    function mb(v,  unit, n) {
      sub(/[+-]$/, "", v)
      unit = substr(v, length(v))
      n = v + 0
      if (unit == "G") return n * 1024
      if (unit == "M") return n
      if (unit == "K") return n / 1024
      return n / 1048576
    }
    header && NF >= 4 {
      name = $0
      sub(/^ *[^ ]+ +/, "", name)
      sub(/ +[^ ]+ +[^ ]+ *$/, "", name)
      m = mb(col == "mem" ? $(NF - 1) : $NF)
      printf "%d\t%s (pid %s) %d MB\n", m, name, $1, m
    }
    $1 == "PID" { header = 1 }' | top3
}

# print_no_go_block - the human-readable NO-GO reading on
# stderr: one line per gate with its verdict, each followed
# by the top 3 processes using that resource.
#
# Offenders are read only here, so a GO run pays nothing.
# CPU always ranks by ps, since a one-sample `top -l 1` has
# no interval to measure CPU over.
print_no_go_block() {
  local ps_out="" top_out cpu_top="unavailable" mem_top="unavailable" swap_top="unavailable"
  local mem_label="top" swap_label="top"
  command -v ps >/dev/null 2>&1 && ps_out="$(ps -A -o pid=,pcpu=,rss=,comm= 2>/dev/null)"
  [ -n "$ps_out" ] && cpu_top="$(printf '%s\n' "$ps_out" | ps_offenders cpu)"
  if [ "$platform" = linux ]; then
    [ -n "$ps_out" ] && mem_top="$(printf '%s\n' "$ps_out" | ps_offenders rss)"
    swap_top="$(linux_swap_offenders "$(proc_root_path)")"
  else
    mem_label="top by footprint"
    swap_label="top compressed memory (macOS has no per-process swap)"
    top_out="$(top -l 1 -stats pid,command,mem,cmprs 2>/dev/null)"
    if [ -n "$top_out" ]; then
      mem_top="$(printf '%s\n' "$top_out" | macos_top_offenders mem)"
      swap_top="$(printf '%s\n' "$top_out" | macos_top_offenders cmprs)"
    fi
  fi

  {
    printf 'CPU   %s%% busy, %s%% free (need >= %s%% free) - %s\n' \
      "$cpu_busy_pct" "$cpu_free_pct" "$HEADROOM_MIN_FREE_CPU_PCT" "$cpu_gate"
    printf '      top: %s\n' "${cpu_top:-none}"
    printf 'RAM   %s of %s MB used, %s%% free (need >= %s%% free) - %s\n' \
      $((mem_total_mb - mem_avail_mb)) "$mem_total_mb" "$mem_free_pct" "$HEADROOM_MIN_FREE_MEM_PCT" "$mem_gate"
    printf '      %s: %s\n' "$mem_label" "${mem_top:-none}"
    printf 'Swap  %s of %s MB used (%s%%) - report only\n' "$swap_used_mb" "$swap_total_mb" "$swap_used_pct"
    printf '      %s: %s\n' "$swap_label" "${swap_top:-none}"
    printf 'Disk  %s MB free (need >= %s MB) - %s\n' "$disk_free_mb" "$HEADROOM_MIN_FREE_DISK_MB" "$disk_gate"
  } >&2
}

# ----------------------------------------------------------
# Measurement and verdict
# ----------------------------------------------------------

# at_least - true when $1 >= $2, compared as floats via awk so
# this works for both integer and decimal inputs.
at_least() {
  awk -v v="$1" -v t="$2" 'BEGIN { exit !(v >= t) }'
}

# measure - reads every gate's value into the cpu_free_pct,
# mem_total_mb, mem_avail_mb and disk_free_mb globals.
#
# On failure it sets unknown_reason and returns 1.
measure() {
  local proc_root sample status mem_total_kb mem_avail_kb
  proc_root="$(proc_root_path)"
  sample="$HEADROOM_CPU_SAMPLE_SECONDS"
  unknown_reason=""

  if [ -f "$proc_root/stat" ]; then
    platform=linux
    cpu_free_pct="$(linux_cpu_free_pct "$proc_root" "$sample")"
    status=$?
    if [ "$status" -eq 3 ]; then
      unknown_reason="cpu counters in /proc/stat did not advance over the sample; cannot compute CPU usage"
      return 1
    elif [ "$status" -ne 0 ]; then
      unknown_reason="malformed /proc/stat: cannot parse the cpu line"
      return 1
    fi
    if ! mem_total_kb="$(linux_meminfo_kb "$proc_root" MemTotal)" ||
      ! mem_avail_kb="$(linux_meminfo_kb "$proc_root" MemAvailable)"; then
      unknown_reason="MemTotal or MemAvailable not found in /proc/meminfo"
      return 1
    fi
    mem_total_mb=$((mem_total_kb / 1024))
    mem_avail_mb=$((mem_avail_kb / 1024))
    read -r swap_total_mb swap_used_mb <<<"$(linux_swap_mb "$proc_root")"
  elif command -v sysctl >/dev/null 2>&1; then
    platform=macos
    cpu_free_pct="$(macos_cpu_free_pct "$sample")" || {
      unknown_reason="top printed no parseable CPU usage line; cannot measure CPU"
      return 1
    }
    mem_total_mb="$(macos_mem_total_mb)" || {
      unknown_reason="cannot read total memory from sysctl hw.memsize"
      return 1
    }
    mem_avail_mb="$(macos_mem_avail_mb)" || {
      unknown_reason="vm_stat unavailable or unparseable; cannot determine available memory"
      return 1
    }
    read -r swap_total_mb swap_used_mb <<<"$(macos_swap_mb)"
  else
    unknown_reason="neither /proc/stat nor sysctl found; cannot measure CPU or memory"
    return 1
  fi

  disk_free_mb="$(read_disk_free_mb)"
  if ! is_number "$disk_free_mb"; then
    unknown_reason="cannot determine free disk space from df"
    return 1
  fi
}

# check_once - measures every gate once and sets verdict_line
# (the stdout line), fail_reason (the NO-GO reason, or "") and
# the per-gate words cpu_gate, mem_gate and disk_gate.
#
# Returns 0 for GO, 1 for NO-GO, 2 for UNKNOWN.
check_once() {
  local min_cpu="$HEADROOM_MIN_FREE_CPU_PCT" min_mem="$HEADROOM_MIN_FREE_MEM_PCT"
  local min_disk="$HEADROOM_MIN_FREE_DISK_MB" fields
  fail_reason=""
  cpu_gate=GO
  mem_gate=GO
  disk_gate=GO

  if ! measure; then
    verdict_line="HEADROOM=UNKNOWN reason=\"$unknown_reason\""
    return 2
  fi

  cpu_busy_pct="$(awk -v f="$cpu_free_pct" 'BEGIN { printf "%.1f\n", 100 - f }')"
  mem_free_pct="$(percent "$mem_avail_mb" "$mem_total_mb")"
  swap_used_pct="0.0"
  [ "$swap_total_mb" -gt 0 ] && swap_used_pct="$(percent "$swap_used_mb" "$swap_total_mb")"

  if ! at_least "$cpu_free_pct" "$min_cpu"; then
    cpu_gate=NO-GO
    fail_reason="CPU ${cpu_free_pct}% free, need >= ${min_cpu}%"
  fi
  if ! at_least "$mem_free_pct" "$min_mem"; then
    mem_gate=NO-GO
    fail_reason="${fail_reason:+$fail_reason; }RAM ${mem_free_pct}% free, need >= ${min_mem}%"
  fi
  if ! at_least "$disk_free_mb" "$min_disk"; then
    disk_gate=NO-GO
    fail_reason="${fail_reason:+$fail_reason; }disk ${disk_free_mb} MB free, need >= ${min_disk} MB"
  fi

  fields="cpu_busy_pct=$cpu_busy_pct cpu_free_pct=$cpu_free_pct min_cpu_free_pct=$min_cpu"
  fields="$fields mem_total_mb=$mem_total_mb mem_avail_mb=$mem_avail_mb"
  fields="$fields mem_free_pct=$mem_free_pct min_mem_free_pct=$min_mem"
  fields="$fields swap_total_mb=$swap_total_mb swap_used_mb=$swap_used_mb"
  fields="$fields swap_used_pct=$swap_used_pct disk_free_mb=$disk_free_mb min_disk_mb=$min_disk"

  if [ -z "$fail_reason" ]; then
    verdict_line="HEADROOM=GO $fields"
    return 0
  fi
  verdict_line="HEADROOM=NO-GO $fields reason=\"$fail_reason\""
  return 1
}

# ----------------------------------------------------------
# --wait: re-check with backoff until GO or the budget is spent
# ----------------------------------------------------------

# clock_time - epoch $1 as local HH:MM:SS: GNU `date -d @N`
# first, then BSD `date -r N`.
#
# GNU goes first because GNU `-r` reads its argument as a file
# name, while BSD `-d` fails cleanly.
clock_time() {
  date -d "@$1" +%H:%M:%S 2>/dev/null || date -r "$1" +%H:%M:%S 2>/dev/null
}

# wait_seconds - the length of wait $1, given jitter fraction
# $2 in [0, 1]: wait 1 is 8s, and wait n >= 2 draws from
# [backoff/2, backoff] with backoff = min(120, 8 * 2^(n-1)).
wait_seconds() {
  awk -v n="$1" -v f="$2" 'BEGIN {
    if (n == 1) { print 8; exit }
    b = 8 * 2 ^ (n - 1)
    if (b > 120) b = 120
    printf "%d\n", b / 2 + f * b / 2 + 0.5
  }'
}

# jitter_fraction - HEADROOM_JITTER_FRACTION when set (tests
# pin it), else a fresh draw from $RANDOM.
jitter_fraction() {
  if [ -n "${HEADROOM_JITTER_FRACTION:-}" ]; then
    printf '%s\n' "$HEADROOM_JITTER_FRACTION"
  else
    awk -v r="$RANDOM" 'BEGIN { printf "%.4f\n", r / 32768 }'
  fi
}

# unknown_exit - prints an UNKNOWN line with reason $1, exits 2.
unknown_exit() {
  printf 'HEADROOM=UNKNOWN reason="%s"\n' "$1"
  exit 2
}

# wait_main - re-checks until GO, UNKNOWN, or $1 seconds of
# wall clock have passed since the first check began.
#
# Each NO-GO prints the readable block, then one line saying
# the attempt, the wait's length, start and end, and the time
# waited so far. stdout carries only the final verdict line.
wait_main() {
  local max="$1" start now elapsed remaining pause sleep_pid attempt=1 status
  if [ -n "${HEADROOM_JITTER_FRACTION:-}" ] &&
    { ! is_number "$HEADROOM_JITTER_FRACTION" || ! at_least 1 "$HEADROOM_JITTER_FRACTION"; }; then
    unknown_exit "HEADROOM_JITTER_FRACTION must be a number from 0 to 1, got $HEADROOM_JITTER_FRACTION"
  fi
  start="$(date +%s 2>/dev/null)"
  is_number "$start" || unknown_exit "date +%s printed no epoch; cannot time the wait"

  while :; do
    check_once
    status=$?
    now="$(date +%s 2>/dev/null)"
    elapsed=$((now - start))
    if [ "$status" -ne 1 ]; then
      printf '%s\n' "$verdict_line"
      if [ "$status" -eq 0 ] && [ "$attempt" -gt 1 ]; then
        printf 'headroom: GO on attempt %s after %ss\n' "$attempt" "$elapsed" >&2
      fi
      exit "$status"
    fi
    print_no_go_block
    remaining=$((max - elapsed))
    if [ "$remaining" -le 0 ]; then
      printf '%s\n' "$verdict_line"
      printf 'headroom: still NO-GO after %ss and %s attempts - giving up\n' "$elapsed" "$attempt" >&2
      exit 1
    fi
    pause="$(wait_seconds "$attempt" "$(jitter_fraction)")"
    [ "$pause" -gt "$remaining" ] && pause="$remaining"
    printf 'headroom: attempt %s NO-GO (%s) - waiting %ss, from %s until %s - waited %ss of %ss so far\n' \
      "$attempt" "$fail_reason" "$pause" "$(clock_time "$now")" "$(clock_time $((now + pause)))" \
      "$elapsed" "$max" >&2

    # A foreground sleep outlives a TERM that kills this script,
    # keeping the caller's pipes open. Waiting on a background
    # sleep lets the trap run at once and kill it.
    sleep "$pause" &
    sleep_pid=$!
    trap 'kill "$sleep_pid" 2>/dev/null; exit 143' TERM
    trap 'kill "$sleep_pid" 2>/dev/null; exit 130' INT
    wait "$sleep_pid"
    trap - TERM INT
    attempt=$((attempt + 1))
  done
}

main() {
  local status usage="usage: check-machine-headroom.sh [--wait [MAX_SECONDS]]"
  case "$#:${1:-}" in
    0:) ;;
    1:--wait) wait_main 540 ;;
    2:--wait)
      case "$2" in
        '' | *[!0-9]*) unknown_exit "$usage" ;;
      esac
      wait_main "$2"
      ;;
    *) unknown_exit "$usage" ;;
  esac
  check_once
  status=$?
  printf '%s\n' "$verdict_line"
  [ "$status" -eq 1 ] && print_no_go_block
  exit "$status"
}

if ! (return 0 2>/dev/null); then
  main "$@"
fi
