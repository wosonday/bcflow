# Changelog

All notable changes to bcflow are documented here, following Keep a Changelog.

## [Unreleased]

## [0.6.0] - 2026-12-31

### Changed

- **Minimal flat outputs by default (breaking change):** `OutputConfig` now defaults to
  `layout: "flat"`, `formats: null` (automatically `["csv"]` for `stations:` and `["netcdf"]`
  for `grid:`), and `artifacts: ["evaluation"]`. A default run writes only `manifest.json`,
  `<var>/<short_name>.<ext>`, and `<var>/evaluation.csv` directly into `output.path`,
  overwriting matching files in place without calling `shutil.rmtree` (safe with
  `outputs/.web-jobs/`). Set `layout: run_dir`, `formats: [netcdf, csv]`, and/or
  `artifacts: all` (or any subset of `adj`, `evaluation`, `change_signal`, `hist_eval`,
  `qa`, `config`) to restore the full `0.5.0` bundle.
- **Algorithm-based output filenames:** corrected data files now use `MethodMeta.short_name`
  (`eqm`, `dqm`, `qdm`, `pqm`, `scaling`, `loci`, `vs`, `pt`, `pca`, `mbcn`, `npdf`, `otc`,
  `dotc`, `ev`) with ordered `post:` suffixes joined by `_` (for example `qdm_ev.csv`).
  Direct `write_result()` calls without `method` still fall back to `scen.<ext>`.
- **Conditional NetCDF path check:** `service._check_output_path()` now rejects an existing
  regular file at `output.path` and runs `check_netcdf_path()` only when `"netcdf"` is in
  `cfg.resolved_output_formats()` or `"adj"` is in `cfg.output.resolved_artifacts()` for a
  `train_adjust` method.

### Added

- `MethodMeta.short_name` (also exposed in `bcflow methods --json` / `list_methods()`) and
  stdlib-only `bcflow.discovery.method_output_stem(method, post=())`.
- `OutputArtifact`, `OutputLayout`, `OutputConfig.artifacts`, `OutputConfig.layout`,
  `OutputConfig.resolved_artifacts()`, and `PipelineConfig.resolved_output_formats()`.
- Lazy-exported Level-B CSV helpers from `bcflow`: `write_station_csv()`,
  `write_evaluation_csv()`, and `write_hist_eval_csv()` (creating missing parent directories).
- `manifest.json` (`schema_version: 1`) records `"artifacts"` when written by `write_run()`
  and `"method"` on each successful variable entry; direct `write_manifest()` calls keep
  `"qa": "qa.json"` when `qa_path` is omitted.
- `manifest.json` records the version of xsdba that computed the run, as `xsdba_version`.
  Rain on single days can differ between versions of xsdba, as between 0.7.0 and 0.9.0,
  while the mean, the share of wet days and the 99th percentile hardly change.
- Streamlit Results page shows explicit `st.info` messages when `qa` or `evaluation` is
  omitted by `output.artifacts` instead of rendering `Total checks: 0`.

## [0.5.0] - 2026-12-26

### Fixed

- **`mbcn` returned 0 for every day after the length of the calibration period.** With 25
  years of calibration and a scenario to 2100, all variables were 0 from 2040 on, without a
  warning. The whole scenario is now corrected, and a validation period of another length is
  scored instead of skipped. **Results of `mbcn` from earlier versions should be produced
  again.** A day of the model without data for one variable is now empty for all variables of
  the target; the others got one of their largest values there.
- `mbcn` sorted the scenario of a station by size when one variable never changed there, and
  one station without calibration data stopped the whole target. Such a station is now empty,
  with the warning `adjust:<var>:non_finite`, and the others are corrected. A variable that
  `adjust_params.base_kws_vars` does not name keeps its own `kind`; rain was corrected by
  addition.
- `dotc` failed unless `model.sim` and the validation period had exactly as many days as the
  calibration period. The lengths may now differ, and each series is grouped by its own
  dates. A group of days (a month, a season) in which a variable has no data or one single
  value at a station is left empty there; it stopped the whole target, or ended the Python
  process inside POT. `otc`, called from Python, now raises an error there.
- `principal_components` stopped with "Singular matrix" when a model variable never changed in
  one month at one station. Only that month is now empty there.
- **Reference cells outside the model grid no longer get zero rain.** The default regridding
  of `precip`, `conservative`, wrote 0.0 with a passing check in cells that no model cell
  covers. They are now empty. Any method now warns `regrid:<var>:<hist|sim>:outside_grid`
  when cells lie more than one grid step outside the model. As before, `patch` extrapolates
  there, which can be far off, and the others repeat the values at the edge.
- **`conservative` lost the rain on one side of the globe** when a global reference and the
  model start at different longitudes: with a model in 0..360 and a reference in -180..180,
  about half of the cells got 0.0.
