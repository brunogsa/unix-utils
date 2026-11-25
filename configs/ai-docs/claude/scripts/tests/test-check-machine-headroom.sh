#!/usr/bin/env bash

# test-check-machine-headroom.sh - plain-bash test file for
# check-machine-headroom.sh, the CPU/RAM/disk headroom gate an
# AI agent calls before launching a heavy command.

# Usage:
#   bash test-check-machine-headroom.sh

# No bats dependency by design - same precedent as:
#   scripts/tests/test-resolve-base-ref.sh
#   scripts/tests/test-statusline-tier.sh

# Every fixture builds its own throwaway scratch dir (a fake
# /proc tree and/or a fake bin/ dir) and points the script at it
# via HEADROOM_PROC_ROOT and a curated PATH.
#
# The real /proc, the real sysctl/vm_stat/top/df/sleep, and the
# real filesystem outside each fixture's own scratch dir are
# never touched, and no test sleeps for real.
#
# PATH is always fully curated (env -i, never merely
# prepended-to), so a tool a test means to keep absent (sysctl,
# vm_stat, top) stays genuinely unreachable regardless of what
# the host machine has installed.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_UNDER_TEST="$script_dir/../check-machine-headroom.sh"
real_bash="$(command -v bash)"

pass_count=0
fail_count=0

# assert_eq - inline assert helper: compares expected vs
# actual, prints ok/not-ok.
assert_eq() {
  local description="$1" expected="$2" actual="$3"
  if [ "$expected" = "$actual" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  expected: %s\n  actual:   %s\n' "$description" "$expected" "$actual"
  fi
}

# scratch_dir - a fresh throwaway directory for one test.
scratch_dir() {
  mktemp -d "${TMPDIR:-/tmp}/check-machine-headroom-test.XXXXXX"
}

# empty_proc_root - a scratch dir with no stat file, so the
# script's existence check falls through to the macOS/sysctl
# branch (or to "neither" when sysctl is also curated out).
empty_proc_root() {
  scratch_dir
}

# add_real_tool - symlinks the host's real $tool into $bindir,
# for the handful of generic utilities (awk, grep) every
# fixture needs regardless of which platform branch it drives.
add_real_tool() {
  local bindir="$1" tool="$2" real
  mkdir -p "$bindir"
  real="$(command -v "$tool" 2>/dev/null)" || return 1
  ln -sf "$real" "$bindir/$tool"
}

# build_linux_proc_root - writes stat (the "cpu " line read
# before the sample sleep) and meminfo under $dir.
#
# $mem_avail_kb of "" omits the MemAvailable: line entirely.
build_linux_proc_root() {
  local dir="$1" cpu_line="$2" mem_total_kb="$3" mem_avail_kb="$4"
  mkdir -p "$dir"
  printf '%s\ncpu0 1 2 3 4 5 6 7 8 0 0\n' "$cpu_line" >"$dir/stat"
  {
    printf 'MemTotal:       %s kB\n' "$mem_total_kb"
    printf 'MemFree:        1000000 kB\n'
    if [ -n "$mem_avail_kb" ]; then
      printf 'MemAvailable:   %s kB\n' "$mem_avail_kb"
    fi
  } >"$dir/meminfo"
}

# Shared stubs - df, sysctl, vm_stat, top and sleep are written
# once into $shared_dir and exec'd once as a warm-up.
#
# macOS scans every newly written executable on its first exec,
# so a per-case stub costs one scan per case; a symlink does
# not.
#
# Each case's values live in "<tool>*.fixture" files beside its
# symlink, which the stub finds through ${0%/*} ($0 is the
# symlink path).
#
# Stubs use only builtins, because env -i leaves no cat or
# dirname on PATH.
#
# A stub is never rewritten after linking: that write would
# follow the symlink and change it for every other case.
shared_dir="$(mktemp -d "${TMPDIR:-/tmp}/check-machine-headroom-stubs.XXXXXX")"
trap 'rm -rf "$shared_dir"' EXIT

# write_shared_stub - writes $shared_dir/$1 with body $2.
write_shared_stub() {
  local name="$1" body="$2"
  {
    printf '#!%s\n' "$real_bash"
    printf '%s\n' "$body"
  } >"$shared_dir/$name"
  chmod +x "$shared_dir/$name"
}

# shellcheck disable=SC2016
write_shared_stub df '
IFS= read -r avail_kb <"${0%/*}/df.fixture"
printf "%s\n" "Filesystem 1024-blocks Used Available Capacity Mounted-on"
printf "%s\n" "/dev/disk1 1000000 500000 $avail_kb 50 /"'

# The sysctl stub's third fixture line, when present, is its
# vm.swapusage answer.
# shellcheck disable=SC2016
write_shared_stub sysctl '
{ IFS= read -r memsize; IFS= read -r pagesize; IFS= read -r swapusage; } <"${0%/*}/sysctl.fixture"
case "$2" in
  hw.memsize) [ -n "$memsize" ] && printf "%s\n" "$memsize" ;;
  hw.pagesize) printf "%s\n" "$pagesize" ;;
  vm.swapusage) [ -n "$swapusage" ] && printf "%s\n" "$swapusage" ;;
esac'

# shellcheck disable=SC2016
write_shared_stub vm_stat '
{ IFS= read -r free; IFS= read -r inactive; IFS= read -r spec; IFS= read -r purg; } <"${0%/*}/vm_stat.fixture"
echo "Mach Virtual Memory Statistics: (page size of 16384 bytes)"
echo "Pages free:                                   $free."
echo "Pages active:                                 1000."
echo "Pages inactive:                               $inactive."
echo "Pages speculative:                            $spec."
echo "Pages purgeable:                               $purg."
echo "Pages wired down:                             500."'

# The top stub prints top-cpu.fixture verbatim, the way
# `top -l 2 -n 0` prints its two samples.
#
# It records its arguments to top.args only when a top.record
# marker exists, so a test that snapshots the fixture tree sees
# no stub write.
# shellcheck disable=SC2016
write_shared_stub top '
d="${0%/*}"
[ -f "$d/top.record" ] && printf "%s\n" "$*" >"$d/top.args"
f="$d/top-cpu.fixture"
case "$*" in *cmprs*) f="$d/top-cmprs.fixture" ;; esac
[ -f "$f" ] || exit 1
while IFS= read -r line; do printf "%s\n" "$line"; done <"$f"'

