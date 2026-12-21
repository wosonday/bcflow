#!/bin/bash
# Run a read-only Codex or agy reading inside WSL (lane `wsl`) on one brief folder.
#
#   wsl_agent.sh codex <brief-dir> <out-file> [model]
#   wsl_agent.sh agy   <brief-dir> <out-file> <model>
#   wsl_agent.sh pair  <codex-dir> <agy-dir> <out-dir> <agy-model> [codex-model]
#   wsl_agent.sh codex-impl <workdir> <brief-file> <report-file> [model] [extra-dir...]
#
# codex-impl is the one mode that WRITES: headless Codex implements <brief-file> in <workdir> under the default
# permission profile (never -p/--sandbox), stdin closed, each extra-dir passed as --add-dir. A rejected approval
# ("approval request failed") makes the run INCOMPLETE even when Codex exits 0. See docs/CODEX-ENGINEERING.md §8.
# Every failed codex-impl run appends one `- friction: <slug> ...` line for templates/ratchet_report.py --logs
# (see record_friction); WSL_AGENT_TASK_LOG chooses the file.
#
# <brief-dir> must hold BRIEF.md and nothing written by the other researcher.
# Paths may be Windows (D:\x, C:/x) or Linux (/mnt/d/x). Model IDs come from the
# calling harness's model table (academic or learning docs/README.md); this script never names one.
# Call from PowerShell with --exec (plain `wsl --` passes args through a shell that
# eats backslashes; Git Bash rewrites /mnt/... paths unless MSYS_NO_PATHCONV=1):
#   wsl -d Ubuntu-D --exec bash /mnt/d/.harnessing/agent-tutorial/scripts/wsl_agent.sh pair <a> <b> <out> <model>
# Env: WSL_AGENT_TIMEOUT (seconds, default 900); WSL_AGENT_MARKER (text a usable
# verdict must contain, default "Khuyến nghị", empty = no check);
# WSL_AGENT_MIN_BYTES (default 200); WSL_AGENT_CODEX (codex-impl only: the codex binary, for tests); AGM_TASK (optional: record each run with `agm run`,
# see agm_run.sh); WSL_AGENT_TASK_LOG (codex-impl only: file that receives friction lines).

set -u
export PATH="$HOME/.local/bin:/snap/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
TIMEOUT="${WSL_AGENT_TIMEOUT:-900}"
PROMPT="Read BRIEF.md in the current folder and follow its instructions exactly. Make no edits, run no state-changing commands."
source "$(dirname "${BASH_SOURCE[0]}")/agm_run.sh"
AGY_PROMPT="Use only your file-read tool (never run commands) to read BRIEF.md in the current folder, then follow its instructions."

die() { echo "wsl_agent: $*" >&2; exit 2; }

to_linux() {
    case "$1" in
        [A-Za-z]:[\\/]*) wslpath -u "$1" ;;
        *) printf '%s\n' "$1" ;;
    esac
}

need_brief() {
    [ -f "$1/BRIEF.md" ] || die "no BRIEF.md in $1"
}

# A run "passes" only if its verdict file is usable as a reading.
# Exit codes and empty output lie: agy in plan mode exits 0 with no text.
verify_output() {
    local out="$1"
    local marker="${WSL_AGENT_MARKER-Khuyến nghị}"
    local min_bytes="${WSL_AGENT_MIN_BYTES:-200}"
    [ -s "$out" ] || return 1
    [ "$(wc -c < "$out")" -ge "$min_bytes" ] || return 1
    # Empty marker disables the check (free-form briefs such as code review).
    [ -z "$marker" ] || grep -q -- "$marker" "$out"
}

run_codex() {
    local dir out model cli_model
    dir="$(to_linux "$1")"; out="$(to_linux "$2")"; model="${3:-}"
    need_brief "$dir"
    [ ! -e "$out" ] || die "codex: output file already exists ($out)"
    mkdir -p "$(dirname "$out")"
    # The `review` profile cannot read secret folders such as AppData (where scratch briefs often live), so
    # Codex reads a copy in ~/.cache/wsl-agent; the verdict file is written by Codex itself, outside the sandbox.
    # The copy is removed on every exit, cancellation included (it sits where the learn profile cannot read).
    mkdir -p "$HOME/.cache/wsl-agent" || die "cannot create $HOME/.cache/wsl-agent"
    CODEX_STAGE="$(mktemp -d "$HOME/.cache/wsl-agent/brief.XXXXXX")" || die "cannot create a stage folder"
    trap 'rm -rf "${CODEX_STAGE:-}"' EXIT
    trap 'exit 143' TERM INT HUP
    cp -r "$dir/." "$CODEX_STAGE/" || die "cannot copy the brief to $CODEX_STAGE"
    local orig="$dir"
    dir="$CODEX_STAGE"
    # Profile `review` (codex_profiles.py): read-only and blind to secret files. Never add a sandbox flag here:
    # with it Codex falls back to the legacy mode that reads everything.
    local args=(exec -p review --skip-git-repo-check -C "$dir" -o "$out")
    cli_model="${model#openai/}"
    [ -n "$cli_model" ] && args+=(-m "$cli_model")
    agm_start codex "$cli_model" "codex $(basename "$orig")" "$orig" "$orig/BRIEF.md"
    timeout "$TIMEOUT" codex "${args[@]}" "$PROMPT" < /dev/null > "$out.log" 2>&1
    local code=$?
    rm -rf "$CODEX_STAGE"
    report codex "$code" "$out"
    local final=$?
    if [ "$code" -ne 0 ]; then
        agm_finish "$code"
    else
        agm_finish "$final"
    fi
    return "$final"
}

