"""Read the inputs of one variable: station series and model files.

Station data use the swat-preprocessing (swatprep) layout, so the same
folder serves both tools:

    weather_stations.csv        id,name,lat,lon,elev
                                ST001,StationA,15.5,105.2,120
    weather/ST001.csv           date,precip,tmax,tmin
                                2000-01-01,0.0,31.2,22.4

Headers are read without case or surrounding spaces, and LONG / LONGITUDE /
LATITUDE / ELEVATION are accepted (as swatprep/core/weather.py does).

Error convention, as in swatprep: a station whose file or column is missing
is skipped with a 'warn'; if no station is left, a 'fail' is recorded and
an error raised, because an empty array fails far less clearly inside xsdba.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NoReturn

import numpy as np
import pandas as pd
import xarray as xr
from xsdba.units import str2pint

from .config_schema import GridReferenceConfig, ModelConfig, StationsConfig, _span
from .grouping import drop_extra_dims, resolve_latlon_dims
from .qa import QACheck
from .regrid import TargetGrid
from .variables import VARIABLES

_REQUIRED_META = ("id", "name", "lat", "lon")
_META_ALIASES = {
    "long": "lon",
    "longitude": "lon",
    "latitude": "lat",
    "elevation": "elev",
}
_TIME_NAMES = ("time", "t", "date", "valid_time")


def _column(name: str) -> str:
    key = str(name).strip().lower()
    return _META_ALIASES.get(key, key)


def load_station_metadata(stations: StationsConfig) -> pd.DataFrame:
    """The metadata table, indexed by station id (text), with name, lat, lon."""
    path = Path(stations.metadata)
    meta = pd.read_csv(path, dtype=str, encoding="utf-8-sig", skipinitialspace=True)
    meta.columns = [_column(c) for c in meta.columns]
    missing = [c for c in _REQUIRED_META if c not in meta.columns]
    if missing:
        raise ValueError(
            f"{path.name}: missing column(s) {missing} (found: {list(meta.columns)}); "
            "expected id,name,lat,lon[,elev]."
        )
    for col in ("id", "name"):
        meta[col] = meta[col].str.strip()
    blank = meta["id"].isna() | (meta["id"] == "")
    if blank.any():
        rows = [int(n) + 2 for n in np.flatnonzero(blank)]  # as shown by a spreadsheet
        raise ValueError(f"{path.name}: no id in row(s) {rows[:5]}.")
    for col, low, high in (("lat", -90, 90), ("lon", -180, 360)):
        values = pd.Series(
            pd.to_numeric(meta[col].str.strip(), errors="coerce"),
            index=meta.index,
            dtype=float,
        )
        bad = meta.loc[values.isna(), "id"].tolist()
        if bad:
            raise ValueError(
                f"{path.name}: {col} is not a number for station(s) {bad[:5]}."
            )
        bad = meta.loc[~values.between(low, high), "id"].tolist()
        if bad:
            raise ValueError(
                f"{path.name}: {col} is outside {low}..{high} for station(s) {bad[:5]}; "
                "are the lat and lon columns swapped?"
            )
        meta[col] = values
    duplicated = sorted(meta.loc[meta["id"].duplicated(), "id"].unique())
    if duplicated:
        raise ValueError(
            f"{path.name}: station id(s) listed more than once: {duplicated[:5]}."
        )
    return meta.set_index("id")


def station_file(stations: StationsConfig, station_id: str, name: str) -> Path:
    pattern = stations.file_pattern.replace("{id}", station_id).replace("{name}", name)
    return Path(stations.data_dir) / pattern


def _read_station_table(path: Path) -> pd.DataFrame:
    """One station's CSV, with lower-case column names."""
    df = pd.read_csv(path, encoding="utf-8-sig", skipinitialspace=True)
    if not isinstance(df.index, pd.RangeIndex):
        # pandas took the first column(s) for row labels, so every column is shifted.
        raise ValueError(
            "rows have more values than the header has columns; write decimals with '.' "
            "and end no row with a comma."
        )
    df.columns = [str(c).strip().lower() for c in df.columns]
    return df


def _read_dates(column: pd.Series) -> pd.DatetimeIndex:
    if column.dtype.kind in "iuf":  # 20010131, which pandas takes for time since 1970
        column = column.map("{:.0f}".format, na_action="ignore")
    dates = pd.to_datetime(column, errors="coerce")
    bad = column[dates.isna() & column.notna()]
    if len(bad):
        raise ValueError(
            f"cannot read the date {str(bad.iloc[0])!r}; write dates as YYYY-MM-DD."
        )
    return pd.DatetimeIndex(dates, name="time")


