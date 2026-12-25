"""Tests for regrid.py: each method checked against fields with a known answer."""

from __future__ import annotations

from typing import get_args

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from bcflow.config_schema import RegridMethod
from bcflow.qa import QACheck
from bcflow.regrid import (
    METHODS,
    TargetGrid,
    check_model_extent,
    regrid_to_points,
)

TIME = pd.date_range("2000-01-01", periods=2)
# a coarse global model grid, 0..360, and a fine regional target in -180..180
SRC_LAT = np.linspace(-88.6, 88.6, 128)
SRC_LON = np.arange(0, 360, 1.40625)


def _source(field: np.ndarray, lat=SRC_LAT, lon=SRC_LON) -> xr.DataArray:
    return xr.DataArray(
        np.broadcast_to(field, (TIME.size, *field.shape)).copy(),
        dims=("time", "lat", "lon"),
        coords={"time": TIME, "lat": lat, "lon": lon},
        attrs={"units": "mm d-1"},
    )


def _target(lat: np.ndarray, lon: np.ndarray) -> TargetGrid:
    iy, ix = np.meshgrid(np.arange(lat.size), np.arange(lon.size), indexing="ij")
    return TargetGrid(lat, lon, iy.ravel(), ix.ravel())


FINE = _target(np.arange(8.05, 24, 0.1), np.arange(100.05, 112, 0.1))


def test_method_names_match_the_schema():
    assert set(get_args(RegridMethod)) == set(METHODS)


@pytest.mark.parametrize("method", METHODS)
def test_constant_field_is_kept_by_every_method(method):
    out = regrid_to_points(
        _source(np.full((128, 256), 5.0)),
        FINE,
        [],
        method=method,
        source_label="pr:hist",
    )
    np.testing.assert_allclose(out.values, 5.0, atol=1e-9)
    assert out.dims == ("time", "station") and out.sizes["station"] == FINE.size


@pytest.mark.parametrize("method", ["bilinear", "bicubic", "patch"])
def test_linear_field_is_exact_for_interpolating_methods(method):
    la, lo = np.meshgrid(SRC_LAT, SRC_LON, indexing="ij")
    out = regrid_to_points(
        _source(2 * la + 0.5 * lo), FINE, [], method=method, source_label="pr:hist"
    )
    truth = 2 * FINE.point_lat + 0.5 * FINE.point_lon
    np.testing.assert_allclose(out.isel(time=0).values, truth, atol=1e-8)


def test_nearest_takes_the_closest_source_value():
    la, lo = np.meshgrid(SRC_LAT, SRC_LON, indexing="ij")
    got_lat = regrid_to_points(
        _source(la), FINE, [], method="nearest", source_label="pr:hist"
    )
    got_lon = regrid_to_points(
        _source(lo), FINE, [], method="nearest", source_label="pr:hist"
    )
    # brute force: the closest source centre along each axis
    want_lat = SRC_LAT[
        np.abs(SRC_LAT[None, :] - FINE.point_lat[:, None]).argmin(axis=1)
    ]
    want_lon = SRC_LON[
        np.abs(SRC_LON[None, :] - FINE.point_lon[:, None]).argmin(axis=1)
    ]
    np.testing.assert_allclose(got_lat.isel(time=0).values, want_lat)
    np.testing.assert_allclose(got_lon.isel(time=0).values, want_lon)


def test_idw_lies_between_its_neighbours_and_hits_exact_points():
    la, lo = np.meshgrid(SRC_LAT, SRC_LON, indexing="ij")
    field = np.sin(np.radians(la)) * 10 + lo / 100
    on_centre = _target(SRC_LAT[60:62], SRC_LON[70:72])
    out = regrid_to_points(
        _source(field), on_centre, [], method="idw", source_label="pr:hist"
    )
    np.testing.assert_allclose(
        out.isel(time=0).values, field[60:62, 70:72].ravel(), atol=1e-9
    )


def test_idw_reads_numbers_written_as_text():
    source, target = _source(np.outer(SRC_LAT, SRC_LON)), FINE.block(0, 5)
    number, text = (
        regrid_to_points(
            source, target, [], method="idw", params=params, source_label="pr:hist"
        )
        for params in ({"neighbours": 3, "power": 1}, {"neighbours": "3.0", "power": "1"})
    )
    xr.testing.assert_identical(number, text)


