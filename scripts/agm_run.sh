# Optional `agm run` bookkeeping for headless agent calls made from WSL. Source this file.
# Both functions do nothing unless AGM_TASK is set and agm.exe is reachable, so callers
# behave exactly as before when no task is given.
#   agm_start <tool> <model> <title> <workdir> [prompt-file]   sets AGM_RUN_ID
#   agm_finish <exit-code>                                      closes AGM_RUN_ID
# Env: AGM_TASK (task ID, e.g. feat-1 or learn-<slug>); AGM_EXE (default below); AGM_TIMEOUT (seconds, default 15).

AGM_EXE="${AGM_EXE:-/mnt/c/Users/thanh/.cargo/bin/agm.exe}"
AGM_RUN_ID=""

agm_start() {
    AGM_RUN_ID=""
    { [ -n "${AGM_TASK:-}" ] && [ -x "$AGM_EXE" ]; } || return 0
    local tool="$1" model="$2" title="$3" dir="$4" prompt_file="${5:-}"
    local args=(run start --json --tool "$tool" --task "$AGM_TASK" --title "$title"
                --worktree "$(wslpath -w "$dir")")
    [ -n "$model" ] && args+=(--model "$model")
    if [ -n "$prompt_file" ]; then
        args+=(--prompt-file "$(wslpath -w "$prompt_file")")
    else
        args+=(--prompt "$title")
    fi
    AGM_RUN_ID="$(timeout "${AGM_TIMEOUT:-15}" "$AGM_EXE" "${args[@]}" 2>/dev/null | tr -d '\r' \
        | sed -n 's/.*"id": *\([0-9][0-9]*\).*/\1/p' | head -1 || true)"
    return 0
}

agm_finish() {
    [ -n "${AGM_RUN_ID:-}" ] || return 0
    local code="$1"
    if [ "$code" -eq 0 ]; then
        timeout "${AGM_TIMEOUT:-15}" "$AGM_EXE" run finish --status done --exit 0 "$AGM_RUN_ID" > /dev/null 2>&1 || true
    else
        timeout "${AGM_TIMEOUT:-15}" "$AGM_EXE" run finish --status failed --reason exit --exit "$code" "$AGM_RUN_ID" > /dev/null 2>&1 || true
    fi
    AGM_RUN_ID=""
    return 0
}