# The ps stub prints ps.fixture verbatim, standing in for
# `ps -A -o pid=,pcpu=,rss=,comm=`.
IFS= read -r -d '' ps_stub_body <<'EOF'
while IFS= read -r line; do printf "%s\n" "$line"; done <"${0%/*}/ps.fixture"
EOF
write_shared_stub ps "$ps_stub_body"

# The sleep stub never sleeps. It appends each requested length
# to sleep.log.
#
# When after-sleep-<n>.dst exists for this n-th call, it copies
# after-sleep-<n>.src over the path .dst names - how a fixture
# changes "while the script waits".
# shellcheck disable=SC2016
write_shared_stub sleep '
d="${0%/*}"
printf "%s\n" "$1" >>"$d/sleep.log"
n=0
while IFS= read -r _; do n=$((n + 1)); done <"$d/sleep.log"
[ -f "$d/after-sleep-$n.dst" ] || exit 0
IFS= read -r dst <"$d/after-sleep-$n.dst"
while IFS= read -r line; do printf "%s\n" "$line"; done <"$d/after-sleep-$n.src" >"$dst"'

# The date stub's clock starts at 12:30:00 (epoch 45000) and
# moves on by every length in sleep.log, so --wait's wall-clock
# lines are fixed.
#
# It answers `+%s` with that clock and formats `-d @N` (GNU)
# or `-r N` (BSD) as HH:MM:SS; a date.bsd marker makes `-d`
# fail, the way BSD date does.
IFS= read -r -d '' date_stub_body <<'EOF'
d="${0%/*}"
[ -f "$d/date.bsd" ] && [ "$1" = "-d" ] && exit 1
now=45000
if [ -f "$d/sleep.log" ]; then
  while IFS= read -r s; do now=$((now + s)); done <"$d/sleep.log"
fi
case "$1" in
  +%s) printf "%s\n" "$now"; exit 0 ;;
  -d) t="${2#@}" ;;
  -r) t="$2" ;;
  *) exit 1 ;;
esac
printf "%02d:%02d:%02d\n" $((t % 86400 / 3600)) $((t % 3600 / 60)) $((t % 60))
EOF
write_shared_stub date "$date_stub_body"

warm_dir="$(mktemp -d "${TMPDIR:-/tmp}/check-machine-headroom-warm.XXXXXX")"
printf '1\n' >"$warm_dir/df.fixture"
printf '1\n1\n' >"$warm_dir/sysctl.fixture"
printf '1\n1\n1\n1\n' >"$warm_dir/vm_stat.fixture"
printf '1 1 1 x\n' >"$warm_dir/ps.fixture"
for stub in df sysctl vm_stat top sleep ps date; do
  ln -sf "$shared_dir/$stub" "$warm_dir/$stub"
  env -i "$warm_dir/$stub" -n hw.pagesize >/dev/null 2>&1
done
rm -rf "$warm_dir"

# link_shared_stub - links $1/$2 to the warmed shared
# stub named $2.
link_shared_stub() {
  mkdir -p "$1"
  ln -sf "$shared_dir/$2" "$1/$2"
}

# write_fake_df - a fake `df` printing a fixed Available (KB)
# column, so every test's disk_free_mb is deterministic and no
# fixture ever reads the real filesystem's free space.
write_fake_df() {
  local bindir="$1" avail_kb="$2"
  link_shared_stub "$bindir" df
  printf '%s\n' "$avail_kb" >"$bindir/df.fixture"
}

# write_fake_sysctl - a fake `sysctl` answering `-n hw.memsize`
# (bytes; "" answers nothing) and `-n hw.pagesize`.
write_fake_sysctl() {
  local bindir="$1" memsize="$2" pagesize="$3"
  link_shared_stub "$bindir" sysctl
  printf '%s\n%s\n' "$memsize" "$pagesize" >"$bindir/sysctl.fixture"
}

# write_fake_vm_stat - a fake `vm_stat` reporting the four
# page counts the script sums, each with the real tool's
# trailing period so the fixture also proves that period gets
# stripped correctly.
write_fake_vm_stat() {
  local bindir="$1" free="$2" inactive="$3" spec="$4" purg="$5"
  link_shared_stub "$bindir" vm_stat
  printf '%s\n%s\n%s\n%s\n' "$free" "$inactive" "$spec" "$purg" >"$bindir/vm_stat.fixture"
}

# write_fake_top_cpu - a fake `top -l 2 -n 0` whose two
# "CPU usage:" lines report $first_idle then $last_idle percent
# idle, so a test can tell which sample the script read.
write_fake_top_cpu() {
  local bindir="$1" first_idle="$2" last_idle="$3"
  link_shared_stub "$bindir" top
  {
    printf 'Processes: 612 total, 3 running, 609 sleeping, 3121 threads\n'
    printf 'CPU usage: 3.10%% user, 2.20%% sys, %s%% idle\n' "$first_idle"
    printf 'PhysMem: 15G used (2900M wired), 600M unused.\n'
    printf 'Processes: 612 total, 5 running, 607 sleeping, 3125 threads\n'
    printf 'CPU usage: 52.17%% user, 25.66%% sys, %s%% idle\n' "$last_idle"
    printf 'PhysMem: 15G used (2900M wired), 590M unused.\n'
  } >"$bindir/top-cpu.fixture"
}

# write_fake_sleep - links the recording `sleep` stub, and makes
# its first call replace $proc_root/stat with $after_cpu_line,
# the reading the script takes after its CPU sample window.
write_fake_sleep() {
  local bindir="$1" proc_root="$2" after_cpu_line="$3"
  link_shared_stub "$bindir" sleep
  printf '%s\n' "$proc_root/stat" >"$bindir/after-sleep-1.dst"
  printf '%s\ncpu0 1 2 3 4 5 6 7 8 0 0\n' "$after_cpu_line" >"$bindir/after-sleep-1.src"
}

# linux_fixture - a scratch /proc and bin/ pair for the Linux
# path: stat goes from $before to $after across the sample
# sleep, meminfo holds the two kB values, df reports $disk_kb.
# Echoes "<proc_root> <bindir>".
linux_fixture() {
  local before="$1" after="$2" mem_total_kb="$3" mem_avail_kb="$4" disk_kb="$5" proc bin
  proc="$(scratch_dir)"
  bin="$(scratch_dir)"
  build_linux_proc_root "$proc" "$before" "$mem_total_kb" "$mem_avail_kb"
  add_real_tool "$bin" awk
  add_real_tool "$bin" grep
  write_fake_sleep "$bin" "$proc" "$after"
  write_fake_df "$bin" "$disk_kb"
  printf '%s %s\n' "$proc" "$bin"
}

