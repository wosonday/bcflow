"""The operations a user interface can perform, returning JSON-ready data.

This module is the backend's interface for frontends. Every function
returns dicts/lists of str/int/float/bool/None -- never xarray objects --
so the result can be printed as JSON as-is:

- cli.py's --json mode prints them for the Streamlit web app (app/), which
  runs `bcflow <command> --json` as a subprocess and parses stdout;
- the human-readable CLI formats the same data as text;
- a future HTTP API would be one more thin adapter over these functions.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
import xarray as xr
from pydantic import ValidationError

from ._version import bcflow_version
from .adjust import check_replaced_correction
from .cell import inject_registry_defaults
from .config_loader import load_config_file
from .config_schema import (
    CorrectionConfig,
    PipelineConfig,
    PostConfig,
    StationsConfig,
    TargetConfig,
    load_config,
)
from .coverage import check_coverage
from .discovery import METHOD_META_BY_NAME, list_methods
from .grouping import count_quantiles, find_quantile_settings
from .loaders import (
    check_netcdf_path,
    load_station_metadata,
    load_station_variable,
    open_grid_reference,
    station_file,
)
from .methods import check_available, get_accepted_params, get_method
from .pipeline import run_pipeline
from .progress import EventHandler, RunControl
from .qa import QACheck
from .units import convert_threshold, to_units
from .variables import VARIABLES, VariableSpec
from .writers import write_run

__all__ = [
    "bcflow_version",
    "config_json_schema",
    "inspect_path",
    "list_methods",
    "run_config_file",
    "validate_config_file",
]


# --- methods / schema -------------------------------------------------------


def config_json_schema() -> dict:
    """JSON Schema of config.yaml, e.g. to build or check a form in the UI."""
    return PipelineConfig.model_json_schema()


# --- validate ---------------------------------------------------------------


def _variable_of(loc: list, known_variables: Collection[str] = VARIABLES) -> str | None:
    """The variable an error belongs to, when its location names one."""
    for x in loc:
        if x in known_variables:
            return str(x)
        if str(x).endswith("_params"):  # names below it are parameters, not variables
            return None
    return None


def _pydantic_errors(
    exc: ValidationError, known_variables: Collection[str] = VARIABLES
) -> list[dict]:
    out = []
    for e in exc.errors():
        loc = list(e["loc"])
        out.append(
            {
                "variable": _variable_of(loc, known_variables),
                "loc": loc,
                "message": e["msg"],
            }
        )
    return out


def _find_error(
    variable: str | None, loc: list[Any], check: Callable[..., Any], *args: Any
) -> list[dict]:
    """The error entry for the ValueError that `check(*args)` raises; [] when it passes."""
    try:  # boundary: parse
        check(*args)
    except ValueError as exc:
        message = str(exc).split(" -- see QACheck")[0]  # validate has no QA list
        return [{"variable": variable, "loc": loc, "message": message}]
    return []


def _station_errors(st: StationsConfig) -> list[dict]:
    errors: list[dict] = []
    missing = [
        key for key in ("metadata", "data_dir") if not Path(getattr(st, key)).exists()
    ]
    for key in missing:
        errors.append(
            {
                "variable": None,
                "loc": ["stations", key],
                "message": f"Path not found: {getattr(st, key)}",
            }
        )
    if not missing:
        try:  # boundary: io
            meta = load_station_metadata(st)
        except (OSError, ValueError) as exc:
            errors.append(
                {"variable": None, "loc": ["stations", "metadata"], "message": str(exc)}
            )
        else:
            if not any(
                station_file(st, str(sid), str(row["name"])).is_file()
                for sid, row in meta.iterrows()
            ):
                errors.append(
                    {
                        "variable": None,
                        "loc": ["stations", "file_pattern"],
                        "message": f"No station file matches '{st.file_pattern}' in {st.data_dir}.",
                    }
                )

    return errors


# Last part of a failed check's name -> the field of `grid:` that caused it.
_GRID_FIELDS = {
    "missing_variable": "var_map",
    "time_not_found": "time_name",
    "bad_units": "units",
    "incompatible": "units",
    "empty_region": "region",
}


def _check_units(label: str, units: str, target: str) -> None:
    """Raise ValueError unless a run can convert data in `units` to `target`."""
    to_units(xr.DataArray(0.0, attrs={"units": units}), target, [], label=label)


def _grid_errors(cfg: PipelineConfig) -> list[dict]:
    """The reference grid exists, holds every mapped variable, and has usable units."""
    grid = cfg.grid
    assert grid is not None
    if not Path(grid.path).exists():
        return [
            {
                "variable": None,
                "loc": ["grid", "path"],
                "message": f"Path not found: {grid.path}",
            }
        ]
    errors: list[dict] = []
    for v in cfg.variables:
        qa: list[QACheck] = []
        try:  # boundary: io
            da, _, _ = open_grid_reference(grid, v, qa)
            to_units(da[:0], cfg.spec(v).units, qa, label=f"{v}:ref")
        except (OSError, ValueError) as exc:
            # A failed check is appended right before the error it causes.
            field = _GRID_FIELDS.get(qa[-1].name.split(":")[-1], "path") if qa else "path"
            if qa and "not_found" in qa[-1].context:  # lat_name or lon_name
                field = qa[-1].context["not_found"][0]
            errors.append(
                {
                    "variable": v,
                    "loc": ["grid", field, *([v] if field in ("var_map", "units") else [])],
                    "message": qa[-1].message if qa else str(exc),
                }
            )
    return errors


def _find_unit_errors(cfg: PipelineConfig) -> list[dict]:
    """Units and thresholds written in the config, converted the way a run does it."""
    errors: list[dict] = []
    for v in cfg.variables:
        units = cfg.spec(v).units
        override, custom = cfg.correction.get(v), cfg.custom_variables.get(v)
        if custom is not None:
            loc = ["custom_variables", v, "units"]
            found = _find_error(v, loc, _check_units, ".".join(loc), units, units)
            if found:  # nothing can be converted to such units
                errors += found
                continue
        if cfg.model.units.get(v):
            loc = ["model", "units", v]
            errors += _find_error(
                v, loc, _check_units, ".".join(loc), cfg.model.units[v], units
            )
        for section, entry in (("correction", override), ("custom_variables", custom)):
            for name in ("adapt_freq_thresh", "jitter_under_thresh"):
                thresh = getattr(entry, name, None)
                if thresh:
                    errors += _find_error(
                        v, [section, v, name], convert_threshold, name, thresh, units
                    )
    return errors


# Method parameters that hold an amount with its unit, e.g. "1 mm d-1".
_THRESHOLD_PARAMS = {
    "thresh",
    "cluster_thresh",
    "adapt_freq_thresh",
    "jitter_under_thresh_value",
    "jitter_over_thresh_value",
    "jitter_over_thresh_upper_bnd",
}


# Parameters of dotc and mbcn that may hold one value for each variable.
_PARAMS_BY_VARIABLE = {
    "adapt_freq_thresh",
    "base_kws_vars",
    "bin_origin",
    "bin_width",
    "kind",
}


def _check_param(
    method: str,
    step: Literal["train", "adjust"],
    name: str,
    params: dict[str, Any],
    specs: dict[str, VariableSpec],
) -> None:
    """Raise ValueError for a method parameter that would stop the run.

    `params` are all those of the step, `specs` the variables that the method corrects.
    """
    accepted = get_accepted_params(get_method(method), step, params)
    if accepted is not None and name not in accepted:
        raise ValueError(
            f"Method '{method}' has no {step} parameter '{name}'; it takes {sorted(accepted)}."
        )
    value = params[name]
    for kws in find_quantile_settings({name: value}):
        if "nquantiles" in kws:
            count_quantiles(kws["nquantiles"])
    if value is None:
        return
    if method == "parametric_quantile_mapping" and isinstance(value, (int, float)):
        return  # the one method that also takes a bare number, in the data's units
    if name in _PARAMS_BY_VARIABLE and isinstance(value, dict):
        for variable, part in value.items():
            _check_variable_param(name, variable, part, specs)
    elif name in _THRESHOLD_PARAMS:
        for spec in specs.values():
            convert_threshold(name, value, spec.units)


def _check_variable_param(
    name: str, variable: str, value: Any, specs: dict[str, VariableSpec]
) -> None:
    """Raise ValueError for a wrong value that the parameter `name` holds for `variable`."""
    if variable not in specs:
        raise ValueError(f"{name}: '{variable}' is not among the variables {list(specs)}.")
    if name != "base_kws_vars":
        value = {name: value}
    elif not isinstance(value, dict):
        raise ValueError(f"{name}.{variable} must hold parameters by name, got {value!r}.")
    for key, thresh in value.items():
        if key in _THRESHOLD_PARAMS:
            convert_threshold(f"{key} of {variable}", thresh, specs[variable].units)


def _validate_params(
    method: str,
    sources: list[tuple[list[Any], CorrectionConfig | TargetConfig | PostConfig]],
    *,
    variable: str | None,
    specs: dict[str, VariableSpec],
) -> list[dict]:
    """Check the `train_params` and `adjust_params` that a method ends up with.

    `sources` are config entries, each after its location; a later one replaces what an
    earlier one sets. `specs` are the variables that the method corrects.
    """
    errors: list[dict] = []
    for step in ("train", "adjust"):
        key = f"{step}_params"
        found = {
            name: (value, [*prefix, key, name])
            for prefix, entry in sources
            for name, value in (getattr(entry, key) or {}).items()
        }
        params = {name: value for name, (value, _) in found.items()}
        for name, (_, loc) in found.items():
            errors += _find_error(
                variable, loc, _check_param, method, step, name, params, specs
            )
        if step == "train":  # is there a threshold for loci and extreme_values?
            errors += _find_error(
                variable,
                [*sources[-1][0], key],
                inject_registry_defaults,
                get_method(method),
                tuple(specs),
                specs,
                params,
                {},
            )
    return errors


def _validate_method_entry(
    method: str,
    *,
    prefix: list[Any],
    variable: str | None,
    specs: dict[str, VariableSpec],
    entry: CorrectionConfig | TargetConfig,
    check_projection: bool,
    min_vars_hint: str | None = None,
    override: CorrectionConfig | None = None,
) -> list[dict]:
    """Validate one primary correction method entry and collect all errors.

    `override` is the `correction.<var>` that fills in what a target leaves out.
    """
    errors: list[dict] = []
    method_loc = [*prefix, "method"]
    if method not in METHOD_META_BY_NAME:
        errors.append(
            {
                "variable": variable,
                "loc": method_loc,
                "message": f"Method '{method}' is not registered. Valid methods: {sorted(METHOD_META_BY_NAME)}.",
            }
        )
        return errors

    meta = METHOD_META_BY_NAME[method]
    if meta.family == "post":
        errors.append(
            {
                "variable": variable,
                "loc": method_loc,
                "message": (
                    f"Method '{method}' has family 'post' and is only valid "
                    "as a 'post:' step."
                ),
            }
        )
    if len(specs) < meta.min_vars:
        message = (
            min_vars_hint
            or f"Method '{method}' requires at least {meta.min_vars} variables, got {len(specs)}."
        )
        errors.append({"variable": variable, "loc": method_loc, "message": message})
    if len(specs) > 1 and meta.min_vars == 1:
        message = f"Method '{method}' corrects one variable at a time, got {list(specs)}."
        errors.append({"variable": variable, "loc": method_loc, "message": message})
    if meta.family == "adjust_only" and entry.train_params:
        errors.append(
            {
                "variable": variable,
                "loc": [*prefix, "train_params"],
                "message": (
                    f"Method '{method}' has family 'adjust_only' and does not "
                    "accept 'train_params'; remove it."
                ),
            }
        )
    if check_projection and not meta.supports_projection:
        errors.append(
            {
                "variable": variable,
                "loc": method_loc,
                "message": (
                    f"Method '{method}' does not support projection onto 'sim'."
                ),
            }
        )
    errors += _find_error(variable, method_loc, check_available, get_method(method))
    if not errors:
        sources = [(prefix, entry)]
        if override is not None:
            sources.insert(0, (["correction", variable], override))
        errors += _validate_params(method, sources, variable=variable, specs=specs)
    return errors


def _validate_post_steps(
    post_steps: list[PostConfig],
    *,
    prefix: list[Any],
    variable: str | None,
    specs: dict[str, VariableSpec],
) -> list[dict]:
    """Validate every post-processing step under `prefix`."""
    errors: list[dict] = []
    for idx, step in enumerate(post_steps):
        loc = [*prefix, "post", idx, "method"]
        if step.method not in METHOD_META_BY_NAME:
            errors.append(
                {
                    "variable": variable,
                    "loc": loc,
                    "message": f"Method '{step.method}' is not registered. Valid methods: {sorted(METHOD_META_BY_NAME)}.",
                }
            )
        elif METHOD_META_BY_NAME[step.method].family != "post":
            errors.append(
                {
                    "variable": variable,
                    "loc": loc,
                    "message": (
                        f"Post-step method '{step.method}' must have family "
                        f"'post', got '{METHOD_META_BY_NAME[step.method].family}'."
                    ),
                }
            )
        else:
            errors += _find_error(
                variable, loc, check_available, get_method(step.method)
            )
            errors += _validate_params(
                step.method, [(loc[:-1], step)], variable=variable, specs=specs
            )
    return errors


def _check_output_path(cfg: PipelineConfig) -> None:
    """Raise ValueError if the output path is unusable or NetCDF outputs cannot be written."""
    out_path = Path(cfg.output.path)
    if out_path.exists() and not out_path.is_dir():
        raise ValueError(f"Output path exists and is not a directory: {out_path}")
    writes_netcdf = "netcdf" in cfg.resolved_output_formats()
    writes_adj_artifact = "adj" in cfg.output.resolved_artifacts()
    methods = {v: cfg.spec(v).method for v in cfg.variables}
    methods |= {v: target.method for target in cfg.targets or [] for v in target.variables}
    for v, method in methods.items():  # each variable gets a folder of its name
        meta = METHOD_META_BY_NAME.get(method)
        writes_adj = (
            writes_adj_artifact
            and meta is not None
            and meta.family == "train_adjust"
        )
        if writes_adj or writes_netcdf:
            check_netcdf_path(out_path / v)


def _semantic_errors(cfg: PipelineConfig) -> list[dict]:
    """Checks the schema alone cannot do: registered methods, existing inputs."""
    errors: list[dict] = []
    if cfg.targets is None:
        for v in cfg.variables:
            specs = {v: cfg.spec(v)}
            method = specs[v].method
            entry = cfg.correction.get(v) or CorrectionConfig()
            meta = METHOD_META_BY_NAME.get(method)
            errors.extend(
                _validate_method_entry(
                    method,
                    prefix=["correction", v],
                    variable=v,
                    specs=specs,
                    entry=entry,
                    check_projection=False,
                    min_vars_hint=(
                        f"Method '{method}' requires at least {meta.min_vars} "
                        "variables and needs 'targets:'."
                        if meta is not None
                        else None
                    ),
                )
            )
            errors.extend(
                _validate_post_steps(
                    entry.post, prefix=["correction", v], variable=v, specs=specs
                )
            )
    else:
        for idx, target in enumerate(cfg.targets):
            target_var = target.variables[0] if len(target.variables) == 1 else None
            specs = {v: cfg.spec(v) for v in target.variables}
            prefix: list[Any] = ["targets", idx]
            errors.extend(
                _validate_method_entry(
                    target.method,
                    prefix=prefix,
                    variable=target_var,
                    specs=specs,
                    entry=target,
                    check_projection=True,
                    override=cfg.correction.get(target_var) if target_var else None,
                )
            )
            errors.extend(
                _validate_post_steps(
                    target.post, prefix=prefix, variable=target_var, specs=specs
                )
            )

    errors += _find_unit_errors(cfg)
    errors += _find_error(None, ["output", "path"], _check_output_path, cfg)
    if cfg.stations is not None:
        errors += _station_errors(cfg.stations)
    if cfg.grid is not None:
        errors += _grid_errors(cfg)

    seen: set[str] = set()
    for v in cfg.variables:
        for which in ("hist", "sim"):
            path = cfg.model.path(which, v)
            if path in seen:
                continue
            seen.add(path)
            if Path(path).is_file():
                errors += _find_error(
                    v, ["model", which], check_netcdf_path, Path(path)
                )
            elif not Path(path).exists():
                errors.append(
                    {
                        "variable": v,
                        "loc": ["model", which],
                        "message": f"Path not found: {path}",
                    }
                )
    return errors


_WARNING_LOC = {"low": ["stations"], "short_period": ["periods", "calibration"]}


def _data_checks(cfg: PipelineConfig) -> tuple[list[dict], list[dict]]:
    """Read the station data of each variable and run the coverage checks.

    Only the station files are read (seconds), never the model files, so a
    form can show which stations are too sparse before a long run starts.
    Returns (errors, warnings).
    """
    errors: list[dict] = []
    warnings: list[dict] = []
    for v in cfg.variables:
        qa: list[QACheck] = []
        check_replaced_correction(cfg, v, qa)
        if cfg.stations is not None:  # a gridded reference is checked when it runs
            try:  # boundary: io
                ref = load_station_variable(cfg.stations, v, cfg.spec(v).units, qa)
            except (OSError, ValueError) as exc:
                errors.append({"variable": v, "loc": ["variables"], "message": str(exc)})
                continue
            check_coverage(
                ref,
                cfg.periods.calibration,
                qa,
                name=v,
                min_coverage=cfg.periods.min_coverage,
            )
        for check in qa:
            if check.status == "warn":
                kind = check.name.rsplit(":", 1)[-1]
                if kind == "correction_ignored":
                    loc = ["correction", v]
                else:
                    loc = _WARNING_LOC.get(kind, ["stations"])
                warnings.append(
                    {
                        "variable": v,
                        "loc": loc,
                        "name": check.name,
                        "message": check.message,
                        "context": check.context,
                    }
                )
    return errors, warnings


def validate_config_file(path: str | Path) -> dict:
    """Check a config without running it: schema, method names, input paths,
    then -- if those are fine -- the station data of every variable.

    Every problem is reported, not just the first, so a form can highlight
    all of them at once. Returns
        {"valid": bool, "variables": [name, ...],
         "errors":   [{"variable": name | None, "loc": [...], "message": str}],
         "warnings": [{"variable": name, "loc": [...], "name": str,
                       "message": str, "context": {...}}]}
    where `loc` is the path to the offending field, e.g. ["model", "hist"].
    Warnings (e.g. stations with too few calibration days) do not make the
    config invalid.
    """
    try:  # boundary: parse
        raw = load_config_file(path)
    except ValueError as exc:
        return {
            "valid": False,
            "variables": [],
            "errors": [{"variable": None, "loc": [], "message": str(exc)}],
            "warnings": [],
        }

    listed = raw.get("variables")
    names = [str(v) for v in listed] if isinstance(listed, list) else []
    custom = raw.get("custom_variables")
    known_variables = set(VARIABLES) | (
        {str(name) for name in custom} if isinstance(custom, dict) else set()
    )
    try:  # boundary: parse
        cfg = load_config(raw)
    except ValidationError as exc:
        return {
            "valid": False,
            "variables": names,
            "errors": _pydantic_errors(exc, known_variables),
            "warnings": [],
        }

    errors = _semantic_errors(cfg)
    warnings: list[dict] = []
    if not errors:
        errors, warnings = _data_checks(cfg)
    return {
        "valid": not errors,
        "variables": [str(v) for v in cfg.variables],
        "errors": errors,
        "warnings": warnings,
    }


# --- inspect ----------------------------------------------------------------

_RASTER_SUFFIXES = {".nc", ".nc4", ".netcdf", ".zarr"}


def _is_raster(p: Path) -> bool:
    if p.suffix.lower() in _RASTER_SUFFIXES:
        return True
    return p.is_dir() and any(
        (p / marker).exists() for marker in (".zgroup", "zarr.json")
    )


def _time_info(t: xr.DataArray) -> dict | None:
    """Range of a time coordinate, or None when it is empty or holds no dates."""
    times = xr.DataArray(np.ravel(t.values), dims="time")
    if not times.size or not isinstance(
        times.to_index(), (pd.DatetimeIndex, xr.CFTimeIndex)
    ):
        return None
    return {
        "start": times.isel(time=0).dt.strftime("%Y-%m-%d").item(),
        "end": times.isel(time=-1).dt.strftime("%Y-%m-%d").item(),
        "n": int(times.size),
        "calendar": getattr(times.dt, "calendar", "standard"),
    }


def _inspect_raster(p: Path) -> dict:
    is_zarr = p.is_dir()
    if not is_zarr:
        check_netcdf_path(p)
    with xr.open_zarr(p) if is_zarr else xr.open_dataset(p) as ds:
        return {
            "kind": "raster",
            "path": str(p),
            "format": "zarr" if is_zarr else "netcdf",
            "variables": [
                {
                    "name": str(name),
                    "dims": [str(d) for d in var.dims],
                    "shape": [int(s) for s in var.shape],
                    "units": var.attrs.get("units"),
                    "long_name": var.attrs.get("long_name"),
                }
                for name, var in ds.data_vars.items()
            ],
            "coords": {
                str(n): {"dims": [str(d) for d in c.dims], "size": int(c.size)}
                for n, c in ds.coords.items()
            },
            "time": _time_info(ds["time"]) if "time" in ds.coords else None,
        }


def _inspect_table(p: Path) -> dict:
    df = pd.read_csv(p)
    info: dict[str, Any] = {
        "kind": "table",
        "path": str(p),
        "columns": [str(c) for c in df.columns],
        "n_rows": len(df),
        "time": None,
    }
    date_col = next(
        (c for c in df.columns if str(c).strip().lower() in ("date", "time")), None
    )
    if date_col is not None:
        t = pd.to_datetime(df[date_col], errors="coerce").dropna()
        if len(t):
            info["time"] = {
                "start": t.min().strftime("%Y-%m-%d"),
                "end": t.max().strftime("%Y-%m-%d"),
                "n": len(t),
                "calendar": "standard",
            }
    return info


def _inspect_station_folder(p: Path) -> dict:
    files = sorted(p.glob("*.csv"))
    return {
        "kind": "station_folder",
        "path": str(p),
        "n_files": len(files),
        "stations": [f.stem for f in files],
        "sample": _inspect_table(files[0]) if files else None,
    }


def inspect_path(path: str | Path) -> dict:
    """Describe a data file or folder so a user can fill in the config.

    Raster (.nc / .zarr): variables with dims, units; coords; time range.
    Table (.csv): columns, row count, time range of a 'date' (or 'time') column.
    Folder of .csv (one file per station): file names + one sample file.
    Raises FileNotFoundError / ValueError for a missing or unsupported path.
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Path not found: {p}")
    if _is_raster(p):
        return _inspect_raster(p)
    if p.is_dir():
        return _inspect_station_folder(p)
    if p.suffix.lower() == ".csv":
        return _inspect_table(p)
    raise ValueError(
        f"Unsupported file type: {p.name!r}. Expected .nc, .zarr, .csv or a folder of .csv files."
    )


