#!/usr/bin/env bash
# check-pr-evidence - Check that every manual-evidence
# scenario in a PR body pastes an artifact rather than a
# claim about one, and that any option asked for finds its
# structure in the Evidences section.
#
# A narrated scenario ("ran four collection shapes against
# the ERP and read back each response") asserts an outcome
# no reviewer can check. A pasted request/response, log
# tail or screenshot can be checked; this is that gate.
#
# Why the base scenario check keys off the anchors, not the
# section heading: this skill writes PR bodies in the team's
# primary language, so `## Evidences` is often
# `## Evidências`.
#
# The option checks do read the Evidences section, matching
# its heading by the `## Evid` prefix.
#
# The `<a id="scenario-N"></a>` anchor is mandated verbatim
# by references/pr-template.md, and is the same in every
# language.
#
# Usage:
#   check-pr-evidence.sh [options] <file>
#
#   <file>  Markdown file to check, e.g.
#           pr_<slug>_pr<N>.ideal.md.
#
# Each option adds checks that exit 3 on a miss.
#
#   --risk <Low|Medium|High>
#       A collapsed `<details>` whose summary reads
#       `Risk: <tier>`, in the English or PT-BR label of
#       the tier stored with the reviewed commit.
#
#       Its body gives a reason.
#
#   --evidence-file <path>
#       Every fenced block of that evidence_<slug>.md is
#       pasted verbatim inside a collapsed `<details>`
#       under the Evidences heading.
#
#   --flow-order <flow,flow,...>
#       Highest-risk flow first. Scenario summaries read
#       `Scenario N - <flow>: <check>`.
#
#       Entries of one flow sit together, flows follow
#       this order, and no check repeats.
#
#       A text line, the automated-coverage line, comes
#       before the first scenario.
#
#   --ci-badges <path>
#       One `<checker> <conclusion> <execution SHA>` line per CI badge.
#       Legacy rows without a SHA match unstamped output only.
#
#       A checker whose badge finished (`success` or
#       `failure`) has no `<details>` under Evidences
#       whose summary reads `<checker> output` at that SHA.
#
#       Any other conclusion keeps the pasted output.
#
# Checks, in order:
# - A fenced non-mermaid block, or an image, per scenario.
# - An anchor for every `#scenario-N` link in the file.
# - A 20NN-NN-NN date per scenario - warn, never fail.
#
# The date only warns because the rules require a timestamp
# but leave its form free, so failing on it would flag a
# real timestamp the regex happens not to match.
#
# Output: a verdict line, then one line per scenario - on a
# pass too, since a passing total says nothing about which
# scenarios were checked.
#
# Exit codes:
#
# - 0, every scenario carries a dated artifact.
# - 1, bad usage / file not found (message on stderr).
#
# - 2, every artifact present, one or more dates missing.
# - 3, a scenario has no artifact, a link dangles, or an
#   option's structure check failed (BAD STRUCTURE).
#
# Examples:
#   check-pr-evidence.sh pr_<slug>_pr<N>.ideal.md

set -euo pipefail