def load_station_variable(
    stations: StationsConfig, variable: str, units: str, qa: list[QACheck]
) -> xr.DataArray:
    """(time, station) observations of `variable`, with lat/lon per station."""
    meta = load_station_metadata(stations)
    series: dict[str, pd.Series] = {}
    no_file: list[str] = []
    no_column: list[str] = []
    no_date: dict[str, int] = {}
    not_numeric: dict[str, int] = {}
    example = ""

    for sid, row in meta.iterrows():
        path = station_file(stations, str(sid), str(row["name"]))
        if not path.is_file():
            no_file.append(str(sid))
            continue
        try:  # boundary: parse
            df = _read_station_table(path)
            if "date" not in df.columns or variable not in df.columns:
                no_column.append(str(sid))
                continue
            index = _read_dates(df["date"])
        except ValueError as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
        values = np.asarray(pd.to_numeric(df[variable], errors="coerce"), dtype=float)
        text = df.loc[np.isnan(values) & df[variable].notna(), variable]
        if len(text):
            not_numeric[str(sid)] = len(text)
            example = example or str(text.iloc[0])
        undated = int((index.isna() & ~np.isnan(values)).sum())
        if undated:
            no_date[str(sid)] = undated
        series[str(sid)] = (
            pd.Series(values, index=index).groupby(level=0).first().sort_index()
        )

    _warn_skipped(
        qa,
        variable,
        "missing_file",
        no_file,
        f"no file matching '{stations.file_pattern}'",
    )
    _warn_skipped(
        qa, variable, "missing_column", no_column, f"no 'date' or '{variable}' column"
    )

    for kind, counts, problem in (
        ("no_date", no_date, "without a date; they are left out"),
        (
            "not_numeric",
            not_numeric,
            f"that are not numbers, e.g. {example!r}; they count as missing. Write "
            "decimals with '.'",
        ),
    ):
        if counts:
            listed = ", ".join(f"{s} ({n})" for s, n in list(counts.items())[:10])
            qa.append(
                QACheck(
                    name=f"stations:{variable}:{kind}",
                    status="warn",
                    message=(
                        f"{len(counts)} station(s) have '{variable}' values {problem}: "
                        f"{listed}."
                    ),
                    context={"variable": variable, "stations": counts},
                )
            )

    if not series:
        qa.append(
            QACheck(
                name=f"stations:{variable}:none_loaded",
                status="fail",
                message=(
                    f"No station has '{variable}' data in {stations.data_dir} "
                    f"(file_pattern '{stations.file_pattern}')."
                ),
                context={"variable": variable},
            )
        )
        raise ValueError(
            f"No station data for '{variable}' -- see QACheck 'stations:{variable}:none_loaded'."
        )

    wide = pd.DataFrame(series)
    ids = [str(c) for c in wide.columns]
    data = wide.to_numpy(float)
    # No built-in variable can reach -99, so -99, -99.9, -999... are missing-value codes.
    # A custom variable (e.g. a level) may really be that low: only warn on exactly -99.
    builtin = variable in VARIABLES
    coded = data <= -99 if builtin else data == -99
    sentinel = [s for s, hit in zip(ids, coded.any(axis=0), strict=True) if hit]
    if sentinel and builtin:
        message = (
            f"{len(sentinel)} station(s) contain a missing-value code (-99 or lower) in "
            f"'{variable}'; leave the cell empty when a value is missing: {sentinel[:10]}"
        )
        qa.append(
            QACheck(
                name=f"stations:{variable}:minus_99",
                status="fail",
                message=message,
                context={"variable": variable, "stations": sentinel},
            )
        )
        raise ValueError(message)
    if sentinel:
        qa.append(
            QACheck(
                name=f"stations:{variable}:minus_99",
                status="warn",
                message=(
                    f"{len(sentinel)} station(s) contain -99 in '{variable}', a common missing-value code; "
                    f"it is used as a real value. Leave the cell empty if it means missing: {sentinel[:10]}"
                ),
                context={"variable": variable, "stations": sentinel},
            )
        )
    qa.append(
        QACheck(
            name=f"stations:{variable}:loaded",
            status="pass",
            message=f"Loaded '{variable}' for {len(ids)} station(s).",
            context={"variable": variable, "n_stations": len(ids)},
        )
    )
    return xr.DataArray(
        data,
        dims=("time", "station"),
        coords={
            "time": wide.index,
            "station": ids,
            "name": ("station", meta.loc[ids, "name"].to_numpy(str)),
            "lat": ("station", meta.loc[ids, "lat"].to_numpy(float)),
            "lon": ("station", meta.loc[ids, "lon"].to_numpy(float)),
        },
        attrs={"units": units},
        name=variable,
    )