# macos_fixture - a scratch empty /proc and bin/ pair for the
# macOS path. Echoes "<proc_root> <bindir>".
#
# top's last sample reports $last_idle % idle (its first reports
# 94.70), sysctl reports $memsize bytes of RAM and a 16384-byte
# page, vm_stat the four reclaimable page counts, df $disk_kb.
macos_fixture() {
  local last_idle="$1" memsize="$2" free="$3" inactive="$4" spec="$5" purg="$6" disk_kb="$7" proc bin
  proc="$(empty_proc_root)"
  bin="$(scratch_dir)"
  add_real_tool "$bin" awk
  add_real_tool "$bin" grep
  write_fake_top_cpu "$bin" "94.70" "$last_idle"
  write_fake_sysctl "$bin" "$memsize" "16384"
  write_fake_vm_stat "$bin" "$free" "$inactive" "$spec" "$purg"
  write_fake_df "$bin" "$disk_kb"
  printf '%s %s\n' "$proc" "$bin"
}

# run_headroom - runs the script under test with a fully curated
# environment (env -i, so no host env var or PATH entry leaks
# in), $2 as PATH, and $1 as HEADROOM_PROC_ROOT.
#
# Trailing args are extra `VAR=value` env assignments (e.g.
# threshold overrides). Echoes "<stdout>|<exit status>"; stderr
# is dropped.
run_headroom() {
  local proc_root="$1" bindir="$2"
  shift 2
  local out status
  out="$(env -i PATH="$bindir" HEADROOM_PROC_ROOT="$proc_root" "$@" "$real_bash" "$SCRIPT_UNDER_TEST" 2>/dev/null)"
  status=$?
  printf '%s|%s' "$out" "$status"
}

# run_headroom_stderr - run_headroom's twin that echoes only
# the script's stderr, the human-readable block.
run_headroom_stderr() {
  local proc_root="$1" bindir="$2"
  shift 2
  { env -i PATH="$bindir" HEADROOM_PROC_ROOT="$proc_root" "$@" "$real_bash" "$SCRIPT_UNDER_TEST" >/dev/null; } 2>&1
}

# write_fake_ps - links the ps stub and gives it four
# processes: one idle-ish, node, a name with spaces under a
# path, and mds_stores holding the most RAM.
write_fake_ps() {
  local bindir="$1"
  link_shared_stub "$bindir" ps
  {
    printf '  101  12.0  204800 /usr/bin/idle-ish\n'
    printf '  202 109.0 1048576 /usr/local/bin/node\n'
    printf '  303  86.4   51200 /System/Library/X Y.app/Contents/MacOS/Xprotect Service\n'
    printf '  404  48.5 4194304 mds_stores\n'
  } >"$bindir/ps.fixture"
}

# write_fake_proc_swap - per-process status files: java swaps
# 2048 MB, node 512 MB, mds_stores none, and a kernel thread
# has no VmSwap line at all.
write_fake_proc_swap() {
  local proc="$1"
  mkdir -p "$proc/505" "$proc/202" "$proc/404" "$proc/2"
  printf 'Name:\tjava\nVmSwap:\t 2097152 kB\n' >"$proc/505/status"
  printf 'Name:\tnode\nVmSwap:\t  524288 kB\n' >"$proc/202/status"
  printf 'Name:\tmds_stores\nVmSwap:\t       0 kB\n' >"$proc/404/status"
  printf 'Name:\tkthreadd\n' >"$proc/2/status"
}

# stat_mtime - GNU stat first, falling back to BSD stat -
# same two-flavour fallback as statusline-tier.sh's
# stat_mtime_epoch.
stat_mtime() {
  stat -c '%Y' "$1" 2>/dev/null || stat -f '%m' "$1" 2>/dev/null
}

# snapshot_tree - "<path> <mtime>" per file under $1, sorted,
# so two snapshots can be diffed to prove a directory tree was
# not written to.
snapshot_tree() {
  local dir="$1" f
  find "$dir" -type f 2>/dev/null | sort | while IFS= read -r f; do
    printf '%s %s\n' "$f" "$(stat_mtime "$f")"
  done
}

# CPU fixtures. Each "after" line adds per-field deltas to
# CPU_BEFORE; the idle+iowait share of the total delta
# (user..steal) is the CPU free percentage.
CPU_BEFORE='cpu  1000 20 1000 8000 50 10 5 0 0 0'

# +421 user, +288 sys, +650 idle, +37 iowait, +3 irq,
# +2 softirq: 687/1401 = 49.0% free.
CPU_AFTER_AMPLE='cpu  1421 20 1288 8650 87 13 7 0 0 0'

# +900 user, +361 sys, +50 idle, +8 iowait: 58/1319 = 4.4% free.
CPU_AFTER_BUSY='cpu  1900 20 1361 8050 58 10 5 0 0 0'

# +500 user, +340 sys, +160 idle: 160/1000 = 16.0% free.
CPU_AFTER_AT_FLOOR='cpu  1500 20 1340 8160 50 10 5 0 0 0'

# Memory and disk fixtures, in kB. MemTotal is 16000 MB; ample
# available is 6000 MB (37.5%), low is 1920 MB (12.0%).
MEM_TOTAL_KB=16384000
MEM_AVAIL_AMPLE_KB=6144000
MEM_AVAIL_LOW_KB=1966080
DISK_AMPLE_KB=20971520
DISK_LOW_KB=1048576

