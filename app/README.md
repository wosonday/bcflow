# bcflow Streamlit App

A local-first web interface for the `bcflow` CLI, structured with thin UI pages
and a pure-Python service layer alongside `src/bcflow/`:

```text
app/
  Home.py              # Navigation shell and entry page
  launch.py            # Source-checkout launcher; preserves workspace cwd
  runtime.py           # Session drafts and shared process JobManager
  app_pages/           # Thin Configure, Run & monitor, and Results pages
  ui/                  # Native Streamlit UI rendering components
  services/            # Config I/O, subprocess jobs, and artifact readers (no Streamlit)
  .streamlit/          # Local theme and server defaults
src/bcflow/            # Scientific backend package; never imports app
```

The Streamlit frontend runs from a source checkout alongside `src/` and is not
bundled inside the `bcflow` backend wheel.

## Start Locally

Requires **Python 3.14+** and `streamlit>=1.67,<2`. From the repository root:

```sh
uv sync --extra web
uv run --extra web python -m app.launch
```

Open **http://localhost:8501**. The launcher binds `127.0.0.1` in headless mode
(does not auto-open a browser). Pass additional Streamlit flags as needed:

```sh
uv run --extra web python -m app.launch --server.port=8502
uv run --extra web streamlit run app/Home.py --server.address=127.0.0.1
```

On native Windows PowerShell, keep a separate Windows virtual environment rather
than sharing `.venv` with WSL:

```powershell
$env:UV_PROJECT_ENVIRONMENT = '.venv-windows'
uv sync --extra web
uv run --extra web python -m app.launch
```

The `bcflow` CLI and Python API continue to work without the `web` extra.

## Workflow & Runtime Architecture

### Configure

1. Pick a config from `configs/` or enter any local UTF-8 `.yaml`/`.yml`/`.json`
   path (up to **2 MiB**) and click **Open config**.
2. Relative config paths always resolve against the opened config file's parent
   directory (`base_dir`), never against `app/` or the job snapshot directory.
3. Edits live only in the browser session draft and never auto-overwrite the
   source file. Switching configs with unsaved edits requires explicit
   confirmation to discard changes.
4. Click **Validate config** to run `bcflow validate --json` in a background
   subprocess and navigate to **Run & monitor**.
5. **Run correction** unlocks only when a completed `validate` job succeeded
   (`status == "ok"` and `summary["valid"] == True`) for the exact canonical
   **SHA-256 JSON digest** of the current draft, and no other job is active. Any
   subsequent edit invalidates the digest.

Additional actions on **Configure**:

- **Resolved paths and save a copy:** inspect resolved absolute paths, download
  `bcflow-config.json` (8 MiB limit), or atomically write a normalized copy
  (YAML comments are omitted; overwriting the open source file is blocked).
- **Inspect an input dataset:** runs `bcflow inspect --json` in the background.
- **Available correction methods:** reads the 14-method registry from
  `bcflow.discovery.list_methods()` without loading heavy array libraries.

### Run & Monitor

- **Live polling & single-job lock:** A single shared `JobManager`
  (`@st.cache_resource(max_entries=1)`) permits **one active subprocess at a
  time** across all browser tabs/sessions. A `@st.fragment(run_every=1)` loop
  polls stage, elapsed time, worker limits, cell/block progress, QA entries, and
  logs every second.
- **Strict RFC 8259 JSON IPC:** Subprocesses run `python -u -m bcflow <cmd> ... --json`
  (explicit argv list, never a shell string). `JobManager` decodes stdout lines
  with `allow_nan=False`, matching `bcflow.progress.sanitize_json()`, and cross-checks
  the final summary event against the process exit code.
- **Cancellation & timeouts:**
  - **Request cancellation** writes `cancel.request` (`--cancel-file`) for `run`
    jobs, cleanly finishing completed variables (`exit_code = 130`), or
    terminates/kills `validate`/`inspect` processes.
  - Non-`run` commands (`validate`, `inspect`) time out after **120 seconds**.
  - On server shutdown, `JobManager.close()` requests cancellation and waits up
    to **2 seconds** before force-killing remaining child trees.
- **Browser refresh vs server restart:** Refreshing the browser keeps active
  jobs running (though unsaved editor drafts are session-scoped); restarting the
  Streamlit server does not reattach running subprocesses.
- **Bounded logs & disk snapshots:** Memory keeps up to **50 jobs**, **500
  structured events**, and a **128 KiB** `stderr` ring buffer (single JSON line
  max **8 MiB**). Disk captures live under `<workspace>/outputs/.web-jobs/<job-id>/`
  (`config.json`, `status.json`, `stdout.log`, `stderr.log`, and optional
  `cancel.request`), bounded at **64 MiB** per stream.

### Results

- Discovers up to **30** recent `manifest.json` files (1-level scan of
  `Output folder`) plus the latest completed job from `JobManager`, or opens any
  explicit `manifest.json` path.
- Displays run status, per-variable statuses (`ok`, `failed`, `cancelled`,
  `skipped`), interactive QA status/variable filters, and JSON downloads (8 MiB
  limit).
- Previews up to **50,000 rows** of `evaluation.csv` and `change_signal.csv`
  (normalizing `±Inf` to `NaN`) and plots up to **100 distinct locations** for
  the chosen period and metric without loading large NetCDF cubes into the
  browser.
- All listed output paths pass through `bcflow.results.artifact_path()` to block
  directory traversal (`..`) and out-of-run symlinks.

## Scope & Security

This is a **personal localhost tool**, not a multi-tenant web service. Browser
paths refer to the host server's filesystem, and there is no authentication,
per-user isolation, or filesystem sandbox. Do not expose it to a public network
or untrusted inputs.

## Tests & User Manual

```sh
uv run --extra web python -m pytest tests/test_web_config.py tests/test_web_results.py tests/test_web_runner.py tests/test_web_launch.py -q -p no:cacheprovider
uv run --extra web python -m pytest tests/test_web_app.py tests/test_web_results_ui.py -q -p no:cacheprovider
```

For full Vietnamese operator documentation, see
[docs/user-guide/web-app.md](../docs/user-guide/web-app.md) and the project
overview in [README.md](../README.md).
