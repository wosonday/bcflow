"""In-sample checks of rainfall: corrected calibration data must match the reference.

A correction applied to its own training period has no excuse for a bias, so these
tests catch a wet-day step that is trained but never reaches the adjusted series.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from bcflow.cell import CellPlan, adjust_trained, run_cell
from bcflow.variables import DEFAULTS

SPECS = {"precip": DEFAULTS["precip"]}
UNITS = {"precip": "mm d-1"}


def _rain(dry_share: float, scale: float, seed: int, start: str = "1981") -> xr.Dataset:
    """Twenty years of daily rain at two stations with the given share of dry days."""
    rng = np.random.default_rng(seed)
    time = pd.date_range(f"{start}-01-01", periods=7305, freq="D")
    shape = (time.size, 2)
    amounts = 1.0 + rng.gamma(0.8, scale, shape)
    values = np.where(rng.random(shape) < dry_share, 0.0, amounts)
    da = xr.DataArray(
        values,
        dims=("time", "station"),
        coords={"time": time, "station": ["a", "b"]},
        attrs={"units": "mm d-1"},
    )
    return da.to_dataset(name="precip")


def _run(method: str, ref: xr.Dataset, hist: xr.Dataset, sim: xr.Dataset):
    plan = CellPlan("precip", ("precip",), method)
    result = run_cell(plan, ref=ref, hist=hist, sim=sim, specs=SPECS, units=UNITS)
    return plan, result


def _wet_share(da: xr.DataArray) -> float:
    return float((da >= 1.0).mean())


@pytest.mark.parametrize("hist_dry", [0.75, 0.30], ids=["too_dry", "too_wet"])
@pytest.mark.parametrize(
    "method",
    [
        "quantile_delta_mapping",
        "empirical_quantile_mapping",
        "detrended_quantile_mapping",
        "scaling",
    ],
)
def test_calibration_rain_total_matches_reference(method, hist_dry):
    ref, hist = _rain(0.55, 12.0, seed=1), _rain(hist_dry, 7.0, seed=2)
    _, result = _run(method, ref, hist, hist)
    bias = float(result.scen.precip.mean() / ref.precip.mean()) - 1.0
    assert abs(bias) < 0.02


@pytest.mark.parametrize("hist_dry", [0.75, 0.30], ids=["too_dry", "too_wet"])
@pytest.mark.parametrize(
    "method",
    [
        "quantile_delta_mapping",
        "empirical_quantile_mapping",
        "detrended_quantile_mapping",
    ],
)
def test_calibration_wet_day_share_matches_reference(method, hist_dry):
    ref, hist = _rain(0.55, 12.0, seed=1), _rain(hist_dry, 7.0, seed=2)
    _, result = _run(method, ref, hist, hist)
    assert _wet_share(result.scen.precip) == pytest.approx(
        _wet_share(ref.precip), abs=0.02
    )


def test_drier_future_stays_drier_after_correction():
    ref, hist = _rain(0.55, 12.0, seed=1), _rain(0.75, 7.0, seed=2)
    sim = _rain(0.85, 7.0, seed=3, start="2041")
    _, now = _run("quantile_delta_mapping", ref, hist, hist)
    _, future = _run("quantile_delta_mapping", ref, hist, sim)
    assert _wet_share(future.scen.precip) < _wet_share(now.scen.precip) - 0.05


def test_adjust_trained_is_reproducible_and_equals_run_cell():
    ref, hist = _rain(0.55, 12.0, seed=1), _rain(0.75, 7.0, seed=2)
    np.random.seed(999)
    plan, result = _run("quantile_delta_mapping", ref, hist, hist)
    np.random.seed(12345)
    # run_cell consumed the jitter generator for ref, hist, then sim.
    again = _run("quantile_delta_mapping", ref, hist, hist)[1]
    xr.testing.assert_equal(result.scen, again.scen)

    outputs = []
    for global_seed, res in ((1, result), (2, again)):
        np.random.seed(global_seed)
        outputs.append(
            adjust_trained(
                plan,
                res.trained_obj,
                sim=hist,
                ref=ref,
                hist=hist,
                specs=SPECS,
                units=UNITS,
                zeros=res.zeros,
            )
        )
    xr.testing.assert_equal(*outputs)