# --- run --------------------------------------------------------------------

_STATUSES = ("pass", "warn", "fail")


def _summary(
    out: dict | None, manifest: Path | None, *, error: str | None = None
) -> dict:
    qa = out["qa"] if out else []
    counts = {s: sum(1 for c in qa if c.status == s) for s in _STATUSES}
    if (
        manifest is not None
    ):  # the manifest is authoritative: it includes write failures
        variables = {
            n: v["status"]
            for n, v in json.loads(manifest.read_text(encoding="utf-8"))[
                "variables"
            ].items()
        }
    elif out:
        variables = out.get("variable_statuses") or {
            n: ("ok" if r is not None else "failed") for n, r in out["results"].items()
        }
    else:
        variables = {}

    if out and out.get("cancelled"):
        exit_code, status = 130, "cancelled"
    elif error is not None:
        exit_code, status = 2, "error"
    else:
        exit_code = 0 if counts["fail"] == 0 else 1
        status = "ok" if exit_code == 0 else "failed"

    return {
        "status": status,
        "exit_code": exit_code,
        "error": error,
        "run_dir": str(manifest.parent) if manifest else None,
        "manifest": str(manifest) if manifest else None,
        "variables": variables,
        "counts": counts,
        "qa": [c.as_dict() for c in qa],
    }