def test_conservative_keeps_the_area_mean_from_fine_to_coarse():
    fine_lat, fine_lon = np.arange(10.05, 20, 0.1), np.arange(100.05, 110, 0.1)
    rain = np.random.default_rng(0).gamma(1.0, 5.0, (fine_lat.size, fine_lon.size))
    coarse = _target(np.arange(10.5, 20, 1.0), np.arange(100.5, 110, 1.0))

    out = regrid_to_points(
        _source(rain, fine_lat, fine_lon),
        coarse,
        [],
        method="conservative",
        source_label="pr:hist",
    )

    area_fine = np.cos(np.radians(fine_lat))[:, None] * np.ones(fine_lon.size)
    area_coarse = np.cos(np.radians(coarse.point_lat))
    mean_fine = (rain * area_fine).sum() / area_fine.sum()
    mean_coarse = (out.isel(time=0).values * area_coarse).sum() / area_coarse.sum()
    assert mean_coarse == pytest.approx(mean_fine, rel=1e-3)


def test_missing_source_cells_are_skipped_not_spread():
    field = np.full((128, 256), 3.0)
    field[70:74, 70:80] = np.nan  # a hole in the model (e.g. a land-sea mask)
    target = _target(np.array([SRC_LAT[71] + 0.3]), np.array([SRC_LON[75] + 0.3]))
    qa: list[QACheck] = []

    out = regrid_to_points(
        _source(field), target, qa, method="bilinear", source_label="pr:hist"
    )

    assert bool(out.isnull().all())  # inside the hole: no value invented
    assert qa[-1].status == "warn" and qa[-1].context["empty"] == 1


def test_target_longitudes_west_of_greenwich_match_a_0_360_grid():
    la, lo = np.meshgrid(SRC_LAT, SRC_LON, indexing="ij")
    target = _target(np.array([0.0]), np.array([-60.0]))  # = 300 E
    out = regrid_to_points(
        _source(lo + 0 * la), target, [], method="bilinear", source_label="pr:hist"
    )
    assert float(out.isel(time=0, station=0)) == pytest.approx(300.0)


def test_unknown_method_is_rejected():
    with pytest.raises(ValueError, match="Unknown regrid method"):
        regrid_to_points(
            _source(np.zeros((128, 256))),
            FINE,
            [],
            method="spline",
            source_label="pr:hist",
        )


def test_conservative_leaves_cells_outside_the_model_empty():
    """They used to get 0.0: a model that says it never rains there."""
    src = _source(np.full((5, 5), 5.0), np.arange(10.0, 15), np.arange(100.0, 105))
    qa: list[QACheck] = []
    out = regrid_to_points(
        src,
        _target(np.array([12.0, 20.0]), np.array([102.0])),
        qa,
        method="conservative",
        source_label="pr:hist",
    )
    np.testing.assert_array_equal(out.isel(time=0).values, [5.0, np.nan])
    assert (qa[-1].status, qa[-1].context["empty"]) == ("warn", 1)


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("shape", [(1, 4), (4, 1), (1, 1), (2, 4), (4, 2), (2, 2)])
def test_model_of_few_rows_or_columns_keeps_a_constant_field(shape, method):
    """300 K became 289 with 'patch' and two rows, or 0 with 'bicubic' on a single row."""
    ny, nx = shape
    source = _source(np.full(shape, 300.0), 10.0 + np.arange(ny), 105.0 + np.arange(nx))
    target = _target(np.array([9.8, 10.0, 10.3]), np.array([104.8, 105.0, 105.3]))
    out = regrid_to_points(source, target, [], method=method, source_label="tmax:hist")
    np.testing.assert_allclose(out.isel(time=0), 300.0)


@pytest.mark.parametrize("method", sorted(set(METHODS) - {"idw"}))  # reads other rows too
def test_one_row_or_column_counts_like_a_model_of_equal_ones(method):
    line = np.array([[21.0, 24.0, 22.0, 25.0, 23.0]])
    lat, lon = 8.0 + np.arange(5), 105.0 + np.arange(5)
    target = _target(np.array([9.8, 10.0, 10.3]), np.array([106.8, 107.0, 107.4]))

    def regrid(field, lat, lon):
        source = _source(field, lat, lon)
        return regrid_to_points(source, target, [], method=method, source_label="tmax:hist")

    equal_rows = np.repeat(line, 5, axis=0)
    xr.testing.assert_allclose(regrid(line, lat[[2]], lon), regrid(equal_rows, lat, lon))
    xr.testing.assert_allclose(regrid(line.T, lat, lon[[2]]), regrid(equal_rows.T, lat, lon))


