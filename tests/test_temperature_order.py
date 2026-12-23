"""Tests of the tmax/tmin order check made after all targets have run."""

from __future__ import annotations

import numpy as np
import pandas as pd
import xarray as xr

from bcflow.evaluate import check_temperature_order


def _result(values) -> dict:
    values = np.asarray(values, dtype=float)
    return {
        "scen": xr.DataArray(
            values,
            dims=("time", "station"),
            coords={
                "time": pd.date_range("2050-01-01", periods=values.shape[0]),
                "station": [f"s{i}" for i in range(values.shape[1])],
            },
        )
    }


def test_inverted_days_are_reported_as_a_warning():
    tmax = _result([[30.0, 20.0], [30.0, np.nan], [30.0, 25.0]])
    tmin = _result([[20.0, 21.5], [20.0, 20.0], [20.0, 20.0]])
    check = check_temperature_order({"tmax": tmax, "tmin": tmin})
    assert check is not None
    assert (check.name, check.status) == ("consistency:tmax_tmin:inverted", "warn")
    assert check.context["n_inverted"] == 1
    assert check.context["n_compared"] == 5
    assert check.context["max_gap"] == 1.5


def test_ordered_days_pass():
    check = check_temperature_order(
        {"tmax": _result([[30.0]]), "tmin": _result([[20.0]])}
    )
    assert check is not None
    assert (check.name, check.status) == ("consistency:tmax_tmin:ok", "pass")


def test_check_needs_both_variables_and_common_stations():
    tmax = _result([[30.0]])
    other = {"scen": tmax["scen"].assign_coords(station=["elsewhere"])}
    assert check_temperature_order({"tmax": tmax}) is None
    assert check_temperature_order({"tmax": tmax, "tmin": None}) is None
    assert check_temperature_order({"tmax": tmax, "tmin": other}) is None