def _warn_skipped(
    qa: list[QACheck], variable: str, kind: str, ids: list[str], why: str
) -> None:
    if ids:
        qa.append(
            QACheck(
                name=f"stations:{variable}:{kind}",
                status="warn",
                message=f"{len(ids)} station(s) skipped for '{variable}' ({why}): {ids[:10]}",
                context={"variable": variable, "stations": ids},
            )
        )


def _can_write_netcdf(path: Path) -> bool:
    try:  # boundary: io
        xr.Dataset().to_netcdf(path)
    except OSError:
        return False
    return True


@lru_cache
def _can_open_unicode_paths() -> bool:
    """False if the NetCDF library fails on a path with accents that Python can write.

    On Windows it often does. Where no temporary file can be made, nothing is known: True.
    """
    try:  # boundary: io
        with TemporaryDirectory() as root:
            # A folder, because a file would be written under a garbled name without an error.
            path = Path(root) / "\u00e9" / "x.nc"
            path.parent.mkdir()
            path.write_bytes(bytes(10_000))  # more than an empty NetCDF file takes
            return _can_write_netcdf(path)
    except OSError:
        return True


def check_netcdf_path(path: Path) -> None:
    """Raise ValueError for a NetCDF path this computer cannot open or write.

    The library itself says "file not found" or "permission denied", or fails only
    after everything is computed.
    """
    full = path.absolute()  # xarray opens the absolute path, so every folder counts
    if not str(full).isascii() and not _can_open_unicode_paths():
        raise ValueError(
            "The NetCDF library on this computer cannot open a path with non-ASCII "
            f"characters (accents): {full}. Use folder and file names without them."
        )


def _open(path: Path) -> xr.Dataset:
    if path.suffix.lower() == ".zarr" or path.is_dir():
        return xr.open_zarr(path)
    check_netcdf_path(path)
    return xr.open_dataset(path)


def _time_dim(da: xr.DataArray, time_name: str) -> str | None:
    available = {str(n).strip().lower(): str(n) for n in (*da.dims, *da.coords)}
    if time_name != "auto":
        return available.get(time_name.strip().lower())
    return next((available[c] for c in _TIME_NAMES if c in available), None)


def _open_raster_variable(
    source: ModelConfig | GridReferenceConfig,
    variable: str,
    qa: list[QACheck],
    *,
    which: str | None = None,
) -> xr.DataArray:
    """Open a raster variable with a canonical time axis and source-specific QA."""
    is_model = isinstance(source, ModelConfig)
    if isinstance(source, ModelConfig):
        path = Path(source.path(which, variable))  # type: ignore[arg-type]
    else:
        path = Path(source.path)
    file_var = source.var_map[variable]  # type: ignore[index]
    kind = "model" if is_model else "grid"
    label = f"{kind}:{variable}:{which if is_model else 'ref'}"
    context = {"path": str(path)} if is_model else {}
    if not path.exists():
        _fail(
            qa,
            f"{label}:missing_file",
            f"Model {which} file for '{variable}' not found: {path}"
            if is_model
            else f"Reference grid not found: {path}",
            variable,
            context=context,
            error=f"Model {which} file not found: {path}" if is_model else None,
        )
    ds = _open(path)
    if file_var not in ds.data_vars:
        names = sorted(str(v) for v in ds.data_vars)
        _fail(
            qa,
            f"{label}:missing_variable",
            f"{path.name} has no variable '{file_var}' ({kind}.var_map.{variable}). Found: {names}.",
            variable,
            context={**context, "available": names} if is_model else None,
            error=f"'{file_var}' not in {path.name} -- see QACheck '{label}:missing_variable'."
            if is_model
            else None,
        )

    da = ds[file_var]
    time = _time_dim(da, source.time_name)
    if time is None:
        _fail(
            qa,
            f"{label}:time_not_found",
            (
                f"No time axis in '{file_var}' of {path.name} (time_name={source.time_name!r}); "
                f"dims: {[str(d) for d in da.dims]}. Set model.time_name in the config."
            )
            if is_model
            else f"No time axis in '{file_var}' of {path.name}. Set grid.time_name in the config.",
            variable,
            context=context,
            error=f"No time axis in {path.name} -- see QACheck '{label}:time_not_found'."
            if is_model
            else None,
        )
    return da.rename({time: "time"}) if time != "time" else da