run_agy() {
    local dir out model
    dir="$(to_linux "$1")"; out="$(to_linux "$2")"; model="${3:-}"
    [ -n "$model" ] || die "agy needs a model (see the model table in docs/README.md)"
    need_brief "$dir"
    [ ! -e "$out" ] || die "agy: output file already exists ($out)"
    mkdir -p "$(dirname "$out")"
    agm_start other "$model" "agy $(basename "$dir")" "$dir" "$dir/BRIEF.md"
    (cd "$dir" && timeout "$TIMEOUT" agy --model "$model" --mode plan --sandbox -p="$AGY_PROMPT" \
        < /dev/null > "$out" 2> "$out.err")
    local code=$?
    # Local file:/// links must not reach committed notes.
    [ -f "$out" ] && sed -i -E 's#\[([^]]*)\]\(file://[^)]*\)#\1#g' "$out"
    report agy "$code" "$out"
    local final=$?
    if [ "$code" -ne 0 ]; then
        agm_finish "$code"
    else
        agm_finish "$final"
    fi
    return "$final"
}

# Lệnh thành công có thể in cả log lỗi cũ. Chỉ xét lỗi trở lại khi sang khối mới.
# Đã thấy trong specs/*.log: user, exec, codex, apply patch, patch: completed,
# web search:, tokens used. Xét thêm thinking, file update, apply_patch và tool.
codex_approval_failed() {
    awk '
        /^ succeeded in / { output = 1; next }
        /^(user|exec|codex|thinking|tokens used|file update|apply[ _]patch)$/ ||
        /^(patch: |web search:|tool | exited [0-9]+:)/ { output = 0; next }
        output || $1 !~ /^[0-9]+-[0-9]+-[0-9]+T[0-9:.]+Z$/ || $2 != "ERROR" { next }
        $3 == "codex_app_server::bespoke_event_handling:" && /: client approval request failed$/ ||
        $3 == "codex_core::tools::router:" && /error=.*failed: .*Rejected.*approval request failed/ {
            rejected = 1
            exit
        }
        END { exit !rejected }
    ' "$1"
}

# Downward Ratchet input: append one `friction:` line per failed run, so that
# `templates/ratchet_report.py --logs` counts recurring Codex runtime failures. The slug must match
# [a-z0-9-]+ (FRICTION_RE): a colon would cut it short.
#   record_friction <workdir> <report-file> <slug> <exit> <model> <brief>
# Destination, first match wins: WSL_AGENT_TASK_LOG; <workdir>/.agents/log/$AGM_TASK.md when that folder
# already exists (an agm project); else friction.log next to the report. Never creates folders in the
# workdir, which may be a public repository. Writes no raw output: it can hold paths or tokens.
record_friction() {
    local work="$1" out="$2" slug="$3" code="$4" model="$5" brief="$6" dest
    if [ -n "${WSL_AGENT_TASK_LOG:-}" ]; then
        dest="$(to_linux "$WSL_AGENT_TASK_LOG")"
    elif [ -n "${AGM_TASK:-}" ] && [ -d "$work/.agents/log" ]; then
        dest="$work/.agents/log/$AGM_TASK.md"
    else
        dest="$(dirname "$out")/friction.log"
    fi
    # A log without a final newline would glue the line to the previous one, and FRICTION_RE would miss it.
    local lead=""
    [ -s "$dest" ] && [ -n "$(tail -c 1 "$dest")" ] && lead=$'\n'
    # One printf, one short line: a single O_APPEND write, so parallel runs do not interleave.
    printf -- '%s- friction: %s exit=%s model=%s brief=%s ts=%s\n' "$lead" "$slug" "$code" "${model:-default}" \
        "$(basename "$brief")" "$(date -u +%FT%TZ)" >> "$dest" \
        || echo "wsl_agent: cannot record friction $slug in $dest" >&2
}