- **Any `adjust_params` for `precip` removed its default `interp: nearest`.** Even an empty
  `{}` silently changed the interpolation of the quantile methods to `linear`. What you set
  is now added key by key to the defaults of the variable, as documented. Results of such a
  config change unless it names `interp`; write `interp: linear` for the earlier ones.
- With a model file of only one or two rows or columns of cells, `patch` returned values that
  were too small, e.g. 289 for 300 K. On the centre of a single row `bilinear` returned no
  data and `bicubic` 0. Stations and cells far from such a model are now reported.
- A station just west of the longitude where a global model grid starts could take the model
  cell on its other side, e.g. 358 instead of 0 for a station at -0.4. Stations far outside
  a curvilinear grid are now reported like those outside a regular one.
- `detrended_quantile_mapping` failed on stations for every variable except `precip`. So did
  `scaling`, `loci`, `variance_scaling`, `parametric_quantile_mapping` and
  `power_transformation` with `interp: linear` or `cubic` and a `month` or `season` group.
- On Windows, a NetCDF path with accents failed as "file not found", or only after
  everything was computed when it was the output folder. Both are now refused before
  computing, with the reason. A path with accents no longer stops the text output either.
- Station files: an unquoted decimal comma or a trailing comma shifted the columns, so the
  dates were read as 1970; such a file is now refused. Dates written as numbers, `20010131`,
  were read as 1970 too and are now understood. Text in a value column is reported as
  `stations:<var>:not_numeric`, and values without a date as `stations:<var>:no_date`; both
  used to vanish silently. A bad date names its file. Blank ids are refused, and so are
  coordinates outside -90..90 and -180..360, which finds most swapped `lat` and `lon` columns.
- A run that fails says why: the message of `pipeline:<name>:exception` now ends with the
  error behind xsdba's "failed on block with coords", and the checks of a failed grid block
  are kept.
- `inspect` no longer crashes on a file whose `time` is a single date or holds no dates, and
  an extra dimension of size 1, such as `height`, no longer stops a run.
- Grid runs used more memory than planned. A worker kept the arrays of a finished block
  while it corrected the next one, and the estimate behind `workers: auto` left out
  frequency adaptation: a default block of 500 cells of `precip` took 2.7 GiB where 1.6
  was counted. Fewer workers may be chosen now; the results are the same.
- Web app: a Windows path in a message or caption lost backslashes, e.g.
  `outputs.web-jobs` for `outputs\.web-jobs`, or `\server` for `\\server`. The job list
  kept showing "running" after a job had finished.
- A config file that cannot be read (permission, encoding, nesting) gives a normal error and
  exit code 2 instead of a traceback. UTF-8 with a byte order mark is accepted, in the web app
  as well.
- A config with a value that JSON cannot hold (`.nan`, `.inf`, or a date used as a key)
  is refused before computing, with the place of the value. `config.json` is written only
  after computing, so a date used as a key lost every result, while `.nan` and `.inf`
  were saved as tokens that strict JSON readers reject. `write_run()` called from Python
  with such a config still saves every result, and reports the missing `config.json` as
  `writers:config:skipped`.
- A precipitation `adapt_freq_thresh` that evaluation cannot convert to the unit of the
  data is reported as `evaluation:precip:<period>:wet_days_skipped`. Only the metrics that
  need it are left out: `wet_day_freq_diff`, `rx1day_bias`, `r95p_bias`, `cdd_bias` and
  `cwd_bias`. They used to disappear without a warning, and some typos, such as
  `1 mm/(day`, skipped the whole evaluation, even of another variable in the same target.
  A method that trains on the threshold, as the default one does, still fails with
  `pipeline:precip:exception`.

### Changed

- **`quantile_delta_mapping` with `window` above 1 now ranks each day of the scenario within
  the whole window**, as it is trained. Before, it ranked a day among the same days of the
  other years only, which xsdba still does by default (`rank_window`). With a 31-day window
  by day of year, on 287 cells of OBS.Vietnam and CNRM-ESM2-1, these errors in the validation
  years change, after 10 and after 25 years of calibration: mean rain from 1.13 to 0.49 and
  from 0.60 to 0.45 mm/day, longest wet spell of a year from 4.3 to 6.1 and from 3.3 to 3.9
  days, mean `tmax` from 0.10 to 0.15 and from 0.33 to 0.26 degC. The memory needed stays the
  same; xsdba alone would take about 60 times the size of the scenario. With `pool_dims` the
  ranks are shared by the pooled stations.
- For the results of 0.4.0 with such a window, and a faster run, set
  `adjust_params: {rank_window: false}`. When `adj.nc` is used with xsdba directly,
  `adjust()` now needs `rank_window=True` to give the values of `scen.nc`.