def load_model_variable(
    model: ModelConfig, which: str, variable: str, qa: list[QACheck]
) -> xr.DataArray:
    """The model field of `variable` from the hist or sim file, time axis named 'time'."""
    da = _open_raster_variable(model, variable, qa, which=which)
    override = model.units.get(variable)  # type: ignore[call-overload]
    return da.assign_attrs(units=override) if override else da


# --- gridded reference ---------------------------------------------------------


def open_grid_reference(
    grid: GridReferenceConfig, variable: str, qa: list[QACheck]
) -> tuple[xr.DataArray, Hashable, Hashable]:
    """The reference field (time, lat, lon), opened lazily, cut to `grid.region`.

    Returns (data, lat dim, lon dim). Units come from `grid.units` when set,
    otherwise from the file, and must be a unit pint understands -- CDO
    often writes the placeholder "var_unit", which must be overridden.
    """
    label = f"{variable}:ref"
    da = _open_raster_variable(grid, variable, qa)
    path, file_var = Path(grid.path), da.name

    units = grid.units.get(variable) or da.attrs.get("units", "")  # type: ignore[call-overload]
    try:  # boundary: parse
        str2pint(units)
    except Exception:  # noqa: BLE001 -- pint raises several error types for bad strings
        _fail(
            qa,
            f"grid:{label}:bad_units",
            f"'{file_var}' in {path.name} has units {units!r}, which are not a valid unit; "
            f"set grid.units.{variable} in the config (e.g. 'mm d-1' or 'degC').",
            variable,
        )
    da = da.assign_attrs(units=units)

    lat, lon = resolve_latlon_dims(
        da, grid.lat_name, grid.lon_name, qa, source_label=label
    )
    if da[lat].ndim != 1 or da[lon].ndim != 1:
        _fail(
            qa,
            f"grid:{label}:not_regular",
            "The reference grid must have 1-D lat and lon.",
            variable,
        )
    lat_dim, lon_dim = da[lat].dims[0], da[lon].dims[0]
    da = drop_extra_dims(da, ("time", lat_dim, lon_dim), label=label)
    if grid.region is not None:
        la, lo = da[lat].values, da[lon].values
        keep_lat = np.flatnonzero(
            (la >= grid.region.lat[0]) & (la <= grid.region.lat[1])
        )
        keep_lon = np.flatnonzero(
            (lo >= grid.region.lon[0]) & (lo <= grid.region.lon[1])
        )
        if keep_lat.size == 0 or keep_lon.size == 0:
            _fail(
                qa,
                f"grid:{label}:empty_region",
                "grid.region contains no cell of the grid.",
                variable,
            )
        da = da.isel({lat_dim: keep_lat, lon_dim: keep_lon})
    return da.transpose("time", lat_dim, lon_dim), lat, lon


def scan_grid(
    da: xr.DataArray,
    period: tuple[str, str] | None,
    *,
    chunk: int = 365,
    on_progress: Callable[[int, int], None] | None = None,
) -> tuple[np.ndarray, np.ndarray, int]:
    """One pass over the reference, a year at a time, to save memory.

    Returns (cells with any data, valid days per cell in the calibration
    window, number of calendar days in that window). Cells without any
    data (sea, outside the country) are not corrected at all.
    If supplied, on_progress(completed, total) reports time steps before
    processing (completed=0) and after each chunk; exceptions propagate.
    """
    total = da.sizes["time"]
    if on_progress is not None:
        on_progress(0, total)
    index = da.indexes["time"]
    days = pd.DatetimeIndex(
        index if isinstance(index, pd.DatetimeIndex) else index.to_datetimeindex()
    ).floor("D")
    start, end = (days[0], days[-1]) if period is None else _span(period, "calibration")
    window = pd.date_range(start, end, freq="D").floor("D")
    in_window = days.isin(window)
    has_data = np.zeros(da.shape[1:], dtype=bool)
    valid = np.zeros(da.shape[1:], dtype=int)
    for a in range(0, da.sizes["time"], chunk):
        finite = np.isfinite(np.asarray(da.isel(time=slice(a, a + chunk)).values))
        has_data |= finite.any(axis=0)
        valid += finite[in_window[a : a + chunk]].sum(axis=0)
        if on_progress is not None:
            on_progress(min(a + chunk, total), total)
    return has_data, valid, len(window)


