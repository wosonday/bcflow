# `gemini-api` CLI Guide (`google-gemini/gemini-api-cli`)

Companion guide to [AGY-GEMINI-OPUS.md](AGY-GEMINI-OPUS.md) and [WINDOWS-AGENT-RUNTIME.md](WINDOWS-AGENT-RUNTIME.md).

`gemini-api` is a stateless, zero-dependency Go binary for the **Gemini Interactions API** and managed agents. Unlike `agy` (Antigravity subscription CLI), `gemini-api` authenticates via `GEMINI_API_KEY` (Google AI Studio) or Google Cloud/OAuth and runs on a **separate quota and billing pool**.

> **Core boundaries:**
> - **Not a code reviewer or audit gate:** `gemini-api` does not replace independent `Reviewer` (`agy` / `Codex` / `OpenCode Pro`) or deterministic `Audit` (`script/CI`, ESLint, `pytest`, `clippy`).
> - **Separate quota pool:** Consuming tokens via `gemini-api` does not drain `agy` 5h/weekly windows, `Claude`, or `Codex`.
> - **Data & secret hygiene:** Never commit `GEMINI_API_KEY` to git or paste it into prompts/logs. Never send `.env*` secrets or proprietary/customer data to a **free-tier** `GEMINI_API_KEY` (AI Studio free tier permits human review); use paid/billing-enabled AI Studio or sanitized/public inputs.

---

## 1. Setup & Verification (Windows)

```powershell
# Persist GEMINI_API_KEY for the current Windows user (run once, then reopen terminal)
[System.Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "<YOUR_GEMINI_API_KEY>", "User")

# Verify credential source and CLI flags without spending quota
gemini-api whoami
gemini-api --help
gemini-api generate "ping" --dry-run
```

- Prefer `--no-interactive` in scripts/agent invocations so `gemini-api` never hangs waiting on TTY prompts.
- Alternatively use `gemini-api configure` to store credentials in the OS credential manager (or pass `--no-keyring` / `GEMINI_NO_KEYRING` if keyring access is restricted).

---

## 2. High-Value Engineering Workflows

### 2.1. Multimodal, Log, Diff & Document Analysis (`gemini-api analyze`)

Offload heavy PDF/spec reading, UI screenshot diffs, and long error logs from CEO/Codex/agy context windows:

```powershell
# Summarize a PDF spec or architecture doc
gemini-api analyze -i ./docs/spec.pdf "Extract requirements, edge cases, and open questions." --no-interactive

# Compare two UI screenshots
gemini-api analyze -i ./before.png -i ./after.png "List visual and layout differences." --no-interactive

# Pipe large logs via stdin
Get-Content .\logs\build.log -Raw | gemini-api analyze --stdin "Group errors by root cause with counts." --no-interactive
```

- **Payload limit:** Inline `--input` requests stay under **20 MB** (base64 included, ~14 MB raw media). For larger files, upload first with `gemini-api files upload <path>` (48-hour retention) and pass `-i files/<id>`.
- **Default model in CLI 0.5.0:** `gemini-4-hydrogen`. `gemini-api models` lists offline catalog IDs such as `gemini-3.8-flash` for `-m`; account availability is separate. Do not copy these IDs into `agy --model`: Antigravity has its own catalog (`agy models`).

### 2.2. Crawl / Fetch + Structured Extraction & Summarization

`gemini-api` is not a browser scraper and does not bypass CAPTCHAs or login walls. Pair local fetching with `gemini-api analyze` for structured extraction:

```powershell
# 1. Fetch public documentation/pages locally (or via Playwright/Python scraper)
Invoke-WebRequest "https://example.com/changelog" -OutFile .\scratch\page.html

# 2. Extract clean structured Markdown or JSON
gemini-api analyze -i .\scratch\page.html `
  "Ignore navigation/ads. Extract version numbers, breaking changes, and migration steps as JSON." `
  --no-interactive --output-format json
```

- Strip noisy CSS/JS/HTML boilerplate locally when possible before calling `analyze` to reduce TPM/RPD usage.

### 2.3. Background External Research (`gemini-api agent run`)

Delegate multi-source web/documentation research to Gemini managed agents without polluting the active coding session:

```powershell
# Start a background research interaction (returns interaction ID)
gemini-api agent run "Compare WebSocket reconnection patterns and cite primary docs" `
  --agent deep-research-preview-04-2026 --background --stream=false --no-interactive

# Poll status/output using the returned interaction ID
gemini-api agent status <interaction-id> --output-format json
```

- **Verification rule:** Output from `deep-research` or `generate` is **advisory only**. Verify package versions, library APIs, and CLI flags against real source commands (`--help`, `npm view`, lockfiles) before writing `.agents/tasks/<ID>.md`.

### 2.4. Media & Transcription Utilities (`transcribe`, `image`, `tts`)

- **Transcribe recordings / bug-repro videos:**
  ```powershell
  gemini-api transcribe -i ./repro.mp4 --format md --out ./scratch/repro.md --no-interactive
  ```
- **Generate placeholder/UI assets:**
  ```powershell
  gemini-api image "Minimalist monochrome database icon" --out ./assets/db-icon.png --no-interactive
  ```

- **Free Tier image quota (observed 2026-12-06):** `image` with the default `gemini-nano-banana-2.1` can return `429` with `limit: 0` requests per day. Retrying does not help; use a billing-enabled key or another image tool.

---

## 3. Machine-Readable Flags for Agents & Scripts

| Flag | Purpose |
|---|---|
| `--no-interactive` | Disable all interactive prompts/TUI forms (mandatory in scripts/agents) |
| `--agent-mode` | Structured errors and default TOON output for AI coding agents |
| `--output-format json` + `--jq <expr>` | Machine-readable JSON output filtered via `jq` syntax |
| `--dry-run` | Preview resolved HTTP requests without sending network calls or spending quota |
| `--usage` | Print CLI usage schema in KDL format |
| `--schema` | Print exact JSON Schema of the request body (`generate`, `agent run`, `image`) |