def test_target_cells_outside_the_model_grid_are_counted():
    src = _source(np.zeros((5, 5)), np.arange(10.0, 15), np.arange(100.0, 105))
    # 9.5 is within one grid step of the edge, as for stations.
    target = _target(np.array([9.5, 12.0, 16.0]), np.array([102.0, 107.0]))
    qa: list[QACheck] = []
    check_model_extent(src, target, qa, source_label="tmax:hist")
    [check] = qa
    assert (check.name, check.status) == ("regrid:tmax:hist:outside_grid", "warn")
    assert check.context["n_outside"] == 4  # the row at 16, the column at 107


@pytest.mark.parametrize(
    ("rows", "cols"), [(slice(2, 3), slice(None)), (slice(None), slice(2, 3))]
)
def test_cells_far_from_a_model_of_one_row_or_column_are_counted(rows, cols):
    lat, lon = np.arange(10.0, 15)[rows], np.arange(100.0, 105)[cols]
    src = _source(np.zeros((lat.size, lon.size)), lat, lon)
    target = _target(np.array([11.5, 12.0, 14.5]), np.array([101.5, 102.0, 104.5]))
    qa: list[QACheck] = []
    check_model_extent(src, target, qa, source_label="tmax:hist")
    [check] = qa
    assert check.context["n_outside"] == 3  # those at 14.5, or at 104.5


def test_a_global_model_covers_every_cell():
    src = _source(np.zeros((128, 256)))
    target = _target(np.array([-89.9, 0.0, 89.9]), np.array([-179.9, -0.1, 0.0, 179.9]))
    qa: list[QACheck] = []
    check_model_extent(src, target, qa, source_label="tmax:hist")
    assert qa == []


@pytest.mark.parametrize("falling", [False, True])
@pytest.mark.parametrize("west", [0.0, -180.0])
@pytest.mark.parametrize("method", METHODS)
def test_global_grids_match_wherever_their_longitudes_start(method, west, falling):
    """conservative gave no rain in half of a -180..180 grid under a 0..360 model."""
    lat, east = np.arange(-4.0, 5, 2), np.arange(1.0, 360, 2)
    field = np.tile(np.cos(np.radians(west + east)), (lat.size, 1))
    target_lon = (-180.0 - west + east)[:: -1 if falling else 1]
    target = _target(lat, target_lon)
    out = regrid_to_points(
        _source(field, lat, west + east), target, [], method=method, source_label="pr:hist"
    )
    np.testing.assert_allclose(
        out.isel(time=0), np.cos(np.radians(target.point_lon)), atol=1e-3
    )


def test_conservative_keeps_the_mean_of_cells_wider_than_the_seam():
    lat, lon = np.arange(-4.0, 5, 2), np.arange(1.0, 360, 2)
    rain = np.random.default_rng(0).gamma(2.0, 4.0, lon.size)
    target = _target(np.array([0.0]), np.arange(0.0, 360, 20))
    out = regrid_to_points(
        _source(np.tile(rain, (lat.size, 1)), lat, lon),
        target,
        [],
        method="conservative",
        source_label="pr:hist",
    )
    # The cell at 0 covers 350..10: the last 5 columns of the model and its first 5.
    expected = np.roll(rain, 5).reshape(18, 10).mean(axis=1)
    np.testing.assert_allclose(out.isel(time=0), expected)


def test_extra_model_dimension_is_dropped_or_named():
    src = _source(np.full((5, 5), 5.0), np.arange(10.0, 15), np.arange(100.0, 105))
    target = _target(np.array([12.0]), np.array([102.0]))
    options = {"method": "bilinear", "source_label": "pr:hist"}
    out = regrid_to_points(src.expand_dims(height=[2.0]), target, [], **options)
    assert float(out.isel(time=0, station=0)) == 5.0
    with pytest.raises(ValueError, match="pr:hist has extra dimension.*member"):
        regrid_to_points(src.expand_dims(member=[1, 2]), target, [], **options)