- `validate` also refuses what would only fail in a run: unknown names in `train_params` and
  `adjust_params`, a bad `nquantiles`, units or thresholds that cannot be converted, `loci`
  and `extreme_values` without a threshold, and a method for one variable in a target of
  several. In a target it checks the parameters that remain after `correction.<var>` and the
  target are combined.
- `post:` steps are refused in a target of several variables. `extreme_values` failed there,
  or emptied stations when its threshold had no unit.
- `regrid_params` that were silently ignored are refused: only `idw` takes any, `neighbours`
  (a whole number, 1 to 16) and `power` (above 0).
- `correction.<var>` settings that `targets:` replaces are reported as
  `targets:<var>:correction_ignored`.
- `nquantiles` may be a list of levels between 0 and 1 in rising order, also in `base_kws`
  and `base_kws_vars`.
- `uv sync` also installs POT, now part of the default `dev` group, so that CI runs the tests
  of `otc` and `dotc`. After `uv sync --no-dev` these two still need `uv pip install POT`.

## [0.4.0] - 2026-12-23

### Fixed

- **Corrected precipitation was too dry.** Frequency adaptation (`adapt_freq`, on by
  default for `precip`) changed only the training series, never the series being
  corrected, so cells where the model has too few wet days stayed too dry. EQM, DQM
  and QDM now use xsdba's native adaptation for both. On 55 cells of OBS.Vietnam and
  CNRM-ESM2-1 (1980-2004, QDM) the median bias goes from -5.7% to -0.3% and the
  wet-day share from 38.5% to 45.5% (observed: 45.4%).
  **Rain from earlier versions run with the defaults should be produced again.**

### Changed

- Other univariate methods (`scaling`, `loci`, ...) no longer apply `adapt_freq`; they
  report `adapt_freq:<var>:skipped` instead.
- Station values of -99 or lower in a built-in variable now stop that variable instead
  of being used as real data. Custom variables still get a warning for -99.
- `configs/cnrm_obs_vietnam.yaml` validates on 2005-2010, because the wet-day share of
  OBS.Vietnam changes in 2011.

### Added

- `consistency:tmax_tmin` check: counts corrected days with `tmax` below `tmin`.

## [0.3.2] - 2026-12-05

### Added

- Full GitHub Actions CI workflow (`.github/workflows/ci.yml`) running `ruff`,
  `scripts/lint_harness.py`, `uv lock --check`, wheel/sdist Apache-2.0 license
  verification, and cross-OS (`ubuntu-24.04`, `windows-2022`) backend `pytest`.
- End-to-end `change_signal` output: `bcflow.adjust` computes calibration-to-scenario
  mean change/ratio per station or grid block, `bcflow.writers` saves
  `<var>/change_signal.csv` and records `"change_signal"` in `manifest.json`
  (`schema_version: 1`, backwards-compatible), `bcflow.results.read_change_signal()`
  provides bounded traversal-safe reading, and the Streamlit Results page renders
  a **Change signal** preview table and `Raw` vs `Corrected` bar chart.

### Fixed

- Expanded the `ExtremeValues` calibration/validation window in
  `tests/test_parallel_grid.py::test_two_process_grid_with_post_matches_sequential`,
  eliminating all 14 `RuntimeWarning: All-nan slice encountered` warnings while
  preserving sequential vs 2-worker equivalence.
- Updated the stale `cli.py` docstring referencing the removed GPUI Rust desktop app.

## [0.3.1] - 2026-12-05

### Changed

- Rewrote `README.md` and `app/README.md` in concise GitHub/PyPI-ready English,
  removing obsolete `learning/rust-desktop/` and `desktop/` references.
- Streamlined `HUONG_DAN_SU_DUNG.md` as a 5-minute Vietnamese Quick-Start
  Cookbook and refreshed cross-links across `docs/user-guide/`.
- Documented `bcflow.progress.sanitize_json()` and strict RFC 8259 JSON
  (`allow_nan=False`) behavior across CLI, Python API, and Streamlit web app
  guides, removing stale pre-fix `NaN` limitation notes.

## [0.3.0] - 2026-12-03

### Added

- Three univariate methods implemented in bcflow itself (`bcflow.native`),
  grouped and trained like the xsdba methods, bringing the catalog to 14:
  - `variance_scaling`: `kind="+"` corrects the group mean and standard
    deviation; `kind="*"` scales the mean only.
  - `parametric_quantile_mapping`: method-of-moments `dist="norm"` (default for
    `kind="+"`) or `dist="gamma"` (default for `kind="*"`, fitted on values above
    `thresh`; values at or below it map to zero).
  - `power_transformation`: Leander and Buishand (2007) `a * sim ** b` for
    precipitation (`kind="*"` only); `b` matches the wet-day coefficient of
    variation and `a` matches the mean.