it_should_go_when_linux_cpu_memory_and_disk_are_all_ample() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  assert_eq \
    "CheckMachineHeadroom > linux > should GO when sampled CPU, available RAM and free disk are all above their floors" \
    "HEADROOM=GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120|0" \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_no_go_when_linux_cpu_alone_has_less_than_the_free_floor() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_BUSY" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  assert_eq \
    "CheckMachineHeadroom > linux > should NO-GO citing CPU when only the sampled CPU free share is below 16%" \
    'HEADROOM=NO-GO cpu_busy_pct=95.6 cpu_free_pct=4.4 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120 reason="CPU 4.4% free, need >= 16%"|1' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_no_go_when_linux_ram_alone_has_less_than_the_free_floor() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_LOW_KB" "$DISK_AMPLE_KB")"
  assert_eq \
    "CheckMachineHeadroom > linux > should NO-GO citing RAM when only MemAvailable is below 16% of MemTotal" \
    'HEADROOM=NO-GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=1920 mem_free_pct=12.0 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120 reason="RAM 12.0% free, need >= 16%"|1' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_no_go_when_linux_free_disk_alone_is_below_floor() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_LOW_KB")"
  assert_eq \
    "CheckMachineHeadroom > linux > should NO-GO citing disk when only free disk is below 5120 MB" \
    'HEADROOM=NO-GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=1024 min_disk_mb=5120 reason="disk 1024 MB free, need >= 5120 MB"|1' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_name_every_failing_gate_when_cpu_ram_and_disk_fail_together() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_BUSY" "$MEM_TOTAL_KB" "$MEM_AVAIL_LOW_KB" "$DISK_LOW_KB")"
  assert_eq \
    "CheckMachineHeadroom > linux > should join every failing gate's reason with '; ' when CPU, RAM and disk all fail" \
    'HEADROOM=NO-GO cpu_busy_pct=95.6 cpu_free_pct=4.4 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=1920 mem_free_pct=12.0 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=1024 min_disk_mb=5120 reason="CPU 4.4% free, need >= 16%; RAM 12.0% free, need >= 16%; disk 1024 MB free, need >= 5120 MB"|1' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_sample_linux_cpu_over_the_configured_number_of_seconds() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  run_headroom "$proc" "$bin" HEADROOM_CPU_SAMPLE_SECONDS=3 >/dev/null
  assert_eq \
    "CheckMachineHeadroom > linux > should wait HEADROOM_CPU_SAMPLE_SECONDS between the two /proc/stat reads" \
    "3" \
    "$(while IFS= read -r line; do printf '%s' "$line"; done <"$bin/sleep.log")"
  rm -rf "$proc" "$bin"
}

