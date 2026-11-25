#!/usr/bin/env bash

# check-machine-headroom.sh - decides whether this machine has
# CPU/RAM/disk headroom to start a heavy command (test suite,
# build, lint) without starving the human co-tenant of this
# laptop.

# Usage:
#   check-machine-headroom.sh
#
#   if check-machine-headroom.sh; then
#     ./run-heavy-command.sh
#   fi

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

# stdout is one greppable line, verdict word first. Every
# example below is one real stdout line, wrapped here only to
# fit this comment's width cap: fields are space-separated,
# with no line breaks, in the order shown.

# A GO line follows. A NO-GO line carries the same fields, then
# a reason="..." joining each failing gate with "; ".
#
#   HEADROOM=GO cpu_busy_pct=42.1 cpu_free_pct=57.9
#   min_cpu_free_pct=16 mem_total_mb=16384 mem_avail_mb=6144
#   mem_free_pct=37.5 min_mem_free_pct=16 disk_free_mb=104200
#   min_disk_mb=5120

# NO-GO reason example:
#   reason="CPU 4.4% free, need >= 16%; RAM 11.7% free, need
#   >= 16%"

# UNKNOWN example:
#   HEADROOM=UNKNOWN reason="neither /proc/stat nor sysctl
#   found; cannot measure CPU or memory"

# Settings, all env-overridable:
# - HEADROOM_MIN_FREE_CPU_PCT: default 16 (free CPU, percent).
# - HEADROOM_MIN_FREE_MEM_PCT: default 16 (available RAM,
#   percent of total).
#
# - HEADROOM_MIN_FREE_DISK_MB: default 5120 (free disk, MiB).
# - HEADROOM_CPU_SAMPLE_SECONDS: default 1 (CPU sample window).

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
  elif command -v sysctl >/dev/null 2>&1; then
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
# (the stdout line) and fail_reason (the NO-GO reason, or "").
#
# Returns 0 for GO, 1 for NO-GO, 2 for UNKNOWN.
check_once() {
  local min_cpu="$HEADROOM_MIN_FREE_CPU_PCT" min_mem="$HEADROOM_MIN_FREE_MEM_PCT"
  local min_disk="$HEADROOM_MIN_FREE_DISK_MB" cpu_busy_pct mem_free_pct fields
  fail_reason=""

  if ! measure; then
    verdict_line="HEADROOM=UNKNOWN reason=\"$unknown_reason\""
    return 2
  fi

  cpu_busy_pct="$(awk -v f="$cpu_free_pct" 'BEGIN { printf "%.1f\n", 100 - f }')"
  mem_free_pct="$(percent "$mem_avail_mb" "$mem_total_mb")"

  at_least "$cpu_free_pct" "$min_cpu" ||
    fail_reason="CPU ${cpu_free_pct}% free, need >= ${min_cpu}%"
  at_least "$mem_free_pct" "$min_mem" ||
    fail_reason="${fail_reason:+$fail_reason; }RAM ${mem_free_pct}% free, need >= ${min_mem}%"
  at_least "$disk_free_mb" "$min_disk" ||
    fail_reason="${fail_reason:+$fail_reason; }disk ${disk_free_mb} MB free, need >= ${min_disk} MB"

  fields="cpu_busy_pct=$cpu_busy_pct cpu_free_pct=$cpu_free_pct min_cpu_free_pct=$min_cpu"
  fields="$fields mem_total_mb=$mem_total_mb mem_avail_mb=$mem_avail_mb"
  fields="$fields mem_free_pct=$mem_free_pct min_mem_free_pct=$min_mem"
  fields="$fields disk_free_mb=$disk_free_mb min_disk_mb=$min_disk"

  if [ -z "$fail_reason" ]; then
    verdict_line="HEADROOM=GO $fields"
    return 0
  fi
  verdict_line="HEADROOM=NO-GO $fields reason=\"$fail_reason\""
  return 1
}

main() {
  local status
  check_once
  status=$?
  printf '%s\n' "$verdict_line"
  exit "$status"
}

if ! (return 0 2>/dev/null); then
  main "$@"
fi