- `MethodMeta.module`, so catalog entries can point at any module, not only
  `xsdba.adjustment`.
- Evaluation metrics, reported per station/cell as raw vs corrected:
  `annual_cycle_rmse` (12 monthly climatologies), `lag1_autocorr_diff`, and
  `ks_stat` (two-sample Kolmogorov-Smirnov distance). With a wet-day threshold,
  the ETCCDI extremes `rx1day_bias`, `r95p_bias` (above the observed wet-day
  95th percentile), `cdd_bias` and `cwd_bias`. Annual indices and the annual
  cycle need at least one full-span calendar year (at least 360 daily records
  spanning the expected start and end dates), otherwise NaN.
- `bcflow.evaluate.change_signal()` compares the projected mean change (`+`) or
  ratio (`*`) of the raw and corrected simulations.
- Public module `bcflow.results` with bounded, traversal-safe readers for run
  manifests and declared artifacts (`load_manifest`, `list_manifests`,
  `artifact_path`, `read_qa`, `read_evaluation`, `declared_artifacts`,
  `finite_values`, `resolve_config_paths`).
- Vietnamese user documentation suite (`docs/user-guide/`) covering input data
  and conventions, CLI, Python API, and the Streamlit web app.

### Changed

- Evaluation CSVs contain additional metric rows; consumers that assume a fixed
  set of metrics must accept the new names.
- `extreme_values` passes `frac=0.70` and `power=3` explicitly. These equal
  xsdba's current defaults, so results are unchanged and the FutureWarning is gone.
- The Streamlit app reads run results through `bcflow.results` instead of its
  own copies; `app.services.results` and `app.services._io` keep re-exporting
  the same functions.
- Internal: single-variable runs (`run_variable`) now use the same execution path
  as `targets:`. QA check names, progress labels and parameter defaults are
  unchanged.

### Fixed

- `_concat_adj` passes `data_vars="all"` explicitly to `xr.concat`, preserving
  concatenated `mbcn` adjustment datasets across spatial blocks and eliminating
  the xarray `FutureWarning`.
- Sanitize non-finite floats (`NaN`/`Inf`) to `null` with `allow_nan=False` at CLI
  NDJSON (`bcflow.cli`) and `qa.json` (`bcflow.writers`) boundaries so short-period
  evaluation checks remain valid strict JSON for the Streamlit frontend.
- Include Apache-2.0 `LICENSE` metadata and license file in built wheel and sdist
  archives (`pyproject.toml`).

## [0.2.0] - 2026-11-25

### Added

- An 11-method catalog shared by discovery and execution. `bcflow methods --json`
  retains `name`, `class`, and `summary`, and adds `family`, `min_vars`,
  `supports_projection`, `native_adapt_freq`, `uses_quantiles`, and `extra`.
- Ordered `post:` steps, including `extreme_values` after the primary adjustment.
- Seasonal grouping (`group: season`, DJF/MAM/JJA/SON) and `pool_dims` for pooling
  additional dimensions in the correction groups.
- `custom_variables` with explicit units, additive/multiplicative kind, and
  physical bounds for variables beyond the six built-ins.
- Multivariate `targets:` on both stations and grids, including
  `principal_components`, `mbcn`, and `npdf_transform`.
- `bcflow validate` checks for method family, minimum variable count (`min_vars`),
  projection support, and optional POT availability for `otc`/`dotc`.
- UI method badges for family, multivariate requirements, projection support,
  and optional dependencies.
- QA checks `grouping:*:sample_size` and `grouping:*:window_units` for grouping
  diagnostics, and `bounds:*:clipped` / `bounds:*:ok` for physical-bound checks
  with clipping counts.

### Changed

- User `correction.<var>.train_params` and `adjust_params` now **merge onto method
  defaults** instead of replacing the entire dictionary. For example, overriding
  `train_params.kind` on a quantile mapping method keeps `nquantiles=50` rather
  than falling back to xsdba's default.
- Per-variable default adjustment parameters apply only to quantile methods;
  explicit user parameters still take precedence for every method.
- Adjust-only methods may record `"adj": null` in `manifest.json` and omit
  `adj.nc`; consumers must allow a missing trained adjustment artifact.
- Configuration variable names are validated centrally against the built-ins
  plus `custom_variables`, including correction, model, and grid mappings.

### Fixed

- Seeded rotations make `mbcn` and `npdf_transform` reproducible for identical
  inputs and settings.
- LOCI handles string station IDs by defaulting to nearest interpolation when
  needed, while preserving an explicit interpolation choice.
- QA fail checks emitted before a cell raises are retained in the run report.