# Prints the header block above as help. Walks until the
# first non-comment line rather than a fixed range, so
# editing the header can never desync the help.
usage() { awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0"; }

fail_usage() {
    echo "error: $1" >&2
    usage >&2
    exit 1
}

risk_tier=""
evidence_file=""
flow_order=""
ci_badges=""
file=""
while (($# > 0)); do
    case "$1" in
        -h | --help)
            usage
            exit 0
            ;;
        --risk)
            (($# >= 2)) || fail_usage "--risk needs a tier"
            risk_tier="$2"
            shift 2
            ;;
        --evidence-file)
            (($# >= 2)) || fail_usage "--evidence-file needs a path"
            evidence_file="$2"
            shift 2
            ;;
        --flow-order)
            (($# >= 2)) || fail_usage "--flow-order needs a comma-separated flow list"
            flow_order="$2"
            shift 2
            ;;
        --ci-badges)
            (($# >= 2)) || fail_usage "--ci-badges needs a path"
            ci_badges="$2"
            shift 2
            ;;
        *)
            file="$1"
            shift
            ;;
    esac
done

if [[ -n "$evidence_file" && ! -f "$evidence_file" ]]; then
    fail_usage "evidence file not found: $evidence_file"
fi

if [[ -n "$ci_badges" && ! -f "$ci_badges" ]]; then
    fail_usage "CI badges file not found: $ci_badges"
fi

case "$risk_tier" in
    "" | Low | Medium | High) ;;
    *) fail_usage "--risk takes Low, Medium or High, got: $risk_tier" ;;
esac

[[ -n "$file" ]] || fail_usage "missing <file> argument"
if [[ ! -f "$file" ]]; then
    echo "error: file not found: $file" >&2
    exit 1
fi

# One SCENARIO row per anchor, one DANGLING row per link
# that has none. A row is tab-separated so the shell below
# reads fields without re-parsing the markdown.
report=$(awk '
# Only the digits in `<a id="scenario-7"></a>` or
# `#scenario-7`, which carry no other digit.
function number_in(s) { gsub(/[^0-9]/, "", s); return s + 0 }

{
    line = $0

    # Links are collected file-wide: an Acceptance-criteria
    # line may point at a scenario the Evidences section
    # never anchored.
    rest = line
    while (match(rest, /#scenario-[0-9]+/)) {
        linked[number_in(substr(rest, RSTART, RLENGTH))] = 1
        rest = substr(rest, RSTART + RLENGTH)
    }

    if (match(line, /<a id="scenario-[0-9]+"><\/a>/)) {
        current = number_in(substr(line, RSTART, RLENGTH))
        if (!(current in seen)) {
            seen[current] = 1
            order[++count] = current
        }
        in_block = 1
        in_fence = 0
        next
    }

    if (!in_block) next

    # Read the date before skipping fenced content: a log
    # tail timestamp is as good as a prose one.
    if (line ~ /20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]/) dated[current] = 1

    if (line ~ /^[ \t]*```/) {
        if (in_fence) { in_fence = 0; next }
        in_fence = 1
        if (tolower(line) !~ /mermaid/) artifact[current] = 1
        next
    }
    if (in_fence) next

    if (line ~ /!\[[^]]*\]\([^)]*\)/) artifact[current] = 1

    if (line ~ /^[ \t]*<\/details>/) in_block = 0
}

END {
    for (i = 1; i <= count; i++) {
        n = order[i]
        printf "SCENARIO\t%d\t%d\t%d\n", n, artifact[n], dated[n]
    }
    for (target in linked) if (!(target in seen)) printf "DANGLING\t%d\n", target
}
' "$file")

tab=$(printf '\t')
scenarios=$(printf '%s\n' "$report" | awk -F'\t' '$1 == "SCENARIO"')
dangling=$(printf '%s\n' "$report" | awk -F'\t' '$1 == "DANGLING"' | LC_ALL=C sort -t"$tab" -k2,2n)

count_rows() { printf '%s\n' "$1" | grep -c . || true; }

scenario_count=$(count_rows "$scenarios")
dangling_count=$(count_rows "$dangling")
missing_artifact=$(printf '%s\n' "$scenarios" | awk -F'\t' '$1 == "SCENARIO" && $3 == 0' | grep -c . || true)
missing_date=$(printf '%s\n' "$scenarios" | awk -F'\t' '$1 == "SCENARIO" && $4 == 0' | grep -c . || true)

print_breakdown() {
    printf '%s\n' "$scenarios" | awk -F'\t' 'NF == 4 {
        if ($3 == 0) verdict = "NO ARTIFACT - prose or a mermaid diagram only, nothing pasted"
        else if ($4 == 0) verdict = "no 20NN-NN-NN date in the block"
        else verdict = "artifact pasted, block dated"
        printf "  scenario %s  %s\n", $2, verdict
    }'
    printf '%s\n' "$dangling" | awk -F'\t' 'NF == 2 {
        printf "  scenario %s  DANGLING LINK - no <a id=\"scenario-%s\"></a> anchor\n", $2, $2
    }'
}

# One line per broken structure rule an option asked for;
# empty when every such rule holds.
structure_failures=""
add_failures() {
    if [[ -n "$1" ]]; then structure_failures+="$1"$'\n'; fi
}

# The summary shows the tier in English or in PT-BR, the
# language of the guide that reads the same stored tier.
check_risk_section() {
    awk -v tier="$risk_tier" '
    BEGIN {
        labels["Low"] = "Low|Baixo"
        labels["Medium"] = "Medium|Médio"
        labels["High"] = "High|Alto"
    }
    function shows_tier(shown,    parts, n, i) {
        n = split(labels[tier], parts, "|")
        for (i = 1; i <= n; i++) if (parts[i] == shown) return 1
        return 0
    }
    /^## / { in_evidences = ($0 ~ /^## Evid/); lines_in_evidences = 0 }
    /<summary>Risk: .*<\/summary>/ {
        found = 1
        # The block opens Evidences: its <details> line is the
        # only non-blank line before this summary.
        is_first = (in_evidences && lines_in_evidences <= 1)
        shown = $0
        sub(/.*<summary>Risk: /, "", shown)
        sub(/<\/summary>.*/, "", shown)
        is_collapsed = (previous ~ /^[ \t]*<details>[ \t]*$/)
        in_risk = 1
        next
    }
    {
        if (in_risk) {
            if ($0 ~ /^[ \t]*<\/details>/) in_risk = 0
            else if ($0 !~ /^[ \t]*$/) has_reason = 1
        }
        if ($0 !~ /^[ \t]*$/) previous = $0
        if (in_evidences && $0 !~ /^[ \t]*$/ && $0 !~ /^## /) lines_in_evidences++
    }
    END {
        if (!found) {
            print "NO RISK SECTION - no collapsed <details> with a \"Risk: " tier "\" summary"
            exit
        }
        if (!is_first) print "RISK SECTION NOT FIRST - the risk block must open ## Evidences"
        if (!is_collapsed) print "RISK SECTION EXPANDED - its <details> must start collapsed"
        if (!shows_tier(shown)) print "RISK TIER MISMATCH - the summary shows \"" shown "\", the stored tier is " tier
        if (!has_reason) print "RISK SECTION WITHOUT A REASON - nothing between its summary and </details>"
    }
    ' "$file"
}

if [[ -n "$risk_tier" ]]; then
    if grep -qx '## Evidências' "$file" && grep -qx '### Nível de risco' "$file"; then
        checker="$(dirname "$0")/../../code-review-guide/scripts/check-evidence-section.py"
        add_failures "$(python3 "$checker" --risk "$risk_tier" "$file" 2>&1)"
    else
        add_failures "$(check_risk_section)"
    fi
fi

# Reads the evidence file first (FNR == NR), then the body.
# Text counts as collapsed only inside a <details> that has
# no `open` and sits in no open one, under an Evidences
# heading (`## Evid...`, so `## Evidências` matches too).
check_evidence_copy() {
    awk '
    FNR == NR {
        if ($0 ~ /^[ \t]*```/) {
            if (in_fence) {
                if (!skip_block) blocks[++block_count] = current
                in_fence = 0; current = ""; next
            }
            in_fence = 1
            skip_block = (tolower($0) ~ /mermaid/)
            current = ""
            next
        }
        if (in_fence && !skip_block) current = (current == "" ? $0 : current "\n" $0)
        next
    }
    /^## / { in_evidences = ($0 ~ /^## Evid/) }
    in_evidences {
        opens = gsub(/<details[ \t>]/, "&")
        is_open_attr = ($0 ~ /<details[ \t]+open/)
        closes = gsub(/<\/details>/, "&")
        if (opens > 0) {
            depth += opens
            if (is_open_attr && expanded_depth == 0) expanded_depth = depth
        }
        if (depth > 0 && expanded_depth == 0 && opens == 0) collapsed = collapsed $0 "\n"
        if (closes > 0) {
            if (expanded_depth > 0 && depth <= expanded_depth) expanded_depth = 0
            depth -= closes
        }
    }
    END {
        if (block_count == 0) { print "EVIDENCE FILE HOLDS NO FENCED RUN - nothing to copy"; exit }
        for (i = 1; i <= block_count; i++)
            if (!index("\n" collapsed, "\n" blocks[i] "\n"))
                printf "EVIDENCE RUN %d NOT PASTED VERBATIM - its output is not inside a collapsed <details> under Evidences\n", i
    }
    ' "$evidence_file" "$file"
}

if [[ -n "$evidence_file" ]]; then add_failures "$(check_evidence_copy)"; fi

# Scenario summaries read `Scenario N - <flow>: <check>`.
# The coverage line is any text outside a <details> and
# before the first scenario anchor.
check_scenario_flows() {
    awk -v order="$flow_order" '
    BEGIN {
        flow_count = split(order, flows, ",")
        for (i = 1; i <= flow_count; i++) rank[flows[i]] = i
    }
    /^## / { in_evidences = ($0 ~ /^## Evid/) }
    /^[ \t]*<details/ { depth++; next }
    /^[ \t]*<\/details>/ { depth--; next }
    /<a id="scenario-[0-9]+"><\/a>/ {
        if (!has_coverage_line && !scenario_seen) print "SCENARIO BEFORE THE AUTOMATED-COVERAGE LINE - the counted-tests line must come first"
        scenario_seen = 1
        next
    }
    in_evidences && (/^### Testes automatizados$/ || /<summary>Testes automatizados<\/summary>/) { has_coverage_line = 1 }
    in_evidences && depth == 0 && $0 !~ /^[ \t]*$/ && $0 !~ /^#/ && !scenario_seen { has_coverage_line = 1 }
    /<summary>Scenario [0-9]+ - .*<\/summary>/ {
        title = $0
        sub(/.*<summary>Scenario [0-9]+ - /, "", title)
        sub(/<\/summary>.*/, "", title)
        flow = ""
        check = title
        if (index(title, ": ") > 0) {
            flow = substr(title, 1, index(title, ": ") - 1)
            check = substr(title, index(title, ": ") + 2)
        }
        if (check in shown) printf "CHECK SHOWN TWICE - \"%s\"\n", check
        shown[check] = 1
        if (!(flow in rank)) { printf "FLOW NOT IN THE ORDER GIVEN - \"%s\"\n", flow; next }
        if (flow != previous_flow) {
            if (flow in finished) printf "FLOW SCATTERED - \"%s\" entries are split by another flow\n", flow
            if (previous_flow != "") finished[previous_flow] = 1
            if (rank[flow] < previous_rank) printf "FLOW OUT OF ORDER - \"%s\" is riskier than \"%s\" and must come first\n", flow, previous_flow
            previous_flow = flow
            previous_rank = rank[flow]
        }
    }
    ' "$file"
}

if [[ -n "$flow_order" ]]; then add_failures "$(check_scenario_flows)"; fi

# Only a finished badge at the execution SHA replaces output.
check_pasted_checker_output() {
    awk '
    function remove_output() {
        if ((checker, execution_sha) in finished)
            printf "PASTED OUTPUT KEPT AFTER CI BADGE - drop the %s output, the badge is its evidence\n", checker
        checker = ""
        execution_sha = ""
    }
    FILENAME == ARGV[1] {
        name = $0
        badge_sha = ""
        conclusion = $NF
        if (length($NF) == 40 && $NF ~ /^[0-9a-f]+$/ && NF >= 3) {
            badge_sha = $NF
            conclusion = $(NF - 1)
            sub(/[ \t]+[^ \t]+[ \t]*$/, "", name)
        }
        sub(/[ \t]+[^ \t]+[ \t]*$/, "", name)
        if (conclusion == "success" || conclusion == "failure")
            finished[name, badge_sha] = 1
        next
    }
    /^[ \t]*```/ { in_fence = !in_fence; next }
    in_fence { next }
    /^## / { in_evidences = ($0 ~ /^## Evid/) }
    in_evidences && /<summary>.* output<\/summary>/ {
        checker = $0
        sub(/.*<summary>/, "", checker)
        sub(/ output<\/summary>.*/, "", checker)
        next
    }
    checker != "" && /^Commit: `[0-9a-f]+`/ {
        execution_sha = substr($0, 10, 40)
    }
    checker != "" && /^[ \t]*<\/details>/ { remove_output() }
    ' "$ci_badges" "$file"
}

if [[ -n "$ci_badges" ]]; then add_failures "$(check_pasted_checker_output)"; fi

if ((scenario_count == 1)); then
    noun="manual scenario"
else
    noun="manual scenarios"
fi

if [[ -n "$structure_failures" ]]; then
    echo "BAD STRUCTURE: the description breaks a rule the options asked for."
    printf '%s' "$structure_failures" | sed 's/^/  /'
    print_breakdown
    exit 3
elif ((missing_artifact > 0 || dangling_count > 0)); then
    echo "MISSING EVIDENCE: $missing_artifact of $scenario_count $noun with no pasted artifact, $dangling_count dangling link(s)."
    print_breakdown
    exit 3
elif ((missing_date > 0)); then
    echo "UNDATED: every artifact pasted, $missing_date with no date - $scenario_count $noun checked."
    print_breakdown
    exit 2
elif ((scenario_count == 0)); then
    echo "OK: no manual scenarios - this body claims only automated coverage."
    exit 0
else
    echo "OK: a dated artifact pasted in every one - $scenario_count $noun checked."
    print_breakdown
    exit 0
fi