it_should_be_unknown_when_linux_meminfo_has_no_mem_available_line() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "" "$DISK_AMPLE_KB")"
  assert_eq \
    "CheckMachineHeadroom > linux > should be UNKNOWN, never fall back to MemFree, when meminfo has no MemAvailable line" \
    'HEADROOM=UNKNOWN reason="MemTotal or MemAvailable not found in /proc/meminfo"|2' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_be_unknown_when_linux_cpu_counters_do_not_advance_over_the_sample() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_BEFORE" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  assert_eq \
    "CheckMachineHeadroom > linux > should be UNKNOWN, not divide by zero, when /proc/stat reads the same before and after the sample" \
    'HEADROOM=UNKNOWN reason="cpu counters in /proc/stat did not advance over the sample; cannot compute CPU usage"|2' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_be_unknown_not_crash_when_linux_stat_cpu_line_is_non_numeric() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture 'cpu  abc 20 1000 8000 50 10 5 0 0 0' "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  assert_eq \
    "CheckMachineHeadroom > malformed input > should be UNKNOWN, not crash, when the /proc/stat cpu line holds a non-numeric counter" \
    'HEADROOM=UNKNOWN reason="malformed /proc/stat: cannot parse the cpu line"|2' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_go_when_macos_cpu_memory_and_disk_are_all_ample() {
  local proc bin
  read -r proc bin <<<"$(macos_fixture "62.37" "17179869184" "300000" "50000" "20000" "14000" "104857600")"
  assert_eq \
    "CheckMachineHeadroom > macos > should GO when top's sampled idle, reclaimable pages and free disk are all above their floors" \
    "HEADROOM=GO cpu_busy_pct=37.6 cpu_free_pct=62.4 min_cpu_free_pct=16 mem_total_mb=16384 mem_avail_mb=6000 mem_free_pct=36.6 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=102400 min_disk_mb=5120|0" \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_no_go_on_macos_from_tops_last_sample_even_when_the_first_reads_idle() {
  local proc bin
  read -r proc bin <<<"$(macos_fixture "4.40" "17179869184" "300000" "50000" "20000" "14000" "104857600")"
  assert_eq \
    "CheckMachineHeadroom > macos > should NO-GO on CPU from top's last CPU usage line even when its first line reads 94.7% idle" \
    'HEADROOM=NO-GO cpu_busy_pct=95.6 cpu_free_pct=4.4 min_cpu_free_pct=16 mem_total_mb=16384 mem_avail_mb=6000 mem_free_pct=36.6 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=102400 min_disk_mb=5120 reason="CPU 4.4% free, need >= 16%"|1' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_sample_macos_cpu_over_the_configured_number_of_seconds() {
  local proc bin
  read -r proc bin <<<"$(macos_fixture "62.37" "17179869184" "300000" "50000" "20000" "14000" "104857600")"
  : >"$bin/top.record"
  run_headroom "$proc" "$bin" HEADROOM_CPU_SAMPLE_SECONDS=3 >/dev/null
  assert_eq \
    "CheckMachineHeadroom > macos > should ask top for two samples HEADROOM_CPU_SAMPLE_SECONDS apart" \
    "-l 2 -n 0 -s 3" \
    "$(IFS= read -r line <"$bin/top.args"; printf '%s' "$line")"
  rm -rf "$proc" "$bin"
}

it_should_no_go_when_macos_vm_stat_reports_few_reclaimable_pages() {
  local proc bin
  read -r proc bin <<<"$(macos_fixture "62.37" "17179869184" "1000" "200" "50" "30" "104857600")"
  assert_eq \
    "CheckMachineHeadroom > macos > should NO-GO on RAM when vm_stat reports few free/inactive/speculative/purgeable pages" \
    'HEADROOM=NO-GO cpu_busy_pct=37.6 cpu_free_pct=62.4 min_cpu_free_pct=16 mem_total_mb=16384 mem_avail_mb=20 mem_free_pct=0.1 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=102400 min_disk_mb=5120 reason="RAM 0.1% free, need >= 16%"|1' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_be_unknown_when_macos_sysctl_is_present_but_vm_stat_is_absent() {
  local proc bin
  read -r proc bin <<<"$(macos_fixture "62.37" "17179869184" "300000" "50000" "20000" "14000" "104857600")"
  rm -f "$bin/vm_stat"
  assert_eq \
    "CheckMachineHeadroom > macos > should be UNKNOWN when sysctl is present but vm_stat is absent from PATH" \
    'HEADROOM=UNKNOWN reason="vm_stat unavailable or unparseable; cannot determine available memory"|2' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_be_unknown_when_macos_sysctl_reports_no_total_memory() {
  local proc bin
  read -r proc bin <<<"$(macos_fixture "62.37" "" "300000" "50000" "20000" "14000" "104857600")"
  assert_eq \
    "CheckMachineHeadroom > macos > should be UNKNOWN when sysctl hw.memsize prints nothing" \
    'HEADROOM=UNKNOWN reason="cannot read total memory from sysctl hw.memsize"|2' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_be_unknown_when_macos_top_prints_no_cpu_usage_line() {
  local proc bin
  read -r proc bin <<<"$(macos_fixture "62.37" "17179869184" "300000" "50000" "20000" "14000" "104857600")"
  rm -f "$bin/top-cpu.fixture"
  assert_eq \
    "CheckMachineHeadroom > macos > should be UNKNOWN, not crash, when top fails and prints no CPU usage line" \
    'HEADROOM=UNKNOWN reason="top printed no parseable CPU usage line; cannot measure CPU"|2' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_be_unknown_when_neither_proc_stat_nor_sysctl_is_available() {
  local proc bin
  proc="$(empty_proc_root)"
  bin="$(scratch_dir)"
  add_real_tool "$bin" awk
  add_real_tool "$bin" grep
  write_fake_df "$bin" "$DISK_AMPLE_KB"

  assert_eq \
    "CheckMachineHeadroom > unrecognized platform > should be UNKNOWN naming both sources when neither /proc/stat nor sysctl is available" \
    'HEADROOM=UNKNOWN reason="neither /proc/stat nor sysctl found; cannot measure CPU or memory"|2' \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_flip_to_go_when_min_free_cpu_pct_is_lowered_below_the_fixtures_cpu() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_BUSY" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  assert_eq \
    "CheckMachineHeadroom > overrides > should flip a default-failing CPU free floor to GO when HEADROOM_MIN_FREE_CPU_PCT is lowered below it" \
    "HEADROOM=GO cpu_busy_pct=95.6 cpu_free_pct=4.4 min_cpu_free_pct=4 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120|0" \
    "$(run_headroom "$proc" "$bin" HEADROOM_MIN_FREE_CPU_PCT=4)"
  rm -rf "$proc" "$bin"
}

it_should_flip_to_go_when_min_free_mem_pct_is_lowered_below_the_fixtures_memory() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_LOW_KB" "$DISK_AMPLE_KB")"
  assert_eq \
    "CheckMachineHeadroom > overrides > should flip a default-failing RAM free floor to GO when HEADROOM_MIN_FREE_MEM_PCT is lowered below it" \
    "HEADROOM=GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=1920 mem_free_pct=12.0 min_mem_free_pct=10 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120|0" \
    "$(run_headroom "$proc" "$bin" HEADROOM_MIN_FREE_MEM_PCT=10)"
  rm -rf "$proc" "$bin"
}

it_should_flip_to_go_when_min_free_disk_mb_is_overridden_below_the_fixtures_disk() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_LOW_KB")"
  assert_eq \
    "CheckMachineHeadroom > overrides > should flip a default-failing free-disk floor to GO when HEADROOM_MIN_FREE_DISK_MB is lowered below it" \
    "HEADROOM=GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=1024 min_disk_mb=512|0" \
    "$(run_headroom "$proc" "$bin" HEADROOM_MIN_FREE_DISK_MB=512)"
  rm -rf "$proc" "$bin"
}

it_should_go_when_cpu_ram_and_disk_round_to_exactly_their_floors() {
  local proc bin

  # RAM: 2559 of 16000 MB is 15.99%, shown as 16.0 - the gate
  # compares the printed one-decimal value, so it passes.
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AT_FLOOR" "$MEM_TOTAL_KB" "2620416" "5242880")"
  assert_eq \
    "CheckMachineHeadroom > boundary > should GO when CPU and RAM free round to exactly 16.0% and free disk is exactly 5120 MB" \
    "HEADROOM=GO cpu_busy_pct=84.0 cpu_free_pct=16.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=2559 mem_free_pct=16.0 min_mem_free_pct=16 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=5120 min_disk_mb=5120|0" \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

# Swap fixtures: 11264 MB of swap with 908 MB free, so 10356 MB
# (91.9%) used.
SWAP_TOTAL_KB=11534336
SWAP_FREE_KB=929792
MACOS_SWAPUSAGE='total = 11264.00M  used = 10356.44M  free = 907.56M  (encrypted)'

it_should_report_linux_swap_use_and_still_go_when_swap_is_nearly_full() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  printf 'SwapTotal:      %s kB\nSwapFree:       %s kB\n' "$SWAP_TOTAL_KB" "$SWAP_FREE_KB" >>"$proc/meminfo"
  assert_eq \
    "CheckMachineHeadroom > swap > should report SwapTotal/SwapFree use on Linux and still GO, since swap never gates" \
    "HEADROOM=GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_free_pct=16 swap_total_mb=11264 swap_used_mb=10356 swap_used_pct=91.9 disk_free_mb=20480 min_disk_mb=5120|0" \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_report_macos_swap_use_from_sysctl_vm_swapusage() {
  local proc bin
  read -r proc bin <<<"$(macos_fixture "62.37" "17179869184" "300000" "50000" "20000" "14000" "104857600")"
  printf '%s\n' "$MACOS_SWAPUSAGE" >>"$bin/sysctl.fixture"
  assert_eq \
    "CheckMachineHeadroom > swap > should report sysctl vm.swapusage total and used on macOS and still GO" \
    "HEADROOM=GO cpu_busy_pct=37.6 cpu_free_pct=62.4 min_cpu_free_pct=16 mem_total_mb=16384 mem_avail_mb=6000 mem_free_pct=36.6 min_mem_free_pct=16 swap_total_mb=11264 swap_used_mb=10356 swap_used_pct=91.9 disk_free_mb=102400 min_disk_mb=5120|0" \
    "$(run_headroom "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_print_a_readable_block_with_top_offenders_on_linux_no_go() {
  local proc bin expected
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_BUSY" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  printf 'SwapTotal:      %s kB\nSwapFree:       %s kB\n' "$SWAP_TOTAL_KB" "$SWAP_FREE_KB" >>"$proc/meminfo"
  write_fake_ps "$bin"
  write_fake_proc_swap "$proc"
  expected="$(
    printf 'CPU   95.6%% busy, 4.4%% free (need >= 16%% free) - NO-GO\n'
    printf '      top: node (pid 202) 109.0%%, Xprotect Service (pid 303) 86.4%%, mds_stores (pid 404) 48.5%%\n'
    printf 'RAM   10000 of 16000 MB used, 37.5%% free (need >= 16%% free) - GO\n'
    printf '      top: mds_stores (pid 404) 4096 MB, node (pid 202) 1024 MB, idle-ish (pid 101) 200 MB\n'
    printf 'Swap  10356 of 11264 MB used (91.9%%) - report only\n'
    printf '      top: java (pid 505) 2048 MB, node (pid 202) 512 MB\n'
    printf 'Disk  20480 MB free (need >= 5120 MB) - GO'
  )"
  assert_eq \
    "CheckMachineHeadroom > NO-GO block > should print each gate's reading and its top 3 processes to stderr on Linux" \
    "$expected" \
    "$(run_headroom_stderr "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

# macOS ranks RAM by top's MEM footprint, not ps RSS: on
# 2026-11-25 ps gave the Virtualization VM 450 MB RSS while
# top gave it 4105M MEM and 6532M compressed.
it_should_label_macos_swap_offenders_as_compressed_memory() {
  local proc bin expected
  read -r proc bin <<<"$(macos_fixture "4.40" "17179869184" "300000" "50000" "20000" "14000" "1048576")"
  printf '%s\n' "$MACOS_SWAPUSAGE" >>"$bin/sysctl.fixture"
  write_fake_ps "$bin"
  {
    printf 'Processes: 612 total, 3 running, 609 sleeping, 3121 threads\n'
    printf '\n'
    printf 'PID    COMMAND          MEM   CMPRS\n'
    printf '35404  com.apple.Virtua 4105M 6476M\n'
    printf '35313  Google Chrome He 409M+ 1715M\n'
    printf '36753  jumpcloud-agent  96M   2G\n'
    printf '202    node             743M  85M-\n'
  } >"$bin/top-cmprs.fixture"
  expected="$(
    printf 'CPU   95.6%% busy, 4.4%% free (need >= 16%% free) - NO-GO\n'
    printf '      top: node (pid 202) 109.0%%, Xprotect Service (pid 303) 86.4%%, mds_stores (pid 404) 48.5%%\n'
    printf 'RAM   10384 of 16384 MB used, 36.6%% free (need >= 16%% free) - GO\n'
    printf '      top by footprint: com.apple.Virtua (pid 35404) 4105 MB, node (pid 202) 743 MB, Google Chrome He (pid 35313) 409 MB\n'
    printf 'Swap  10356 of 11264 MB used (91.9%%) - report only\n'
    printf '      top compressed memory (macOS has no per-process swap): com.apple.Virtua (pid 35404) 6476 MB, jumpcloud-agent (pid 36753) 2048 MB, Google Chrome He (pid 35313) 1715 MB\n'
    printf 'Disk  1024 MB free (need >= 5120 MB) - NO-GO'
  )"
  assert_eq \
    "CheckMachineHeadroom > NO-GO block > should rank macOS RAM by top's footprint and swap by compressed memory, labelled so" \
    "$expected" \
    "$(run_headroom_stderr "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_say_unavailable_and_keep_the_verdict_when_ps_is_missing() {
  local proc bin err status
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_BUSY" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  err="$(run_headroom_stderr "$proc" "$bin")"
  status=$?
  assert_eq \
    "CheckMachineHeadroom > NO-GO block > should print 'top: unavailable' for CPU and RAM, and 'top: none' for swap, when ps is missing and no process swaps" \
    "$(printf '      top: unavailable\n      top: unavailable\n      top: none')|1" \
    "$(printf '%s\n' "$err" | grep 'top:')|$status"
  rm -rf "$proc" "$bin"
}

it_should_keep_stderr_empty_on_a_go_verdict() {
  local proc bin
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  write_fake_ps "$bin"
  assert_eq \
    "CheckMachineHeadroom > NO-GO block > should print nothing to stderr on GO" \
    "" \
    "$(run_headroom_stderr "$proc" "$bin")"
  rm -rf "$proc" "$bin"
}

# cpu_counters - a "cpu " line $1 busy samples and $2 ample
# samples past CPU_BEFORE: each busy step reads 4.4% free and
# each ample step 49.0% free, so --wait's re-checks see the
# counters advance.
cpu_counters() {
  local busy="$1" ample="$2"
  printf 'cpu  %s 20 %s %s %s %s %s 0 0 0\n' \
    $((1000 + 900 * busy + 421 * ample)) $((1000 + 361 * busy + 288 * ample)) \
    $((8000 + 50 * busy + 650 * ample)) $((50 + 8 * busy + 37 * ample)) \
    $((10 + 3 * ample)) $((5 + 2 * ample))
}

# after_sleep - makes the $2-th sleep replace $proc/stat with
# the counters line $3.
after_sleep() {
  local bin="$1" n="$2" line="$3" proc="$4"
  printf '%s\n' "$proc/stat" >"$bin/after-sleep-$n.dst"
  printf '%s\ncpu0 1 2 3 4 5 6 7 8 0 0\n' "$line" >"$bin/after-sleep-$n.src"
}

# run_wait - runs the script with the VAR=value assignments
# before "--" as env and the args after it; stdout lands in
# $bin/out, stderr in $bin/err, and the exit status is echoed.
run_wait() {
  local proc_root="$1" bindir="$2" envs=()
  shift 2
  while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do
    envs+=("$1")
    shift
  done
  shift
  env -i PATH="$bindir" HEADROOM_PROC_ROOT="$proc_root" ${envs[@]+"${envs[@]}"} \
    "$real_bash" "$SCRIPT_UNDER_TEST" "$@" >"$bindir/out" 2>"$bindir/err"
  echo $?
}

# sleep_log - sleep.log's lengths on one space-separated line.
sleep_log() {
  local line all=""
  while IFS= read -r line; do all="${all:+$all }$line"; done <"$1/sleep.log"
  printf '%s\n' "$all"
}

# wait_fixture - a Linux fixture whose CPU stays busy for
# $1 checks, then turns ample; RAM and disk stay ample, and
# the date stub is linked.
wait_fixture() {
  local busy_checks="$1" proc bin n=1 busy=1 ample=0 check
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_BUSY" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  link_shared_stub "$bin" date
  for check in 2 3 4 5 6 7 8; do
    n=$((n + 2))
    if [ "$check" -le "$busy_checks" ]; then busy=$((busy + 1)); else ample=$((ample + 1)); fi
    after_sleep "$bin" "$n" "$(cpu_counters "$busy" "$ample")" "$proc"
  done
  printf '%s %s\n' "$proc" "$bin"
}

it_should_wait_8s_then_back_off_with_jitter_until_go() {
  local proc bin status expected
  read -r proc bin <<<"$(wait_fixture 2)"
  status="$(run_wait "$proc" "$bin" HEADROOM_JITTER_FRACTION=0.5 -- --wait)"
  expected="$(
    printf 'headroom: attempt 1 NO-GO (CPU 4.4%% free, need >= 16%%) - waiting 8s, from 12:30:01 until 12:30:09 - waited 1s of 540s so far\n'
    printf 'headroom: attempt 2 NO-GO (CPU 4.4%% free, need >= 16%%) - waiting 12s, from 12:30:10 until 12:30:22 - waited 10s of 540s so far\n'
    printf 'headroom: GO on attempt 3 after 23s'
  )"
  assert_eq \
    "CheckMachineHeadroom > --wait > should wait 8s first, then half the doubled backoff plus its jittered half, and say GO when it comes" \
    "$expected|1 8 1 12 1|0|2" \
    "$(grep '^headroom:' "$bin/err")|$(sleep_log "$bin")|$status|$(grep -c '^CPU ' "$bin/err")"
  assert_eq \
    "CheckMachineHeadroom > --wait > should print only the final verdict line on stdout" \
    "HEADROOM=GO cpu_busy_pct=51.0 cpu_free_pct=49.0" \
    "$(cut -d' ' -f1-3 "$bin/out")"
  rm -rf "$proc" "$bin"
}

it_should_clip_waits_to_the_budget_and_give_up_when_it_is_spent() {
  local proc bin status expected
  read -r proc bin <<<"$(wait_fixture 9)"
  : >"$bin/date.bsd"
  status="$(run_wait "$proc" "$bin" HEADROOM_JITTER_FRACTION=0 -- --wait 20)"
  expected="$(
    printf 'headroom: attempt 1 NO-GO (CPU 4.4%% free, need >= 16%%) - waiting 8s, from 12:30:01 until 12:30:09 - waited 1s of 20s so far\n'
    printf 'headroom: attempt 2 NO-GO (CPU 4.4%% free, need >= 16%%) - waiting 8s, from 12:30:10 until 12:30:18 - waited 10s of 20s so far\n'
    printf 'headroom: attempt 3 NO-GO (CPU 4.4%% free, need >= 16%%) - waiting 1s, from 12:30:19 until 12:30:20 - waited 19s of 20s so far\n'
    printf 'headroom: still NO-GO after 21s and 4 attempts - giving up'
  )"
  assert_eq \
    "CheckMachineHeadroom > --wait > should clip the last wait to the budget left, give up once it is spent, and format times with BSD date -r" \
    "$expected|1 8 1 8 1 1 1|1|HEADROOM=NO-GO" \
    "$(grep '^headroom:' "$bin/err")|$(sleep_log "$bin")|$status|$(cut -d' ' -f1 "$bin/out")"
  rm -rf "$proc" "$bin"
}

it_should_exit_at_once_when_go_or_unknown_under_wait() {
  local proc bin go_status unknown_status
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  link_shared_stub "$bin" date
  go_status="$(run_wait "$proc" "$bin" -- --wait)"
  assert_eq \
    "CheckMachineHeadroom > --wait > should exit 0 with an empty stderr when the first check is GO" \
    "0||1" \
    "$go_status|$(<"$bin/err")|$(sleep_log "$bin")"
  rm -rf "$proc" "$bin"
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "" "$DISK_AMPLE_KB")"
  link_shared_stub "$bin" date
  unknown_status="$(run_wait "$proc" "$bin" -- --wait)"
  assert_eq \
    "CheckMachineHeadroom > --wait > should exit 2 at once on UNKNOWN, since waiting cannot fix an unmeasurable gate" \
    "2|1" \
    "$unknown_status|$(sleep_log "$bin")"
  rm -rf "$proc" "$bin"
}

it_should_reject_bad_arguments_and_bad_jitter_with_exit_2() {
  local proc bin usage got=""
  usage='HEADROOM=UNKNOWN reason="usage: check-machine-headroom.sh [--wait [MAX_SECONDS]]"'
  read -r proc bin <<<"$(wait_fixture 2)"
  got="$got$(run_wait "$proc" "$bin" -- --wait abc):$(<"$bin/out")"$'\n'
  got="$got$(run_wait "$proc" "$bin" -- --bogus):$(<"$bin/out")"$'\n'
  got="$got$(run_wait "$proc" "$bin" -- --wait 5 extra):$(<"$bin/out")"$'\n'
  got="$got$(run_wait "$proc" "$bin" HEADROOM_JITTER_FRACTION=1.5 -- --wait):$(<"$bin/out")"
  assert_eq \
    "CheckMachineHeadroom > --wait > should exit 2 with the usage for a bad argument, and name a jitter fraction outside 0..1" \
    "$(printf '2:%s\n2:%s\n2:%s\n2:%s' "$usage" "$usage" "$usage" 'HEADROOM=UNKNOWN reason="HEADROOM_JITTER_FRACTION must be a number from 0 to 1, got 1.5"')|no sleeps" \
    "$got|$([ -f "$bin/sleep.log" ] && echo slept || echo no sleeps)"
  rm -rf "$proc" "$bin"
}

it_should_be_unknown_under_wait_when_date_is_missing() {
  local proc bin status
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_BUSY" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  status="$(run_wait "$proc" "$bin" -- --wait)"
  assert_eq \
    "CheckMachineHeadroom > --wait > should exit 2 naming date when the clock cannot be read" \
    '2|HEADROOM=UNKNOWN reason="date +%s printed no epoch; cannot time the wait"' \
    "$status|$(<"$bin/out")"
  rm -rf "$proc" "$bin"
}

# The blocking sleep stub stands in for a real sleep: it writes
# its own pid to stub.pid, then blocks on a read from block.fifo
# until killed.
#
# Only --wait's pause calls it, because the macOS fixture
# samples CPU through top, never through sleep.
IFS= read -r -d '' sleep_blocking_body <<'EOF'
d="${0%/*}"
printf "%s\n" "$$" >"$d/stub.pid"
read -r _ <"$d/block.fifo"
EOF
write_shared_stub sleep-blocking "$sleep_blocking_body"

# pid_is_gone - polls up to ~3s for pid $1 to stop existing.
pid_is_gone() {
  local tries=0
  while kill -0 "$1" 2>/dev/null; do
    tries=$((tries + 1))
    [ "$tries" -gt 30 ] && return 1
    sleep 0.1
  done
  return 0
}

it_should_not_leave_its_sleep_running_when_term_ends_a_waiting_gate() {
  local proc bin pid stub_pid="" tries=0 status stub_state
  read -r proc bin <<<"$(macos_fixture "4.40" "17179869184" "300000" "50000" "20000" "14000" "104857600")"
  link_shared_stub "$bin" date
  ln -sf "$shared_dir/sleep-blocking" "$bin/sleep"
  mkfifo "$bin/block.fifo"
  env -i PATH="$bin" HEADROOM_PROC_ROOT="$proc" "$real_bash" "$SCRIPT_UNDER_TEST" --wait >"$bin/out" 2>"$bin/err" &
  pid=$!
  while [ ! -s "$bin/stub.pid" ] && [ "$tries" -lt 100 ]; do
    tries=$((tries + 1))
    sleep 0.1
  done
  [ -s "$bin/stub.pid" ] && IFS= read -r stub_pid <"$bin/stub.pid"
  kill -TERM "$pid" 2>/dev/null
  wait "$pid"
  status=$?
  if [ -n "$stub_pid" ] && pid_is_gone "$stub_pid"; then stub_state=gone; else stub_state="alive (pid '$stub_pid')"; fi
  [ -n "$stub_pid" ] && kill -KILL "$stub_pid" 2>/dev/null
  assert_eq \
    "CheckMachineHeadroom > --wait > should kill the sleep it is waiting on and exit 143 when TERM arrives during the wait" \
    "gone|143" \
    "$stub_state|$status"
  rm -rf "$proc" "$bin"
}

it_should_print_exactly_one_stdout_line_for_a_go_verdict() {
  local proc bin out
  read -r proc bin <<<"$(linux_fixture "$CPU_BEFORE" "$CPU_AFTER_AMPLE" "$MEM_TOTAL_KB" "$MEM_AVAIL_AMPLE_KB" "$DISK_AMPLE_KB")"
  out="$(run_headroom "$proc" "$bin")"
  assert_eq \
    "CheckMachineHeadroom > output shape > should print exactly one stdout line, starting HEADROOM=GO, on a GO verdict" \
    "1 HEADROOM=GO|0" \
    "$(printf '%s\n' "${out%|*}" | wc -l | tr -d ' ') ${out%% *}|${out##*|}"
  rm -rf "$proc" "$bin"
}

it_should_mutate_nothing_when_run_twice_against_the_same_fixtures() {
  local proc bin before after
  read -r proc bin <<<"$(macos_fixture "62.37" "17179869184" "300000" "50000" "20000" "14000" "104857600")"
  run_headroom "$proc" "$bin" >/dev/null
  before="$(snapshot_tree "$proc"; snapshot_tree "$bin")"
  run_headroom "$proc" "$bin" >/dev/null
  run_headroom "$proc" "$bin" >/dev/null
  after="$(snapshot_tree "$proc"; snapshot_tree "$bin")"

  assert_eq \
    "CheckMachineHeadroom > no caching > should leave the fixture directories' contents and mtimes unchanged after repeated runs" \
    "$before" "$after"
  rm -rf "$proc" "$bin"
}

it_should_go_when_linux_cpu_memory_and_disk_are_all_ample
it_should_no_go_when_linux_cpu_alone_has_less_than_the_free_floor
it_should_no_go_when_linux_ram_alone_has_less_than_the_free_floor
it_should_no_go_when_linux_free_disk_alone_is_below_floor
it_should_name_every_failing_gate_when_cpu_ram_and_disk_fail_together
it_should_sample_linux_cpu_over_the_configured_number_of_seconds
it_should_be_unknown_when_linux_meminfo_has_no_mem_available_line
it_should_be_unknown_when_linux_cpu_counters_do_not_advance_over_the_sample
it_should_be_unknown_not_crash_when_linux_stat_cpu_line_is_non_numeric
it_should_go_when_macos_cpu_memory_and_disk_are_all_ample
it_should_no_go_on_macos_from_tops_last_sample_even_when_the_first_reads_idle
it_should_sample_macos_cpu_over_the_configured_number_of_seconds
it_should_no_go_when_macos_vm_stat_reports_few_reclaimable_pages
it_should_be_unknown_when_macos_sysctl_is_present_but_vm_stat_is_absent
it_should_be_unknown_when_macos_sysctl_reports_no_total_memory
it_should_be_unknown_when_macos_top_prints_no_cpu_usage_line
it_should_be_unknown_when_neither_proc_stat_nor_sysctl_is_available
it_should_flip_to_go_when_min_free_cpu_pct_is_lowered_below_the_fixtures_cpu
it_should_flip_to_go_when_min_free_mem_pct_is_lowered_below_the_fixtures_memory
it_should_flip_to_go_when_min_free_disk_mb_is_overridden_below_the_fixtures_disk
it_should_go_when_cpu_ram_and_disk_round_to_exactly_their_floors
it_should_report_linux_swap_use_and_still_go_when_swap_is_nearly_full
it_should_report_macos_swap_use_from_sysctl_vm_swapusage
it_should_print_a_readable_block_with_top_offenders_on_linux_no_go
it_should_label_macos_swap_offenders_as_compressed_memory
it_should_say_unavailable_and_keep_the_verdict_when_ps_is_missing
it_should_keep_stderr_empty_on_a_go_verdict
it_should_wait_8s_then_back_off_with_jitter_until_go
it_should_clip_waits_to_the_budget_and_give_up_when_it_is_spent
it_should_exit_at_once_when_go_or_unknown_under_wait
it_should_reject_bad_arguments_and_bad_jitter_with_exit_2
it_should_be_unknown_under_wait_when_date_is_missing
it_should_not_leave_its_sleep_running_when_term_ends_a_waiting_gate
it_should_print_exactly_one_stdout_line_for_a_go_verdict
it_should_mutate_nothing_when_run_twice_against_the_same_fixtures

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]