def run_config_file(
    path: str | Path,
    on_event: EventHandler | None = None,
    *,
    control: RunControl | None = None,
) -> dict:
    """Run every variable of a config file and write the outputs.

    Cancellation preserves fully computed variables, discards the active one,
    and returns status 'cancelled' / exit code 130. Unstarted variables are 'skipped'.

    Returns {"status": "ok" | "failed" | "error" | "cancelled", "exit_code": 0 | 1 | 2 | 130,
             "error": str | None, "run_dir", "manifest", "variables": {name: status},
             "counts": {"pass", "warn", "fail"}, "qa": [check, ...]}.
    exit_code 2 / status "error" means the run could not start (invalid
    config, or its output folder could not be created); 1 means it ran with failures.
    """
    control = control or RunControl()
    if on_event is not None:
        control.on_event = on_event
    emit = control.emit
    try:  # boundary: orchestration
        raw = load_config_file(path)
        # The whole config is validated before any variable is computed;
        # pydantic's ValidationError is a ValueError.
        cfg = load_config(raw)
        _check_output_path(cfg)
        out = run_pipeline(cfg, control=control)
    except ValueError as exc:
        return _summary(None, None, error=str(exc))

    n_before = len(out["qa"])
    try:  # boundary: io
        # Retry persistence once after a direct KeyboardInterrupt from a library
        # caller. The CLI defers its first SIGINT and bypasses this on forced exit.
        try:  # boundary: process
            manifest = write_run(out, cfg.output, config=raw, control=control)
        except KeyboardInterrupt:
            control.request_cancel()
            out["cancelled"] = True
            emit(
                {
                    "event": "run_cancelled",
                    "variable": None,
                    "message": "Saving completed variables after interruption.",
                }
            )
            manifest = write_run(out, cfg.output, config=raw, control=control)
        out["cancelled"] = out.get("cancelled", False) or control.cancelled
        if out["cancelled"]:
            saved = json.loads(manifest.read_text(encoding="utf-8"))
            if saved.get("status") != "cancelled":
                saved["status"] = "cancelled"
                manifest.write_text(
                    json.dumps(saved, indent=2, allow_nan=False), encoding="utf-8"
                )
    except OSError as exc:
        out["cancelled"] = out.get("cancelled", False) or control.cancelled
        return _summary(out, None, error=f"Cannot save the run outputs: {exc}")

    for check in out["qa"][n_before:]:  # failures raised while writing
        emit(
            {
                "event": "qa",
                "variable": check.context.get("variable"),
                "check": check.as_dict(),
            }
        )
    return _summary(out, manifest)
