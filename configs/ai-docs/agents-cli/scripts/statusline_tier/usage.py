HELP_TEXT = """\
statusline-tier.py - tier and pacing segment for the ccstatusline Custom
Command widget

Usage:
  statusline-tier.py tier       Print the cached/fresh subscriptionType.
  statusline-tier.py advisor    Print "on" or "off" for custom-advisor availability.
  statusline-tier.py duration   Print the decorated segment "· ⏱ 3h" for the
                                 whole-hour session duration, measured from
                                 the earliest timestamp in the transcript
                                 named by transcript_path in the Claude Code
                                 statusline JSON on stdin. Falls back to
                                 that JSON's cost.total_duration_ms when the
                                 transcript cannot be read. Prints its own
                                 separator and clock label so the group
                                 appears or vanishes as one unit; empty
                                 stdout when neither source has a duration.
  statusline-tier.py spend-limit
                                Print the org's monthly extra-usage cap as
                                 "$1000", read from ccstatusline's usage
                                 cache.
  statusline-tier.py session-cost
                                Print what this session has spent as
                                 "$12.34", priced from the transcript named
                                 by transcript_path in the Claude Code
                                 statusline JSON on stdin. Falls back to
                                 that JSON's cost.total_cost_usd when the
                                 transcript cannot be read. A "~" prefix
                                 means some model had no known rate, so the
                                 figure is a floor.
  statusline-tier.py subagent-cost
                                Print what every sub-agent this session
                                 spawned has spent as "+ $12.34", an
                                 addendum to the session-cost figure,
                                 reading transcript_path from the Claude
                                 Code statusline JSON on stdin. A "~"
                                 prefix means some model had no known rate,
                                 so the figure is a floor.
  statusline-tier.py filter     Post-process ccstatusline's RENDERED output
                                 on stdin: round percents, trim edge
                                 padding, and keep only the second row this
                                 account's tier can populate. With the
                                 statusline JSON in STATUSLINE_PAYLOAD, it
                                 also shows "5h n/a" when that JSON has a
                                 weekly rate limit but no five-hour one
                                 (Ultra), where ccstatusline would render
                                 a fake 0% from the null 5h bucket.

Examples:
  statusline-tier.py tier
  echo '{"cost":{"total_duration_ms":7500000}}' | statusline-tier.py duration
  ccstatusline <<<"$p" | STATUSLINE_PAYLOAD="$p" statusline-tier.py filter
"""
