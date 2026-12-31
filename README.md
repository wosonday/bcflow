# bcflow

Config-driven climate and hydrological bias-correction pipeline built on
[xsdba](https://github.com/Ouranosinc/xsdba) and native adjustment methods in
`bcflow.native`. Users configure datasets, variables, algorithms, periods, and
outputs in YAML or JSON rather than editing Python scripts, and run via CLI,
Python API, or the local Streamlit web app.

- **Version:** `0.6.0` ([CHANGELOG.md](CHANGELOG.md))
- **Python:** `>= 3.14` ([pyproject.toml](pyproject.toml))
- **License:** Apache-2.0 ([LICENSE](LICENSE))

## Documentation

| Guide | Language | Audience & Scope |
| --- | --- | --- |
| [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) | Vietnamese | Quick-start cookbook (Windows PowerShell, toy data, real data, troubleshooting) |
| [docs/user-guide/README.md](docs/user-guide/README.md) | Vietnamese | Central user-guide portal and example index |
| [docs/user-guide/input-data-and-conventions.md](docs/user-guide/input-data-and-conventions.md) | Vietnamese | Config schema, station/grid layouts, units, time axis, QA codes |
| [docs/user-guide/cli.md](docs/user-guide/cli.md) | Vietnamese | CLI commands, NDJSON stream, `--cancel-file`, CPU/RAM workers, outputs |
| [docs/user-guide/python-api.md](docs/user-guide/python-api.md) | Vietnamese | `bcflow.service`, `bcflow.results`, `bcflow.evaluate`, `bcflow.native`, `bcflow.cell` |
| [docs/user-guide/web-app.md](docs/user-guide/web-app.md) | Vietnamese | Local Streamlit app user manual (Configure, Run & monitor, Results) |
| [app/README.md](app/README.md) | English | Streamlit web app architecture, security model, lifecycle limits, tests |

## Key Features

- **Strict early validation (`config_schema.py`):** Pydantic models with
  `extra="forbid"` reject unknown keys and invalid combinations before opening
  any NetCDF/Zarr/CSV file; relative paths resolve against the config file's
  directory (`config_loader.py`).
- **Explicit 14-method registry (`discovery.py`, `methods.py`, `native.py`):**
  11 `xsdba` algorithms plus 3 grouped native methods (`variance_scaling`,
  `parametric_quantile_mapping`, `power_transformation`), mapped through a
  fixed dictionary with stdlib-only metadata discovery.
- **Station & gridded workflows (`loaders.py`, `extract.py`, `regrid.py`):**
  Supports `swat-preprocessing` station CSV folders (`stations:`) and
  rectilinear NetCDF/Zarr grids (`grid:`) with 6 regridding algorithms
  (`nearest`, `idw`, `bilinear`, `bicubic`, `conservative`, `patch`).
- **Multivariate targets, post-steps & custom variables:** Configure joint
  adjustments under `targets:`, extreme-value tail refinement via `post:`, and
  domain-specific variables via `custom_variables:`.
- **Reproducible preprocessing & evaluation:** Fixed `SEED = 0`, single-pass
  `adapt_freq`, physical bounds clipping, 11–16 VALUE/ETCCDI metrics plus
  `change_signal()` (`evaluate.py`).
- **Structured QA & strict JSON IPC:** Every step records structured `QACheck`
  entries (`qa.py`); CLI `--json` and `qa.json` sanitize non-finite floats
  (`NaN`/`Inf` -> `null`) with `allow_nan=False`.
- **CPU/RAM-aware grid execution & cooperative cancellation:** Automatic Dask
  process worker selection (`resources.py`) and safe cancellation via `Ctrl+C`
  or `--cancel-file` (`progress.py`).

## Installation

`bcflow` requires **Python 3.14+** and [uv](https://docs.astral.sh/uv/).

```bash
# Core CLI and Python library
uv sync

# Optional Streamlit web interface
uv sync --extra web

# The optimal-transport methods (otc / dotc) need POT. `uv sync` installs it with
# the default dev group; run this only after `uv sync --no-dev`
uv pip install POT
```

On native Windows PowerShell, keep a dedicated Windows virtual environment so
it never collides with WSL `.venv`:

```powershell
$env:UV_PROJECT_ENVIRONMENT = '.venv-windows'
uv sync --extra web
```

## Quick Start

### 1. CLI (Toy Data)

```bash
uv run python scripts/make_toy_data.py
uv run bcflow validate configs/example_toy.yaml
uv run bcflow run configs/example_toy.yaml
uv run bcflow run configs/example_grid.yaml
uv run bcflow inspect data/toy/model_hist_pr.nc
uv run bcflow methods
uv run bcflow schema
```

### 2. Local Web App

```bash
uv sync --extra web
uv run --extra web python -m app.launch
```

Open **http://localhost:8501** in your browser. This is a personal localhost
application (not an authenticated multi-user service). See
[app/README.md](app/README.md) and [docs/user-guide/web-app.md](docs/user-guide/web-app.md).

### 3. Python API

```python
from bcflow import all_pass, load_config, run_pipeline, write_run
from bcflow.config_loader import load_config_file
from bcflow.results import load_manifest

raw = load_config_file("configs/example_toy.yaml")
cfg = load_config(raw)
out = run_pipeline(cfg)
manifest_path = write_run(out, cfg.output, config=raw)
manifest = load_manifest(manifest_path)
print(manifest["status"], all_pass(out["qa"]))
```

For headless JSON automation, `bcflow.service` exposes `validate_config_file()`,
`run_config_file()`, `inspect_path()`, `list_methods()`, `config_json_schema()`,
and `bcflow_version()`.

## Supported Methods

The catalog below comes from `bcflow.discovery.list_methods()` (and
`bcflow methods --json` for machine callers):

<!-- method-catalog:start -->
| Name | Family | Variables | Projection | Extra |
|---|---|---|---|---|
| `empirical_quantile_mapping` | `train_adjust` | 1 | yes | — |
| `detrended_quantile_mapping` | `train_adjust` | 1 | yes | — |
| `quantile_delta_mapping` | `train_adjust` | 1 | yes | — |
| `scaling` | `train_adjust` | 1 | yes | — |
| `loci` | `train_adjust` | 1 | yes | — |
| `extreme_values` | `post` | 1 | yes | — |
| `variance_scaling` | `train_adjust` | 1 | yes | — |
| `parametric_quantile_mapping` | `train_adjust` | 1 | yes | — |
| `power_transformation` | `train_adjust` | 1 | yes | — |
| `principal_components` | `train_adjust` | 2 | yes | — |
| `mbcn` | `train_adjust` | 2 | yes | — |
| `npdf_transform` | `adjust_only` | 2 | yes | — |
| `otc` | `adjust_only` | 2 | no | POT |
| `dotc` | `adjust_only` | 2 | yes | POT |
<!-- method-catalog:end -->

- **`train_adjust`:** fits an adjustment object saved to `<var>/adj.nc` and
  applies it to both evaluation periods and `model.sim`.
- **`adjust_only`:** adjusts directly without saving an `adj.nc` training
  object (`"adj": null` in `manifest.json`) and rejects `train_params`. `otc`
  does not support out-of-sample `sim` projection.
- **`post`:** runs after primary adjustment (before dry-day restoration and
  physical bounds clipping) via `correction.<var>.post` or `targets[].post`.
- **Parameter precedence:** method defaults -> variable defaults -> explicit
  user overrides (`train_params` / `adjust_params` merge key by key; a nested value is replaced whole).

## Configuration & Examples

Each config specifies **exactly one** reference source (`stations:` or `grid:`),
paired with `model.hist` and `model.sim`:

```yaml
grid:
  path: ../data/OBS.Vietnam.1980-2014.nc
  var_map: { precip: pr, tmax: tasmax, tmin: tasmin }
  units: { precip: "mm d-1", tmax: degC, tmin: degC }
  block_size: 500
  workers: auto          # auto or integer >= 1
  memory_fraction: 0.6   # available RAM fraction used to bound worker count
variables: [precip, tmax, tmin]
model:
  hist: ../data/GCMs/CNRM-ESM2-1_historical_r1i1p1f2_{var}_gr.nc
  sim: ../data/GCMs/CNRM-ESM2-1_ssp245_r1i1p1f2_{var}_gr.nc
  var_map: { precip: pr, tmax: tasmax, tmin: tasmin }
periods:
  calibration: ["1980", "2004"]
  validation: ["2005", "2010"]
  min_coverage: 0.8
output:
  path: ../outputs/cnrm_obs_vietnam
  layout: flat             # flat (default, overwrite in place) | run_dir
  # formats: [netcdf]      # omit to auto-match: [csv] for stations, [netcdf] for grid
  # artifacts: [evaluation] # default; or all, [], or subset of adj/evaluation/change_signal/hist_eval/qa/config
```

Built-in variables (`precip`, `tmax`, `tmin`, `wind`, `solar`, `humidity`)
default to `quantile_delta_mapping` (`group: month`), with `adapt_freq`
(`1 mm d-1`) and `conservative` regridding enabled for `precip`.

Shipped example configs in `configs/`:

| Config | Reference | Demonstrates | Data Required |
| --- | --- | --- | --- |
| [example_toy.yaml](configs/example_toy.yaml) | Stations (`swatprep` CSV) | Standard station QDM (`netcdf` + `csv`) | Toy (`scripts/make_toy_data.py`) |
| [example_toy.json](configs/example_toy.json) | Stations (`swatprep` CSV) | Equivalent JSON config | Toy (`scripts/make_toy_data.py`) |
| [example_grid.yaml](configs/example_grid.yaml) | Grid (0.5 deg) | Gridded regridding & `grid.units` override | Toy (`scripts/make_toy_data.py`) |
| [example_multivariate_stations.yaml](configs/example_multivariate_stations.yaml) | Stations | Multivariate `targets:` with `principal_components` | Toy (`scripts/make_toy_data.py`) |
| [example_post_extreme_values.yaml](configs/example_post_extreme_values.yaml) | Stations | QDM + `post: extreme_values` | Toy (`scripts/make_toy_data.py`) |
| [cnrm_obs_vietnam.yaml](configs/cnrm_obs_vietnam.yaml) | Grid (0.1 deg) | CNRM-ESM2-1 + OBS.Vietnam (`precip`, `tmax`, `tmin`) | Real dataset in `data/` |

## CLI JSON Protocol, Cancellation & Outputs

| Command | `--json` stdout | Exit codes |
| --- | --- | --- |
| `bcflow run CONFIG` | One JSON object per line (`run_started` ... `run_finished`) | `0` ok, `1` variable failed, `2` startup/storage error, `130` cancelled |
| `bcflow validate CONFIG` | `{"valid", "variables", "errors", "warnings"}` | `0` valid (warnings allowed), `1` invalid |
| `bcflow inspect PATH` | Raster/table/station-folder summary | `0` ok, `2` unreadable/unsupported |
| `bcflow methods` | 14-item method metadata array | `0` |
| `bcflow schema` | JSON Schema for `PipelineConfig` (always JSON) | `0` |

- **Strict RFC 8259 JSON boundary:** Both CLI `--json` events and `qa.json` pass
  through `bcflow.progress.sanitize_json()` with `allow_nan=False`, converting
  non-finite floats (`NaN`, `±Inf`) to JSON `null` while keeping `NaN` intact in
  scientific NetCDF and `evaluation.csv` artifacts.
- **Cooperative cancellation:** Press `Ctrl+C` once (or pass
  `--cancel-file PATH`) to finish the active checkpoint, preserve completed
  variables, discard the interrupted variable's blocks, and exit with `130`.
  Press `Ctrl+C` twice to force immediate termination (`"forced": true`).
- **Run outputs (`outputs/`, flat default in `0.6.0`):** By default each run
  writes `manifest.json` (`schema_version: 1`, POSIX relative paths, with
  `artifacts` and per-variable `method`), `<var>/<short_name>.<ext>` (`csv` for
  stations, `netcdf` for grids; e.g., `qdm.csv`, `qdm_ev.csv`, `qdm.nc`), and
  `<var>/evaluation.csv`, overwriting matching files in place without removing
  sibling folders such as `outputs/.web-jobs/`. Set `output.layout: run_dir` to
  write into `run_YYYYmmdd_HHMMSS/`, and `output.artifacts: all` (or a list of
  `adj`, `evaluation`, `change_signal`, `hist_eval`, `qa`, `config`) to include
  the extra artifacts. Python callers can also use the lazy-exported helpers
  `write_station_csv()`, `write_evaluation_csv()`, and `write_hist_eval_csv()`.

## Repository Layout

```text
src/bcflow/          Scientific backend, CLI, discovery, results, and service API
app/                 Local Streamlit frontend (Home.py, launch.py, app_pages/, ui/, services/)
configs/             Example YAML and JSON pipeline configurations
docs/user-guide/     Detailed Vietnamese user guides (CLI, API, conventions, web UI)
scripts/             Toy data generator (make_toy_data.py), worker benchmark, harness linter
tests/               Automated pytest suite (backend, CLI, results, web app)
```

## Development & Testing

```powershell
# Run full test suite (on Windows, avoid cacheprovider when sandbox/worktree paths differ)
uv run --extra web python -m pytest -q -p no:cacheprovider

# Lint Python sources, web app, tests, and scripts
uvx ruff check src app tests scripts

# Lint Markdown documentation contracts
uv run python -B scripts/lint_harness.py

# Benchmark sequential vs automatic gridded workers on a sample variable
uv run python scripts/bench_workers.py configs/cnrm_obs_vietnam.yaml --variable tmax
```

Project contributor conventions (including Windows `.venv-windows` rules,
boundary-only `try/except`, and English `snake_case` naming rules) are
documented in [AGENTS.md](AGENTS.md).

## License

Apache-2.0 — see [LICENSE](LICENSE).
