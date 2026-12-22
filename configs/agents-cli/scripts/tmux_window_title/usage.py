"""The --help text of tmux-window-title."""

HELP_TEXT = """tmux-window-title - Set the current tmux window's title to a
given string.

Claude Code calls this to label the window with a brief title
of the current work, so the user can find the right window at
a glance.

It overwrites the title outright -- no prefixes, no stacking
(that policy lives with the caller, not here) -- except that
before the first main compaction only ONE title is allowed
(see First-title gate below).

Usage:
  tmux-window-title.py <title>       # set the base title
  tmux-window-title.py --help

  Counter bumps, one per kind of compaction:
    --bump-subagent-counter   # +1 subagent compaction
    --bump-counter            # +1 main-session compaction
    --reset-counter           # reset title state

  Window ownership (see Ownership below):
    --claim-owner             # claim if free; 0 = we own it
    --is-owner                # 0 = this pane owns the window
    --release-owner           # SessionEnd: free it on exit

Compaction counter:
  The title carries an optional trailing counter -- how many
  context compactions this Claude session has survived.

  It gives the user at-a-glance visibility into how churned a
  session's context is.

  It has two halves, because the two kinds of compaction do
  not mean the same thing. "auth-fix[3]" is three MAIN-session
  compactions, the ones that erase this window's own
  conversation.

  "auth-fix[3+9]" adds nine subagent compactions -- churn the
  session delegated away rather than absorbed, which says its
  subagents are running hot while its own context is not.

  A zero subagent half renders as nothing at all: a session
  whose subagents never compacted reads "[3]", never "[3+0]".
  The "+" costs two of the 16-char tail room (see Root anchor
  below), so it appears only once it carries information.

  The reference for the count is the pane option
  @claude_last_title, the name this script itself wrote last.

  The live window name is read only when that option is unset
  (a window opened before rollout) or differs from it, which
  means the user renamed the window by hand.

  A hand rename is taken whole as the new label, and becomes
  the root (folded and capped like any root) at the next main
  compaction.

  Claude Code bumps on SessionStart `compact`. Codex bumps
  on PostCompact. Both reset on startup, clear, resume or
  fork.

  --reset-counter records the session id from piped
  SessionStart JSON, /clear included. It also works without
  input and never waits for a terminal.

  It drops the root and the first-title flag, so the next
  session titles itself afresh.

  A live counter is shed with the root, keeping the compact
  focus.

  Nothing restores the pre-Claude window name on /clear or on
  exit: the title stays until the user renames the window.

  A first "/" segment starting with "." is the user's own
  root and is kept instead: a tmux-resurrect window has no
  pane options, so its name is that root's only record.

  Setting a base title PRESERVES an existing counter.

  Leading dots in a title Claude passes are stripped: a dotted
  label is always the user's own deliberate name, so Claude
  never writes one.

  When a main compaction freezes no root (the window still
  shows its pre-Claude name), --bump-counter prints a note on
  stdout telling Claude to pass the session goal first; that
  title then becomes the root.

First-title gate:
  Before the first main compaction a session gets ONE title.
  The pane option @claude_first_title_used records that it was
  spent.

  A second title is refused: the window stays as it is, the
  script exits 0, and a note on stderr says the refusal is
  expected and not to retry. Exit 0 keeps the caller from
  reading it as a failure.

  A live window name starting with "." is the user's
  protection marker: a title before the first main compaction
  is refused the same way (exit 0, stderr note).

  The flag stays unspent, so the first title still sets once
  the user drops the dot.

Root anchor:
  The title the user learned to recognize is the one the
  window carried BEFORE its first compaction.

  Left alone, Claude's later re-titles replace it outright and
  the window stops being identifiable mid-session.

  So the first --bump-counter freezes the then-current base
  as the session's ROOT, in the pane option
  @claude_root_title.

  Every later title renders as "<root>/<compact-focus>[N]"
  -- the anchor the user scans for, plus where the work has
  actually moved.

  The compact-focus half always renders the label as-is, even
  when it repeats a word the root already carries -- there is
  no dedup/aggregation.

  A rooted title renders bare (root only, no "/") only when
  the label is IDENTICAL to the root, or when nothing has been
  set post-root yet.

  Root and tail each get their OWN fixed 16-char room, 32
  total: MAX_LEN_PLAIN for the root (deliberately equal to the
  pre-compaction cap) and TAIL_ROOM for the tail segment.

  The tail room is shared by the leading "/", the label, and
  the "[N]" counter. The counter is always rendered whole --
  only the label gives up width as the counter widens (see
  render_title).

  A counter wider than 16 chars steals from the ROOT side too,
  one char for one char past that point (head_room = 16 -
  max(0, W-16), where W is the counter's own width including
  its brackets).

  Clamped at 0, so a counter wider than 32 chars leaves the
  root empty and renders alone.

  The tail's own room never grows to reclaim a short root's
  unused space: it stays fixed at max(0, TAIL_ROOM - W)
  regardless of how little of the root's 16 chars a short root
  actually uses.

  If the tail's label room ever drops below 2 chars (not even
  room for the "/" plus one label char), the field is dropped
  entirely rather than rendering a dangling "/[N]".

  The root is stored in tmux, not left to Claude's memory,
  precisely because compaction is what erases the first turn:
  after it, Claude no longer knows what the original title was
  and cannot preserve it by judgment alone.

  It is immutable for the life of the session -- only
  --reset-counter (every non-`compact` source) drops it,
  letting the next session set its own.

  A pane that Claude never titled grows no root, so the window
  keeps the plain behavior instead of anchoring to the user's
  shell name.

Ownership:
  The window name belongs to the WINDOW, but all this
  script's state (counter, root, last title) belongs to a
  PANE.

  Two Claudes in two panes of one window would both rename
  it, and the second one's start would shed the first one's
  root and counter.

  So the window option @claude_title_owner holds the pane id
  of the one Claude allowed to title the window: the first
  to start. `tmux set-option -o` makes the claim atomic.

  A pane that does not own the window is refused.

  Refusal: a title exits 0 with a stderr note, and
  --reset-counter and both bumps exit 0 with no output and
  no tmux write.

  At session start, --reset-counter and --claim-owner (the
  SessionStart reminder hook) claim a free window. Claude
  refuses a window nobody owns until the next start.

  Both clients add --hook-session to --claim-owner and send
  the session id on stdin as JSON. The claim records it in
  @agent_title_session on the pane. Codex PostCompact adds
  --hook-session to both bump modes and can recover a missing
  owner only if that session and the last title still match.
  SessionEnd clears the session marker. All title changes
  share a per-window lock.

  A mid-session takeover would read the previous owner's
  live "[M+S]" counter as its own, because a pane that never
  ran its reset has no @claude_last_title.

  An owner is stale, and replaced at a claim, when its pane
  no longer exists or moved to another window.

  An owner equal to the claiming pane counts as ours, so a
  Claude that crashed and relaunched in the same pane keeps
  its window.

  --release-owner reads {"reason": ...} from the SessionEnd
  JSON on stdin. It frees the window only when the process
  exits (`other`, `logout`, `prompt_input_exit`) and this
  pane is the owner.

  `clear` and `resume` keep it, because the same process
  continues, and an empty or unknown reason keeps it too.
  It always exits 0.

  Headless sessions: a `claude -p` run from the parent's Bash
  tool inherits the parent's TMUX_PANE, so it passes for the
  owner.

  --reset-counter, --release-owner and both bumps therefore
  exit 0 silently, before touching tmux, when
  CLAUDE_CODE_ENTRYPOINT is set and is not "cli".

  Unset counts as interactive, as in the reminder hooks.

  Known gap: a Claude killed with no SessionEnd, whose pane
  lives on, keeps ownership until that pane closes or runs
  Claude again.

  Recover by hand with
  `tmux set-option -w -u @claude_title_owner`.

Behavior:
- Outside tmux ($TMUX unset): no-op, exit 0.
  Lets the caller invoke it
    unconditionally without guarding on the terminal.

- Empty/missing title (default mode): error to stderr, exit 1.

- Sets `automatic-rename off` first, because with it on
  (the user's default) tmux re-derives the name from the
  running command and the title would not stick.

- Renames the window that Claude runs in ($TMUX_PANE), not
  whatever window
    is currently focused.

- On the first title or bump for a pane, captures the
  pre-Claude window name into the pane option
  @claude_prev_window_name.

  First-set-wins, so later calls in the same session don't
  clobber the captured original.

  It only tells a pane Claude never titled from one it did,
  when a root is frozen. --reset-counter unsets it.

  The whole title is capped, counter included: 16 chars
  before any compaction, 32 once a counter exists (16 root +
  16 tail, see Root anchor above).

  The counter suffix stays intact and the label is truncated
  to fit, so the count stays readable as the title shrinks.

Examples:
  tmux-window-title.py "fix-auth-bug"
    spaces are converted to hyphens too
  tmux-window-title.py "tmux-titles"

  tmux-window-title.py --bump-counter
    "tmux-titles" -> "tmux-titles[1]", freezing the root

  tmux-window-title.py "hook-tests-cleanup"
    the label is truncated to fit the tail's 16-char room
    (incl. "/" and the counter): "tmux-titles/hook-tests-c[1]"

  tmux-window-title.py --bump-subagent-counter
    a wider counter eats further into the label's room:
    "tmux-titles/hook-tests[1+1]"

  tmux-window-title.py --reset-counter
    drops the counter and the root, keeping the rendered
    label: "hook-tests"

  tmux-window-title.py --reset-counter
    on ".cityCode/is-cleanup[7+2]" keeps the user's dotted
    root: ".cityCode"
"""