def grid_target(
    da: xr.DataArray, lat: Hashable, lon: Hashable, has_data: np.ndarray
) -> TargetGrid:
    """The cells to correct, row by row."""
    iy, ix = np.nonzero(has_data)
    return TargetGrid(
        np.asarray(da[lat].values, float), np.asarray(da[lon].values, float), iy, ix
    )


# Above this size the reference cells are not cached in memory; each block
# then reads its own rows from the file, as before.
_CELL_CACHE_LIMIT = 2 * 1024**3


def read_grid_cells(
    da: xr.DataArray,
    target: TargetGrid,
    *,
    chunk: int = 365,
    on_progress: Callable[[int, int], None] | None = None,
) -> np.ndarray | None:
    """(time, cell) reference values of every target cell, read once.

    Gridded observations are usually stored one time step per chunk (CDO
    writes (1, lat, lon) chunks), so reading a band of rows over all time
    decompresses the whole grid once per day -- for every block. Reading
    whole time steps a year at a time and keeping only the target cells
    costs one pass over the file. Returns None (read per block instead)
    when the cells would take more than 2 GiB. Values keep the file's dtype.
    """
    nt = da.sizes["time"]
    dtype = (
        np.dtype(da.dtype) if np.issubdtype(da.dtype, np.floating) else np.dtype(float)
    )
    if nt * target.size * dtype.itemsize > _CELL_CACHE_LIMIT:
        return None
    out = np.empty((nt, target.size), dtype=dtype)
    for a in range(0, nt, chunk):
        b = min(a + chunk, nt)
        out[a:b] = np.asarray(da.isel(time=slice(a, b)).values)[:, target.iy, target.ix]
        if on_progress is not None:
            on_progress(b, nt)
    return out


def load_grid_points(
    da: xr.DataArray,
    target: TargetGrid,
    variable: str,
    *,
    values: np.ndarray | None = None,
) -> xr.DataArray:
    """(time, station) reference values of the target cells; 'station' holds the cell ids.

    `values` are the cells' series already read by read_grid_cells (in the
    target's order); without them the cells' rows are read from the file.
    """
    if values is not None:
        data = np.asarray(values, dtype=float)
    else:
        lat_dim = da.dims[1]  # rows; opened as (time, lat, lon)
        top, bottom = int(target.iy.min()), int(target.iy.max())
        band = np.asarray(
            da.isel({lat_dim: slice(top, bottom + 1)}).values, dtype=float
        )
        data = band[:, target.iy - top, target.ix]
    return xr.DataArray(
        data,
        dims=("time", "station"),
        coords={
            "time": da["time"].values,
            "station": target.ids,
            "lat": ("station", target.point_lat),
            "lon": ("station", target.point_lon),
        },
        attrs={"units": da.attrs.get("units", "")},
        name=variable,
    )


def intersect_station_arrays(
    arrays: dict[str, xr.DataArray],
) -> tuple[dict[str, xr.DataArray], list[str]]:
    """Inner-align multiple variable ``(time, station)`` DataArrays.

    Returns ``(aligned_by_var, dropped_station_ids)`` preserving the station
    order of the first variable and listing any dropped station IDs in order of
    first appearance.
    """
    if not arrays:
        raise ValueError("arrays must not be empty.")
    names = list(arrays)
    if len(names) == 1:
        return dict(arrays), []
    ordered_stations: list[str] = []
    seen: set[str] = set()
    for da in arrays.values():
        for sid in da["station"].values:
            s = str(sid)
            if s not in seen:
                seen.add(s)
                ordered_stations.append(s)
    aligned_list = xr.align(*(arrays[n] for n in names), join="inner")
    aligned = dict(zip(names, aligned_list, strict=True))
    kept = {str(s) for s in aligned[names[0]]["station"].values}
    dropped = [s for s in ordered_stations if s not in kept]
    return aligned, dropped


def intersect_grid_masks(masks: Sequence[np.ndarray]) -> np.ndarray:
    """Return the boolean intersection of one or more grid ``has_data`` masks."""
    if not masks:
        raise ValueError("masks must not be empty.")
    return np.logical_and.reduce(masks)


def _fail(
    qa: list[QACheck],
    name: str,
    message: str,
    variable: str,
    *,
    context: dict | None = None,
    error: str | None = None,
) -> NoReturn:
    qa.append(
        QACheck(
            name=name,
            status="fail",
            message=message,
            context={"variable": variable, **(context or {})},
        )
    )
    raise ValueError(
        error if error is not None else f"{message} -- see QACheck '{name}'."
    )