run_codex_impl() {
    local work brief out model cli_model
    work="$(to_linux "$1")"; brief="$(to_linux "$2")"; out="$(to_linux "$3")"; model="${4:-}"
    shift 4 2>/dev/null || shift $#
    [ -d "$work" ] || die "codex-impl: no workdir $work"
    [ "$(cd "$work" && pwd -P)" != "$(cd "$HOME" && pwd -P)" ] || die "codex-impl: workdir must not be \$HOME (bwrap fails there)"
    [ -f "$brief" ] || die "codex-impl: no brief file $brief"
    [ ! -e "$out" ] || die "codex-impl: output file already exists ($out)"
    [ "$out" != "$brief" ] || die "codex-impl: output must not match brief ($out)"
    local args=(exec --skip-git-repo-check -C "$work" -o "$out")
    cli_model="${model#openai/}"
    [ -n "$cli_model" ] && args+=(-m "$cli_model")
    local d
    for d in "$@"; do
        d="$(to_linux "$d")"; [ -d "$d" ] || die "codex-impl: no extra dir $d"
        args+=(--add-dir "$d")
    done
    mkdir -p "$(dirname "$out")"
    local prompt="Read $brief and carry it out exactly. End your final message with any step you could not do, then a last line starting with Khuyến nghị:"
    agm_start codex "$cli_model" "codex-impl $(basename "$work")" "$work" "$brief"
    timeout "${WSL_AGENT_TIMEOUT:-5400}" "${WSL_AGENT_CODEX:-codex}" "${args[@]}" "$prompt" < /dev/null > "$out.log" 2>&1
    local code=$?
    local final=0
    local -a fr=("$work" "$out")
    if [ "$code" -eq 124 ]; then
        echo "codex-impl: FAIL timeout after ${WSL_AGENT_TIMEOUT:-5400}s (see $out.log)"
        final=1
        record_friction "${fr[@]}" codex-timeout "$code" "$cli_model" "$brief"
        agm_finish "$code"
    # Codex prints the quota error last; earlier text may be a file it printed that holds the same phrase.
    elif [ "$code" -ne 0 ] && tail -n 5 "$out.log" | grep -qi "hit your usage limit"; then
        echo "codex-impl: FAIL usage limit reached (exit=$code): move the task to another lane or pool"
        final=1
        record_friction "${fr[@]}" codex-usage-limit "$code" "$cli_model" "$brief"
        agm_finish "$code"
    elif [ "$code" -ne 0 ]; then
        echo "codex-impl: FAIL exit=$code (see $out.log / $out.err)"
        final=1
        record_friction "${fr[@]}" codex-exit-nonzero "$code" "$cli_model" "$brief"
        agm_finish "$code"
    elif codex_approval_failed "$out.log"; then
        echo "codex-impl: INCOMPLETE: an approval request was refused (a write outside the workdir: rerun with that folder as an extra-dir, i.e. --add-dir; or a command outside the sandbox: run it yourself). Read the report's list of steps not done, and $out.log"
        final=1
        record_friction "${fr[@]}" codex-approval-rejected "$code" "$cli_model" "$brief"
        agm_finish 1
    elif ! verify_output "$out"; then
        echo "codex-impl: FAIL unusable verdict in $out"
        final=1
        record_friction "${fr[@]}" codex-no-verdict "$code" "$cli_model" "$brief"
        agm_finish 1
    else
        echo "codex-impl: OK $(wc -c < "$out") bytes -> $out"
        final=0
        agm_finish 0
    fi
    return "$final"
}

report() {
    local who="$1" code="$2" out="$3"
    if [ "$code" -ne 0 ]; then
        echo "$who: FAIL exit=$code (see $out.log / $out.err)"; return 1
    fi
    if ! verify_output "$out"; then
        echo "$who: FAIL unusable verdict in $out"; return 1
    fi
    echo "$who: OK $(wc -c < "$out") bytes -> $out"
}

case "${1:-}" in
    codex) [ $# -ge 3 ] || die "usage: codex <brief-dir> <out-file> [model]"
           run_codex "$2" "$3" "${4:-}" ;;
    agy)   [ $# -ge 4 ] || die "usage: agy <brief-dir> <out-file> <model>"
           run_agy "$2" "$3" "$4" ;;
    pair)  [ $# -ge 5 ] || die "usage: pair <codex-dir> <agy-dir> <out-dir> <agy-model> [codex-model]"
           outdir="$(to_linux "$4")"
           run_codex "$2" "$outdir/codex.md" "${6:-}" & c=$!
           run_agy "$3" "$outdir/agy.md" "$5" & a=$!
           wait "$c"; rc=$?; wait "$a"; ra=$?
           [ "$rc" -eq 0 ] && [ "$ra" -eq 0 ] ;;
    codex-impl) [ $# -ge 4 ] || die "usage: codex-impl <workdir> <brief-file> <report-file> [model] [extra-dir...]"
           shift; run_codex_impl "$@" ;;
    *)     die "usage: wsl_agent.sh codex|agy|pair|codex-impl ... (see header)" ;;
esac
