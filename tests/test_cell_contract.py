"""Tests for the 7-step cell execution contract in src/bcflow/cell.py."""

from __future__ import annotations

import copy
import importlib.util
import pickle
import tracemalloc
import warnings
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import xarray as xr
import xsdba
import xsdba.adjustment as xsdba_adj
from xsdba.base import Grouper

from bcflow import adjust
from bcflow.cell import (
    STACK_DIM,
    CellPlan,
    CellResult,
    PostStep,
    _find_usable_days,
    adjust_trained,
    run_cell,
)
from bcflow.config_schema import PostConfig, TargetConfig, load_config
from bcflow.native import _select_group
from bcflow.preprocess import SEED, ZeroHandling
from bcflow.progress import RunCancelled, RunControl
from bcflow.qa import QACheck
from bcflow.resources import WorkerSelection
from bcflow.variables import DEFAULTS, VariableSpec


def _make_dataset(
    *,
    years: int = 3,
    start: str = "2000-01-01",
    seed: int = 10,
    dims: tuple[str, str] = ("time", "station"),
    dry_frac: float = 0.5,
    scale: float = 4.0,
) -> xr.Dataset:
    rng = np.random.default_rng(seed)
    n = 365 * years
    time = pd.date_range(start, periods=n, freq="D")
    stations = ["s1", "s2"]

    rain = np.where(rng.random((n, 2)) < dry_frac, 0.0, rng.gamma(2.0, scale, (n, 2)))
    doy = np.arange(n)[:, None]
    temp = 15.0 + 10.0 * np.sin(2 * np.pi * doy / 365.0) + rng.normal(0.0, 2.0, (n, 2))

    precip_da = xr.DataArray(
        rain.astype("float64"),
        dims=("time", "station"),
        coords={"time": time, "station": stations},
        attrs={"units": "mm d-1"},
    )
    tmax_da = xr.DataArray(
        temp.astype("float64"),
        dims=("time", "station"),
        coords={"time": time, "station": stations},
        attrs={"units": "degC"},
    )
    if dims != ("time", "station"):
        precip_da = precip_da.transpose(*dims)
        tmax_da = tmax_da.transpose(*dims)

    return xr.Dataset({"precip": precip_da, "tmax": tmax_da})


def _specs(*names: str) -> dict[str, VariableSpec]:
    return {name: DEFAULTS[name] for name in names}


def _units(*names: str) -> dict[str, str]:
    return {name: DEFAULTS[name].units for name in names}


@pytest.mark.parametrize("method", ["mbcn", "npdf_transform"])
@pytest.mark.parametrize("seed", [SEED, 1234])
def test_multivariate_random_rotations_are_reproducible(method, seed):
    ref = _make_dataset(years=1, seed=151)
    hist = _make_dataset(years=1, seed=152)
    sim = _make_dataset(years=1, start="2030-01-01", seed=153)
    params = (("n_iter", 2), ("n_escore", -1), ("base_kws", {"nquantiles": 10}))
    plan = CellPlan(
        target_name="joint",
        variables=("tmax", "precip"),
        method=method,
        group="none",
        train_params=params if method == "mbcn" else (),
        adjust_params=params if method == "npdf_transform" else (),
    )
    outputs = []
    for global_seed in (999, 54321):
        np.random.seed(global_seed)
        outputs.append(
            run_cell(
                plan,
                ref=ref,
                hist=hist,
                sim=sim,
                specs=_specs("tmax", "precip"),
                units=_units("tmax", "precip"),
                seed=seed,
            )
        )
    first, second = outputs
    xr.testing.assert_equal(first.scen, second.scen)
    for name in plan.variables:
        assert bool(np.isfinite(first.scen[name]).all())
        assert first.scen[name].values.tobytes() == second.scen[name].values.tobytes()
    if method == "mbcn":
        xr.testing.assert_equal(first.trained_ds, second.trained_ds)
    else:
        assert first.trained_ds is second.trained_ds is None


def test_qdm_precip_jitter_adapt_freq_and_seed_parity():
    ref = _make_dataset(years=3, start="2000-01-01", seed=1, dry_frac=0.4, scale=4.0)
    hist = _make_dataset(years=3, start="2000-01-01", seed=2, dry_frac=0.75, scale=2.5)
    sim = _make_dataset(years=3, start="2030-01-01", seed=3, dry_frac=0.70, scale=3.0)

    plan = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="quantile_delta_mapping",
        group="month",
    )

    np.random.seed(999)
    res1 = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip"),
        units=_units("precip"),
        seed=SEED,
    )
    np.random.seed(12345)
    res2 = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip"),
        units=_units("precip"),
        seed=SEED,
    )

    xr.testing.assert_equal(res1.scen, res2.scen)
    assert res1.trained_ds is not None
    assert res1.trained_obj is not None
    assert res1.scen["precip"].dtype == np.float64
    assert res1.scen["precip"].dims == ("time", "station")
    assert res1.scen["precip"].attrs["units"] == "mm d-1"
    assert float(res1.scen["precip"].min()) >= 0.0
    # Restored dry days should remain exact 0.0 (no sub-thresh values < 0.01).
    vals = res1.scen["precip"].values
    assert np.any(vals == 0.0)
    assert not np.any((vals > 0.0) & (vals < 0.01))

    qa_names = {c.name: c for c in res1.qa}
    assert qa_names["preprocess:precip:jitter"].status == "pass"
    assert qa_names["adapt_freq:precip:applied"].status == "pass"
    assert "grouping:precip:sample_size" in qa_names
    assert qa_names["grouping:precip:sample_size"].status == "warn"
    assert "bounds:precip:ok" in qa_names or "bounds:precip:clipped" in qa_names
    assert res1.timing["total"] >= 0.0


@pytest.mark.parametrize("train_params", [(), (("adapt_freq_thresh", "1 mm d-1"),)])
def test_qdm_adapt_freq_is_native_by_default_and_when_explicit(train_params):
    ref = _make_dataset(years=2, start="2000-01-01", seed=11)
    hist = _make_dataset(years=2, start="2000-01-01", seed=12)
    sim = _make_dataset(years=2, start="2030-01-01", seed=13)

    plan = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="quantile_delta_mapping",
        train_params=train_params,
    )
    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip"),
        units=_units("precip"),
    )
    assert res.trained_ds is not None
    assert {"P0_ref", "P0_hist", "pth"} <= set(res.trained_ds.data_vars)
    af = next(c for c in res.qa if c.name == "adapt_freq:precip:applied")
    assert af.status == "pass"
    assert af.context.get("native") is True


def test_scaling_omits_nquantiles_extrapolation_and_jitter():
    ref = _make_dataset(years=2, start="2000-01-01", seed=21)
    hist = _make_dataset(years=2, start="2000-01-01", seed=22)
    sim = _make_dataset(years=2, start="2030-01-01", seed=23)

    # precip with scaling: no jitter, no nquantiles, no extrapolation, no adapt_freq
    plan = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="scaling",
        group="month",
    )
    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip"),
        units=_units("precip"),
    )
    assert res.trained_ds is not None
    assert "quantiles" not in res.trained_ds.dims
    qa_names = {c.name: c.status for c in res.qa}
    assert "preprocess:precip:jitter" not in qa_names
    assert "grouping:precip:sample_size" not in qa_names
    assert "adapt_freq:precip:applied" not in qa_names
    assert qa_names["adapt_freq:precip:skipped"] == "warn"
    assert res.scen["precip"].attrs["units"] == "mm d-1"


def test_loci_injects_thresh_via_registry_defaults():
    ref = _make_dataset(years=2, start="2000-01-01", seed=31, dry_frac=0.4)
    hist = _make_dataset(years=2, start="2000-01-01", seed=32, dry_frac=0.7)
    sim = _make_dataset(years=2, start="2030-01-01", seed=33, dry_frac=0.6)

    # Note: xsdba's LOCI defaults interp="linear", which fails on string station
    # coords when broadcasting monthly groups (DataArray.interp on string coords);
    # interp="nearest" uses .sel(..., method="nearest") cleanly while still exercising
    # registry_defaults injection of `thresh` and non-quantile skipping of jitter.
    plan = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="loci",
        group="month",
        adjust_params=(("interp", "nearest"),),
    )
    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip"),
        units=_units("precip"),
    )
    assert res.trained_ds is not None
    assert res.scen["precip"].dims == ("time", "station")
    assert res.scen["precip"].attrs["units"] == "mm d-1"
    assert "preprocess:precip:jitter" not in {c.name for c in res.qa}


def test_loci_defaults_interp_nearest_on_string_station_coords():
    ref = _make_dataset(
        years=2, start="2000-01-01", seed=34, dry_frac=0.4
    ).assign_coords(station=["ST01", "ST02"])
    hist = _make_dataset(
        years=2, start="2000-01-01", seed=35, dry_frac=0.7
    ).assign_coords(station=["ST01", "ST02"])
    sim = _make_dataset(
        years=2, start="2030-01-01", seed=36, dry_frac=0.6
    ).assign_coords(station=["ST01", "ST02"])

    plan = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="loci",
        group="month",
    )
    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip"),
        units=_units("precip"),
    )
    assert res.trained_ds is not None
    assert res.scen["precip"].dims == ("time", "station")
    assert res.scen["precip"].coords["station"].values.tolist() == ["ST01", "ST02"]
    assert float(res.scen["precip"].min()) >= 0.0


@pytest.mark.parametrize("group", ["month", "season"])
@pytest.mark.parametrize("method", ["detrended_quantile_mapping", "scaling", "loci"])
def test_linear_interpolation_is_the_same_with_text_and_numeric_ids(method, group):
    """xsdba interpolates along the station axis too, which text ids cannot do."""
    plan = CellPlan(
        target_name="precip",
        variables=("precip",),
        method=method,
        group=group,
        adjust_params=(("interp", "linear"),),
    )

    def run(ids):
        data = {
            role: _make_dataset(years=2, seed=seed).assign_coords(station=ids)
            for role, seed in (("ref", 41), ("hist", 42), ("sim", 43))
        }
        specs, units = _specs("precip"), _units("precip")
        fitted = run_cell(plan, **data, specs=specs, units=units)
        again = adjust_trained(
            plan, fitted.trained_obj, **data, specs=specs, units=units, zeros=fitted.zeros
        )
        return fitted, again

    text, text_again = run(["ST02", "ST01"])
    numeric, _ = run([2, 1])

    np.testing.assert_array_equal(text.scen["precip"], numeric.scen["precip"])
    assert text.scen["station"].values.tolist() == ["ST02", "ST01"]
    assert text.trained_ds["station"].values.tolist() == ["ST02", "ST01"]
    assert text_again["station"].values.tolist() == ["ST02", "ST01"]


@pytest.mark.parametrize(
    ("plan_kwargs", "add_dims", "rank_window"),
    [
        ({"window": 15}, None, True),
        ({"window": 15, "adjust_params": (("rank_window", False),)}, None, False),
        ({"train_params": (("group", "time.month"), ("window", 15))}, None, True),
        ({"window": 15, "pool_dims": ("station",)}, ["station"], True),
    ],
    ids=["default", "switched_off", "window_in_train_params", "pooled_stations"],
)
def test_qdm_ranks_sim_over_the_window_it_is_trained_on(plan_kwargs, add_dims, rank_window):
    ref, hist = (_make_dataset(years=2, seed=seed) for seed in (71, 72))
    sim = _make_dataset(years=3, start="2030-01-01", seed=73)
    specs = _specs("tmax")
    specs["tmax"] = replace(specs["tmax"], adjust_params={"interp": "nearest"})

    result = run_cell(
        CellPlan("tmax", ("tmax",), "quantile_delta_mapping", **plan_kwargs),
        ref=ref, hist=hist, sim=sim, specs=specs, units=_units("tmax"),
    )

    group = Grouper("time.month", window=15, add_dims=add_dims)
    trained = xsdba_adj.QuantileDeltaMapping.train(
        ref["tmax"], hist["tmax"], nquantiles=50, kind="+", group=group
    )
    expected = trained.adjust(
        sim["tmax"], rank_window=rank_window, interp="nearest", extrapolation="constant"
    )
    scen = result.scen["tmax"]
    xr.testing.assert_equal(scen, expected.transpose(*scen.dims))
    # The result names the call that made it, which must be one of xsdba.
    assert "group=Grouper(" in scen.attrs["bias_adjustment"]


def test_qdm_ranks_over_a_window_without_keeping_all_its_days_in_memory():
    """xsdba keeps the ranks of all 31 days, which took 69 times the memory of sim."""

    def widen(ds: xr.Dataset) -> xr.Dataset:  # so that the values outweigh the dates
        return ds.isel(station=[0, 1] * 10).assign_coords(station=range(20))

    ref, hist = (widen(_make_dataset(years=2, seed=seed)) for seed in (74, 75))
    sim = widen(_make_dataset(years=10, start="2030-01-01", seed=76))
    plan = CellPlan(
        "tmax", ("tmax",), "quantile_delta_mapping",
        window=31, adjust_params=(("interp", "nearest"),),
    )
    inputs = {"ref": ref, "hist": hist, "sim": sim, "specs": _specs("tmax"), "units": _units("tmax")}

    run_cell(plan, **inputs)  # loads compiled code, which is not to be counted
    tracemalloc.start()
    run_cell(plan, **inputs)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert peak < 35 * sim["tmax"].nbytes


def test_adjust_trained_matches_run_cell_without_duplicate_sample_size_qa():
    ref = _make_dataset(years=2, start="2000-01-01", seed=37, dry_frac=0.4)
    hist = _make_dataset(years=2, start="2000-01-01", seed=38, dry_frac=0.7)
    sim = _make_dataset(years=2, start="2030-01-01", seed=39, dry_frac=0.6)

    tmax_plan = CellPlan(
        target_name="tmax",
        variables=("tmax",),
        method="quantile_delta_mapping",
        group="month",
        train_params=(("nquantiles", 15),),
    )
    tmax_res = run_cell(
        tmax_plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("tmax"),
        units=_units("tmax"),
        seed=SEED,
    )
    tmax_eval_qa: list[QACheck] = []
    tmax_scen = adjust_trained(
        tmax_plan,
        tmax_res.trained_obj,
        sim=sim,
        ref=ref,
        hist=hist,
        specs=_specs("tmax"),
        units=_units("tmax"),
        zeros=tmax_res.zeros,
        qa=tmax_eval_qa,
    )
    # xsdba stamps a wall-clock time into attrs["history"], so compare values
    # and the meaningful unit metadata rather than identical attrs.
    xr.testing.assert_equal(tmax_scen, tmax_res.scen)
    assert tmax_scen["tmax"].attrs["units"] == tmax_res.scen["tmax"].attrs["units"]
    assert tmax_scen["tmax"].attrs["units"] == "degC"
    assert not any(c.name.startswith("grouping:") for c in tmax_eval_qa)

    precip_plan = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="quantile_delta_mapping",
        group="month",
        train_params=(("nquantiles", 15),),
    )
    precip_res = run_cell(
        precip_plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip"),
        units=_units("precip"),
        seed=SEED,
    )
    # Match the RNG state right after ref & hist jitter (before sim jitter).
    aligned_zeros = ZeroHandling(DEFAULTS["precip"], "mm d-1", seed=SEED)
    aligned_zeros.jitter(ref["precip"])
    aligned_zeros.jitter(hist["precip"])
    precip_eval_qa: list[QACheck] = []
    precip_scen = adjust_trained(
        precip_plan,
        precip_res.trained_obj,
        sim=sim,
        ref=ref,
        hist=hist,
        specs=_specs("precip"),
        units=_units("precip"),
        zeros=aligned_zeros,
        qa=precip_eval_qa,
    )
    xr.testing.assert_equal(precip_scen, precip_res.scen)
    assert not any(c.name.startswith("grouping:") for c in precip_eval_qa)


def test_adjust_trained_reuses_post_trained_without_retraining(monkeypatch):
    ref = _make_dataset(years=4, start="2000-01-01", seed=41, dry_frac=0.4, scale=6.0)
    hist = _make_dataset(years=4, start="2000-01-01", seed=42, dry_frac=0.6, scale=4.0)
    sim = _make_dataset(years=4, start="2030-01-01", seed=43, dry_frac=0.5, scale=5.0)

    plan = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="quantile_delta_mapping",
        group="month",
        train_params=(("nquantiles", 15),),
        post=(
            PostStep(
                method="extreme_values",
                train_params=(("q_thresh", 0.90),),
                adjust_params=(("frac", 0.7), ("power", 3.0)),
            ),
        ),
    )
    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip"),
        units=_units("precip"),
        seed=SEED,
    )
    assert len(res.post_trained) == 1

    def _no_retrain(*args, **kwargs):
        raise AssertionError(
            "ExtremeValues.train should not be called when post_trained is supplied"
        )

    monkeypatch.setattr(xsdba_adj.ExtremeValues, "train", classmethod(_no_retrain))

    aligned_zeros = ZeroHandling(DEFAULTS["precip"], "mm d-1", seed=SEED)
    aligned_zeros.jitter(ref["precip"])
    aligned_zeros.jitter(hist["precip"])
    eval_qa: list[QACheck] = []
    scen = adjust_trained(
        plan,
        res.trained_obj,
        sim=sim,
        ref=ref,
        hist=hist,
        specs=_specs("precip"),
        units=_units("precip"),
        zeros=aligned_zeros,
        post_trained=res.post_trained,
        qa=eval_qa,
    )
    xr.testing.assert_equal(scen, res.scen)
    assert any(
        c.name == "post:precip:extreme_values" and c.status == "pass" for c in eval_qa
    )


def test_extreme_values_post_step_and_step7_order(monkeypatch):
    ref = _make_dataset(years=4, start="2000-01-01", seed=41, dry_frac=0.4, scale=6.0)
    hist = _make_dataset(years=4, start="2000-01-01", seed=42, dry_frac=0.6, scale=4.0)
    # Use station-first dims on sim to verify transpose("time", ...) runs last.
    sim = _make_dataset(
        years=4,
        start="2030-01-01",
        seed=43,
        dims=("station", "time"),
        dry_frac=0.5,
        scale=5.0,
    )

    events: list[str] = []
    saw_jittered_zeros: list[bool] = []

    from dataclasses import replace

    real_ev_adjust = xsdba_adj.ExtremeValues.adjust

    def spy_ev_adjust(self, sim_arg, scen_arg, **kwargs):
        events.append("post")
        vals = scen_arg.values
        # Before zeros.restore(), jittered dry days are strictly in (0, 0.01).
        saw_jittered_zeros.append(bool(np.any((vals > 0.0) & (vals < 0.01))))
        out = real_ev_adjust(self, sim_arg, scen_arg, **kwargs)
        # Inject an above-bound value (survives zeros.restore()) to confirm
        # clip_to_bounds runs after post and restore.
        out = out.copy()
        out.values[0, 0] = 999.0
        return out

    monkeypatch.setattr(xsdba_adj.ExtremeValues, "adjust", spy_ev_adjust)

    from bcflow import cell as cell_mod

    real_clip = cell_mod.clip_to_bounds

    def spy_clip(ds, specs):
        events.append("clip")
        # Before clip_to_bounds, ZeroHandling.restore has already turned sub-thresh to 0.0.
        vals = ds["precip"].values
        assert not np.any((vals > 0.0) & (vals < 0.01))
        return real_clip(ds, specs)

    monkeypatch.setattr(cell_mod, "clip_to_bounds", spy_clip)

    bounded_precip = replace(DEFAULTS["precip"], bounds=(0.0, 200.0))
    plan = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="quantile_delta_mapping",
        group="month",
        post=(
            PostStep(
                method="extreme_values",
                train_params=(("q_thresh", 0.90),),
                adjust_params=(("frac", 0.7), ("power", 3.0)),
            ),
        ),
    )
    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs={"precip": bounded_precip},
        units=_units("precip"),
    )

    assert events == ["post", "clip"]
    assert saw_jittered_zeros == [True]
    assert res.clip_counts["precip"][1] >= 1
    assert float(res.scen["precip"].min()) >= 0.0
    assert float(res.scen["precip"].max()) <= 200.0
    assert res.scen["precip"].dims == ("time", "station")
    assert res.scen["precip"].attrs["units"] == "mm d-1"

    qa_by_name = {c.name: c for c in res.qa}
    assert qa_by_name["post:precip:extreme_values"].status == "pass"
    assert qa_by_name["bounds:precip:clipped"].status == "warn"


def test_principal_components_multivar_stacked():
    ref = _make_dataset(years=2, start="2000-01-01", seed=51)
    hist = _make_dataset(years=2, start="2000-01-01", seed=52)
    sim = _make_dataset(years=2, start="2030-01-01", seed=53)

    plan = CellPlan(
        target_name="precip_tmax",
        variables=("precip", "tmax"),
        method="principal_components",
        group="month",
    )
    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip", "tmax"),
        units=_units("precip", "tmax"),
    )

    assert res.trained_ds is not None
    assert STACK_DIM not in res.scen.dims
    assert set(res.scen.data_vars) == {"precip", "tmax"}
    assert res.scen["precip"].dims == ("time", "station")
    assert res.scen["tmax"].dims == ("time", "station")
    assert res.scen["precip"].attrs["units"] == "mm d-1"
    assert res.scen["tmax"].attrs["units"] == "degC"
    assert float(res.scen["precip"].min()) >= 0.0


@pytest.mark.parametrize("train_params", [(), (("group", "time.month"),)])
def test_principal_components_leaves_out_a_month_without_a_change(train_params):
    """One dry month of hist at one station stopped all of them: "Singular matrix"."""
    names = ("precip", "tmax")
    data = {
        "ref": _make_dataset(years=2, seed=61),
        "hist": _make_dataset(years=2, seed=62),
        "sim": _make_dataset(years=1, start="2030-01-01", seed=63),
    }
    plan = CellPlan(
        "joint", names, "principal_components", group="month", train_params=train_params
    )
    common = {"specs": _specs(*names), "units": _units(*names)}
    expected = run_cell(plan, **data, **common).scen
    february = data["hist"]["time"].dt.month == 2
    data["hist"]["precip"].loc[{"time": february, "station": "s2"}] = 0.0
    scen = run_cell(plan, **data, **common).scen
    left_out = (expected["time"].dt.month == 2) & (expected["station"] == "s2")
    for name in names:
        xr.testing.assert_allclose(scen[name], expected[name].where(~left_out))


def test_mbcn_multivar_stacked_and_base_kws_vars(monkeypatch):
    ref = _make_dataset(years=1, start="2000-01-01", seed=61)
    hist = _make_dataset(years=1, start="2000-01-01", seed=62)
    sim = _make_dataset(years=1, start="2030-01-01", seed=63)

    seen_base_kws_vars: list[dict] = []
    real_mbcn_adjust = xsdba_adj.MBCn.adjust

    def spy_mbcn_adjust(self, sim_arg, ref_arg, hist_arg, **kwargs):
        seen_base_kws_vars.append(kwargs.get("base_kws_vars"))
        return real_mbcn_adjust(self, sim_arg, ref_arg, hist_arg, **kwargs)

    monkeypatch.setattr(xsdba_adj.MBCn, "adjust", spy_mbcn_adjust)

    plan = CellPlan(
        target_name="precip_tmax",
        variables=("precip", "tmax"),
        method="mbcn",
        group="none",
        train_params=(("n_iter", 2), ("n_escore", -1)),
    )
    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip", "tmax"),
        units=_units("precip", "tmax"),
    )

    assert seen_base_kws_vars == [{"precip": {"kind": "*"}, "tmax": {"kind": "+"}}]
    assert res.trained_ds is not None
    assert set(res.scen.data_vars) == {"precip", "tmax"}
    assert res.scen["precip"].attrs["units"] == "mm d-1"
    assert res.scen["tmax"].attrs["units"] == "degC"
    assert float(res.scen["precip"].min()) >= 0.0


def _build_mbcn_plan(**base_kws) -> CellPlan:
    params = (("n_iter", 2), ("base_kws", {"nquantiles": 10, **base_kws}))
    return CellPlan(
        "joint", ("precip", "tmax"), "mbcn", group="none", train_params=params
    )


@pytest.mark.parametrize("sim_years", [1, 2, 5])
def test_mbcn_corrects_every_day_of_a_shorter_or_longer_sim(sim_years):
    """Training has 2 years: day 731 onwards came back as 0, and 1 year failed."""
    names = ("precip", "tmax")
    ref = _make_dataset(years=2, seed=61, dry_frac=0.0)
    hist = _make_dataset(years=2, seed=62, dry_frac=0.0, scale=2.5)
    sim = _make_dataset(
        years=sim_years, start="2030-01-01", seed=63, dry_frac=0.0, scale=3.0
    )
    result = run_cell(
        _build_mbcn_plan(),
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs(*names),
        units=_units(*names),
    )
    xr.testing.assert_identical(result.scen["time"], sim["time"])
    for name in names:
        # MBCn only reorders the values that QDM gives to each variable.
        qdm = xsdba_adj.QuantileDeltaMapping.train(
            ref[name], hist[name], group="time", nquantiles=10, kind=DEFAULTS[name].kind
        ).adjust(sim[name], interp="nearest", extrapolation="constant")
        scen = result.scen[name].transpose("time", "station")
        np.testing.assert_allclose(
            np.sort(scen, axis=0), np.sort(qdm.transpose("time", "station"), axis=0)
        )
        same_order = xr.corr(scen.rank("time"), sim[name].rank("time"), "time")
        assert float(same_order.min()) > 0.9


@pytest.mark.parametrize("sim_years", [1, 2])
def test_mbcn_leaves_a_day_empty_when_one_variable_is_missing(sim_years):
    """Rain got one of the largest values of the series on a day without tmax."""
    names = ("precip", "tmax")
    ref, hist = (_make_dataset(years=2, seed=s, dry_frac=0.0) for s in (61, 62))
    sim = _make_dataset(years=sim_years, start="2030-01-01", seed=63, dry_frac=0.0)
    sim["tmax"][{"time": [10, 50], "station": 0}] = np.nan
    result = run_cell(
        _build_mbcn_plan(),
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs(*names),
        units=_units(*names),
    )
    for name in names:
        empty = result.scen[name].transpose("time", "station").isnull().values
        assert np.argwhere(empty).tolist() == [[10, 0], [50, 0]]


@pytest.mark.parametrize("sim_years", [1, 2])
@pytest.mark.parametrize("value", [0.0, np.nan], ids=["constant", "no_data"])
@pytest.mark.parametrize("changed", ["ref", "hist", "sim"])
def test_mbcn_leaves_out_a_station_it_cannot_rank(changed, value, sim_years):
    """A scenario without rain came back with its days sorted by temperature, and a dry
    or empty calibration at one station stopped all the stations of its block."""
    names = ("precip", "tmax")
    data = {
        "ref": _make_dataset(years=2, seed=61),
        "hist": _make_dataset(years=2, seed=62),
        "sim": _make_dataset(years=sim_years, start="2030-01-01", seed=63),
    }
    common = {"specs": _specs(*names), "units": _units(*names)}
    alone = {role: ds.isel(station=[0]) for role, ds in data.items()}
    expected = run_cell(_build_mbcn_plan(), **alone, **common).scen
    data[changed]["precip"].loc[{"station": "s2"}] = value
    scen = run_cell(_build_mbcn_plan(), **data, **common).scen
    for name in names:
        assert scen[name].sel(station="s2").isnull().all()
        np.testing.assert_allclose(scen[name].isel(station=[0]), expected[name])


def test_mbcn_cannot_rank_a_block_of_days_whose_window_never_changes():
    ref, hist = (_make_dataset(years=2, seed=s, dry_frac=0.0) for s in (61, 62))
    sim = _make_dataset(years=2, start="2030-01-01", seed=63, dry_frac=0.0)
    first_15_days = [*range(15), *range(365, 380)]
    sim["precip"][{"time": first_15_days, "station": 1}] = 0.0
    tensors = [xsdba.processing.stack_variables(ds, dim=STACK_DIM) for ds in (ref, hist, sim)]
    usable = _find_usable_days(Grouper("5D", window=3), *tensors)
    xr.testing.assert_identical(usable["time"], sim["time"])
    left_out = np.argwhere(~usable.transpose("station", "time").values).tolist()
    assert left_out == [[1, day] for day in (5, 6, 7, 8, 9, 370, 371, 372, 373, 374)]


def test_mbcn_takes_a_sim_in_the_calendar_of_another_model():
    """Only a sim of another length was accepted, as its dates were replaced anyway."""
    names = ("precip", "tmax")
    ref, hist = (_make_dataset(years=2, seed=s) for s in (61, 62))
    sim = _make_dataset(years=2, start="2030-01-01", seed=63)  # without 29 February
    noleap = sim.assign_coords(
        time=xr.date_range("2030-01-01", periods=730, calendar="noleap", use_cftime=True)
    )
    common = {"ref": ref, "hist": hist, "specs": _specs(*names), "units": _units(*names)}
    expected = run_cell(_build_mbcn_plan(), sim=sim, **common).scen
    scen = run_cell(_build_mbcn_plan(), sim=noleap, **common).scen
    xr.testing.assert_identical(scen["time"], noleap["time"])
    for name in names:
        np.testing.assert_array_equal(scen[name], expected[name])


def test_mbcn_grouped_by_day_refuses_a_sim_of_another_length():
    """There the position of a day in ref is also its day of year."""
    names = ("precip", "tmax")
    ref, hist = (_make_dataset(years=2, seed=s, dry_frac=0.0) for s in (61, 62))
    sim = _make_dataset(years=3, start="2030-01-01", seed=63, dry_frac=0.0)
    with pytest.raises(ValueError, match="mbcn.*1095.*730"):
        run_cell(
            _build_mbcn_plan(group="time.dayofyear"),
            ref=ref,
            hist=hist,
            sim=sim,
            specs=_specs(*names),
            units=_units(*names),
        )


def test_npdf_transform_adjust_only_and_dataset_scen_unwrapping():
    ref = _make_dataset(years=1, start="2000-01-01", seed=71)
    hist = _make_dataset(years=1, start="2000-01-01", seed=72)
    sim = _make_dataset(years=1, start="2030-01-01", seed=73)

    plan = CellPlan(
        target_name="precip_tmax",
        variables=("precip", "tmax"),
        method="npdf_transform",
        group="month",
        adjust_params=(("n_iter", 2), ("n_escore", -1)),
    )

    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip", "tmax"),
        units=_units("precip", "tmax"),
    )
    assert res.trained_ds is None
    assert res.trained_obj is None
    assert set(res.scen.data_vars) == {"precip", "tmax"}
    assert res.scen["precip"].dims == ("time", "station")
    assert res.scen["precip"].attrs["units"] == "mm d-1"
    assert res.scen["tmax"].attrs["units"] == "degC"

    # Also verify explicit xr.Dataset({"scen": ..., "scenh": ...}) unwrapping
    # (when xsdba EXTRA_OUTPUT is active).
    with xsdba.set_options(extra_output=True):
        res_extra = run_cell(
            plan,
            ref=ref,
            hist=hist,
            sim=sim,
            specs=_specs("precip", "tmax"),
            units=_units("precip", "tmax"),
        )
    assert res_extra.trained_ds is None
    assert set(res_extra.scen.data_vars) == {"precip", "tmax"}


@pytest.mark.parametrize("group", ["none", "month"])
@pytest.mark.parametrize("sim_years", [1, 2, 5])
def test_dotc_corrects_a_sim_of_any_length(group, sim_years):
    """xsdba only takes a sim as long as ref, so no real scenario could be corrected."""
    pytest.importorskip("ot")
    names = ("precip", "tmax")
    ref, hist = (_make_dataset(years=2, seed=s) for s in (61, 62))
    sim = _make_dataset(years=sim_years, start="2030-01-01", seed=63)
    hist["tmax"] += 3.0  # the bias of the model
    sim["tmax"] += 5.0  # the same bias, and 2 degrees of warming
    sim["tmax"][{"time": 10}] = np.nan
    result = run_cell(
        CellPlan("joint", names, "dotc", group=group),
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs(*names),
        units=_units(*names),
    )
    for name in names:
        scen = result.scen[name].transpose("time", "station")
        xr.testing.assert_identical(scen["time"], sim["time"])
        assert np.argwhere(scen.isnull().values).tolist() == [[10, 0], [10, 1]]
    warming = result.scen["tmax"].mean() - ref["tmax"].mean()
    assert float(warming) == pytest.approx(2.0, abs=0.5)


def _transport_plus_one(cls, ref, hist, sim, **kwargs) -> xr.DataArray:
    """Stand-in for dOTC._adjust without POT; it stops where the real one breaks."""
    for days in (ref, hist, sim):
        complete = days.where(days.notnull().all(STACK_DIM))
        assert (complete.max("time") > complete.min("time")).all()
    return sim + 1


@pytest.mark.parametrize("transport", ["stand_in", "pot"])
def test_dotc_leaves_out_a_month_it_cannot_transport(transport, monkeypatch):
    """An empty or constant month stopped all stations, or ended the Python process."""
    if transport == "stand_in":
        monkeypatch.setattr(xsdba_adj.dOTC, "_adjust", classmethod(_transport_plus_one))
        monkeypatch.setattr("bcflow.cell.check_available", lambda method: None)
    else:
        pytest.importorskip("ot")
    names = ("precip", "tmax")
    ref, hist = (_make_dataset(years=2, seed=s) for s in (61, 62))
    sim = _make_dataset(years=1, start="2030-01-01", seed=63).isel(time=slice(181))
    month = {role: ds["time"].dt.month for role, ds in {"cal": ref, "sim": sim}.items()}
    ref["tmax"].loc[{"time": month["cal"] == 1}] = np.nan
    hist["precip"].loc[{"time": month["cal"] == 2, "station": "s2"}] = 0.0
    sim["precip"].loc[{"time": month["sim"] == 3, "station": "s1"}] = 5.0
    sim["tmax"].loc[{"time": month["sim"] == 4, "station": "s2"}] = np.nan
    scen = run_cell(
        CellPlan("joint", names, "dotc", group="month"),
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs(*names),
        units=_units(*names),
    ).scen
    left_out = [[1, 1], [0, 1], [1, 0], [0, 1], [0, 0], [0, 0]]  # January to June
    for name in names:
        xr.testing.assert_identical(scen[name]["time"], sim["time"])
        empty = scen[name].transpose("time", "station").isnull().groupby("time.month")
        np.testing.assert_array_equal(empty.all(), left_out)
        np.testing.assert_array_equal(empty.any(), left_out)


def test_dotc_says_so_when_all_values_fall_in_one_bin(monkeypatch):
    """POT got distances of 0 / 0, and ended the Python process."""
    ot = pytest.importorskip("ot")
    real_emd = ot.emd

    def transport_finite_distances(a, b, distances, **kwargs):
        assert np.isfinite(distances).all()
        return real_emd(a, b, distances, **kwargs)

    monkeypatch.setattr(ot, "emd", transport_finite_distances)
    names = ("precip", "tmax")
    ref, hist, sim = (_make_dataset(years=1, seed=s) for s in (61, 62, 63))
    with pytest.raises(ValueError, match="dotc_adjust failed") as caught:
        run_cell(
            CellPlan(
                "joint", names, "dotc", group="none", adjust_params=(("bin_width", 500.0),)
            ),
            ref=ref,
            hist=hist,
            sim=sim,
            specs=_specs(*names),
            units=_units(*names),
        )
    assert isinstance(caught.value.__cause__, FloatingPointError)


def test_dotc_takes_the_days_of_the_window_around_a_group():
    days = xr.DataArray(
        np.arange(730), dims="time", coords={"time": pd.date_range("2001", periods=730)}
    )
    near = _select_group(days, Grouper("time.dayofyear", window=5), 2)
    assert near.values.tolist() == [0, 1, 2, 3, 364, 365, 366, 367, 368]


@pytest.mark.parametrize("transport", ["stand_in", "pot"])
def test_otc_raises_for_a_month_without_a_change(transport, monkeypatch):
    """The 0/0 there used to end the whole Python process inside POT."""
    if transport == "stand_in":
        divide = classmethod(lambda cls, ref, hist, **kwargs: hist.values / (hist.values * 0))
        monkeypatch.setattr(xsdba_adj.OTC, "adjust", divide)
        monkeypatch.setattr("bcflow.cell.check_available", lambda method: None)
    else:
        pytest.importorskip("ot")
    names = ("precip", "tmax")
    ref, hist = (_make_dataset(years=1, seed=s) for s in (61, 62))
    hist["precip"].loc[{"time": hist["time"].dt.month == 2, "station": "s2"}] = 0.0
    plan = CellPlan("joint", names, "otc", group="month", has_projection=False)
    common = {"specs": _specs(*names), "units": _units(*names)}
    with pytest.raises((FloatingPointError, ValueError), match="divide|otc_adjust failed"):
        run_cell(plan, ref=ref, hist=hist, sim=hist, **common)


def test_otc_projection_rejection_and_mocked_non_projection(monkeypatch):
    ref = _make_dataset(years=1, start="2000-01-01", seed=81)
    hist = _make_dataset(years=1, start="2000-01-01", seed=82)
    sim = _make_dataset(years=1, start="2000-01-01", seed=83)

    real_find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda mod: object() if mod == "ot" else real_find_spec(mod),
    )

    # has_projection=True must be rejected cleanly.
    plan_proj = CellPlan(
        target_name="precip_tmax",
        variables=("precip", "tmax"),
        method="otc",
        group="none",
        has_projection=True,
    )
    with pytest.raises(ValueError, match="does not support projection"):
        run_cell(
            plan_proj,
            ref=ref,
            hist=hist,
            sim=sim,
            specs=_specs("precip", "tmax"),
            units=_units("precip", "tmax"),
        )

    # has_projection=False works with mocked OTC.adjust.
    received_args: list[tuple] = []

    def fake_otc_adjust(ref_arg, hist_arg, **kwargs):
        received_args.append((ref_arg, hist_arg, kwargs))
        assert "sim" not in kwargs
        assert "group" in kwargs
        return hist_arg.copy()

    monkeypatch.setattr(
        xsdba_adj.OTC,
        "adjust",
        classmethod(
            lambda cls, ref_a, hist_a, **kw: fake_otc_adjust(ref_a, hist_a, **kw)
        ),
    )

    plan_noproj = CellPlan(
        target_name="precip_tmax",
        variables=("precip", "tmax"),
        method="otc",
        group="none",
        has_projection=False,
    )
    res = run_cell(
        plan_noproj,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip", "tmax"),
        units=_units("precip", "tmax"),
    )
    assert len(received_args) == 1
    assert res.trained_ds is None
    assert res.trained_obj is None
    assert set(res.scen.data_vars) == {"precip", "tmax"}
    assert res.scen["precip"].attrs["units"] == "mm d-1"
    assert res.scen["tmax"].attrs["units"] == "degC"


def test_validation_guards_and_cancellation():
    ref = _make_dataset(years=1, start="2000-01-01", seed=91)
    hist = _make_dataset(years=1, start="2000-01-01", seed=92)
    sim = _make_dataset(years=1, start="2030-01-01", seed=93)

    # Post method rejected as primary method.
    post_as_primary = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="extreme_values",
    )
    with pytest.raises(ValueError, match="family 'post'"):
        run_cell(
            post_as_primary,
            ref=ref,
            hist=hist,
            sim=sim,
            specs=_specs("precip"),
            units=_units("precip"),
        )

    # Too few variables for multivariate method.
    too_few = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="principal_components",
    )
    with pytest.raises(ValueError, match="requires at least 2 variable"):
        run_cell(
            too_few,
            ref=ref,
            hist=hist,
            sim=sim,
            specs=_specs("precip"),
            units=_units("precip"),
        )

    # Non-post method rejected inside PostStep.
    bad_post = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="scaling",
        post=(PostStep(method="scaling"),),
    )
    with pytest.raises(ValueError, match="must have family 'post'"):
        run_cell(
            bad_post,
            ref=ref,
            hist=hist,
            sim=sim,
            specs=_specs("precip"),
            units=_units("precip"),
        )

    # Cooperative cancellation.
    ctrl = RunControl()
    ctrl.request_cancel()
    with pytest.raises(RunCancelled):
        run_cell(
            CellPlan(target_name="precip", variables=("precip",), method="scaling"),
            ref=ref,
            hist=hist,
            sim=sim,
            specs=_specs("precip"),
            units=_units("precip"),
            control=ctrl,
        )


def test_caller_supplied_qa_list_receives_fail_check_before_raise(monkeypatch):
    ref = _make_dataset(years=1, start="2000-01-01", seed=111)
    hist = _make_dataset(years=1, start="2000-01-01", seed=112)
    sim = _make_dataset(years=1, start="2000-01-01", seed=113)

    real_find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda mod: object() if mod == "ot" else real_find_spec(mod),
    )

    plan = CellPlan(
        target_name="precip_tmax",
        variables=("precip", "tmax"),
        method="otc",
        group="none",
        has_projection=True,
    )
    qa: list[QACheck] = []
    with pytest.raises(ValueError, match="does not support projection"):
        run_cell(
            plan,
            ref=ref,
            hist=hist,
            sim=sim,
            specs=_specs("precip", "tmax"),
            units=_units("precip", "tmax"),
            qa=qa,
        )

    assert len(qa) == 1
    check = qa[0]
    assert isinstance(check, QACheck)
    assert check.name == "method:precip_tmax:no_projection"
    assert check.status == "fail"
    assert check.context == {"target": "precip_tmax", "method": "otc"}


def test_caller_supplied_qa_list_is_returned_as_cell_result_qa():
    ref = _make_dataset(years=1, start="2000-01-01", seed=121)
    hist = _make_dataset(years=1, start="2000-01-01", seed=122)
    sim = _make_dataset(years=1, start="2030-01-01", seed=123)

    plan = CellPlan(target_name="precip", variables=("precip",), method="scaling")
    qa: list[QACheck] = []
    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip"),
        units=_units("precip"),
        qa=qa,
    )
    assert res.qa is qa
    assert any(c.name == "bounds:precip:ok" for c in qa)


def test_pickle_roundtrip_cell_plan_and_cell_result():
    ref = _make_dataset(years=2, start="2000-01-01", seed=101)
    hist = _make_dataset(years=2, start="2000-01-01", seed=102)
    sim = _make_dataset(years=2, start="2030-01-01", seed=103)

    plan = CellPlan(
        target_name="precip",
        variables=("precip",),
        method="quantile_delta_mapping",
        group="month",
        window=1,
        pool_dims=(),
        train_params=(("nquantiles", 20),),
        adjust_params=(("interp", "nearest"),),
        post=(PostStep(method="extreme_values", train_params=(("q_thresh", 0.95),)),),
        has_projection=True,
    )
    plan_rt = pickle.loads(pickle.dumps(plan))
    assert plan_rt == plan

    # Run without post to keep test fast; strip trained_obj=None like WorkerPool callers.
    res = run_cell(
        CellPlan(
            target_name="precip",
            variables=("precip",),
            method="quantile_delta_mapping",
            train_params=(("nquantiles", 20),),
        ),
        ref=ref,
        hist=hist,
        sim=sim,
        specs=_specs("precip"),
        units=_units("precip"),
    )
    assert res.zeros is not None
    res_for_ipc = CellResult(
        scen=res.scen,
        trained_ds=res.trained_ds,
        qa=res.qa,
        timing=res.timing,
        clip_counts=res.clip_counts,
        trained_obj=None,
        zeros=None,
        post_trained=(),
    )
    res_rt = pickle.loads(pickle.dumps(res_for_ipc))
    xr.testing.assert_identical(res_rt.scen, res.scen)
    xr.testing.assert_identical(res_rt.trained_ds, res.trained_ds)
    assert res_rt.qa == res.qa
    assert res_rt.timing == res.timing
    assert res_rt.clip_counts == res.clip_counts
    assert res_rt.trained_obj is None
    assert res_rt.zeros is None
    assert res_rt.post_trained == ()


@pytest.mark.parametrize(
    ("method", "group", "plan_train", "plan_adjust"),
    [
        ("mbcn", "none", (("n_iter", 2), ("n_escore", -1)), ()),
        ("principal_components", "month", (), ()),
        ("npdf_transform", "month", (), (("n_iter", 2), ("n_escore", -1))),
    ],
)
def test_precip_univariate_params_do_not_leak_into_multivariate_methods(
    monkeypatch, method, group, plan_train, plan_adjust
):
    ref = _make_dataset(years=1, start="2000-01-01", seed=131)
    hist = _make_dataset(years=1, start="2000-01-01", seed=132)
    sim = _make_dataset(years=1, start="2030-01-01", seed=133)

    leaky_precip = replace(
        DEFAULTS["precip"],
        train_params={"nquantiles": 33, "leaky_train_kw": "bad"},
        adjust_params={
            "interp": "nearest",
            "extrapolation": "constant",
            "leaky_adjust_kw": "bad",
        },
    )
    specs = {"precip": leaky_precip, "tmax": DEFAULTS["tmax"]}

    seen_train_kws: list[dict] = []
    seen_adjust_kws: list[dict] = []

    if method == "mbcn":
        real_train = xsdba_adj.MBCn.train
        real_adjust = xsdba_adj.MBCn.adjust

        def spy_train(cls, ref_a, hist_a, **kw):
            seen_train_kws.append(dict(kw))
            return real_train(ref_a, hist_a, **kw)

        def spy_adjust(self, sim_a, ref_a, hist_a, **kw):
            seen_adjust_kws.append(dict(kw))
            return real_adjust(self, sim_a, ref_a, hist_a, **kw)

        monkeypatch.setattr(xsdba_adj.MBCn, "train", classmethod(spy_train))
        monkeypatch.setattr(xsdba_adj.MBCn, "adjust", spy_adjust)
    elif method == "principal_components":
        real_train = xsdba_adj.PrincipalComponents.train
        real_adjust = xsdba_adj.PrincipalComponents.adjust

        def spy_train(cls, ref_a, hist_a, **kw):
            seen_train_kws.append(dict(kw))
            return real_train(ref_a, hist_a, **kw)

        def spy_adjust(self, sim_a, **kw):
            seen_adjust_kws.append(dict(kw))
            return real_adjust(self, sim_a, **kw)

        monkeypatch.setattr(
            xsdba_adj.PrincipalComponents, "train", classmethod(spy_train)
        )
        monkeypatch.setattr(xsdba_adj.PrincipalComponents, "adjust", spy_adjust)
    else:
        real_adjust = xsdba_adj.NpdfTransform.adjust

        def spy_adjust(cls, ref_a, hist_a, sim_a, **kw):
            seen_adjust_kws.append(dict(kw))
            return real_adjust(ref_a, hist_a, sim_a, **kw)

        monkeypatch.setattr(xsdba_adj.NpdfTransform, "adjust", classmethod(spy_adjust))

    plan = CellPlan(
        target_name="precip_tmax",
        variables=("precip", "tmax"),
        method=method,
        group=group,
        train_params=plan_train,
        adjust_params=plan_adjust,
    )
    res = run_cell(
        plan,
        ref=ref,
        hist=hist,
        sim=sim,
        specs=specs,
        units=_units("precip", "tmax"),
    )
    assert set(res.scen.data_vars) == {"precip", "tmax"}
    for kw in seen_train_kws:
        assert "nquantiles" not in kw
        assert "leaky_train_kw" not in kw
    for kw in seen_adjust_kws:
        assert "interp" not in kw
        assert "extrapolation" not in kw
        assert "leaky_adjust_kw" not in kw
    if method == "mbcn":
        assert seen_adjust_kws[0]["base_kws_vars"] == {
            "precip": {"kind": "*"},
            "tmax": {"kind": "+"},
        }
    elif method == "principal_components":
        assert seen_train_kws[0]["crd_dim"] == STACK_DIM


def test_run_target_univariate_parity_stations_and_grid(
    toy_config, grid_config, monkeypatch
):
    cfg_st = load_config(toy_config)
    for target in cfg_st.resolved_targets():
        v = target.variables[0]
        qa_var: list[QACheck] = []
        qa_tgt: list[QACheck] = []
        res_var = adjust.run_variable(cfg_st, v, qa_var)
        res_tgt = adjust.run_target(cfg_st, target, qa_tgt)[v]
        xr.testing.assert_identical(res_var["scen"].coords, res_tgt["scen"].coords)
        xr.testing.assert_equal(res_var["scen"], res_tgt["scen"])
        assert res_var["scen"].attrs["units"] == res_tgt["scen"].attrs["units"]
        xr.testing.assert_equal(res_var["adj"].ds, res_tgt["adj"].ds)
        pd.testing.assert_frame_equal(res_var["evaluation"], res_tgt["evaluation"])
        xr.testing.assert_equal(res_var["hist_eval"], res_tgt["hist_eval"])

    open_reference = adjust.open_grid_reference
    load_model = adjust.load_model_variable
    monkeypatch.setattr(
        adjust,
        "open_grid_reference",
        lambda *a, **kw: (
            (ref := open_reference(*a, **kw))[0].sel(time=slice("2000", "2002")),
            ref[1],
            ref[2],
        ),
    )
    monkeypatch.setattr(
        adjust,
        "load_model_variable",
        lambda *a, **kw: load_model(*a, **kw).sel(time=slice("2000", "2002")),
    )
    raw_grid = copy.deepcopy(grid_config)
    raw_grid["grid"].update(region={"lat": [15, 16], "lon": [105, 107]}, block_size=3)
    raw_grid["periods"] = {
        "calibration": ["2000", "2001"],
        "validation": ["2002", "2002"],
    }
    cfg_gr = load_config(raw_grid)
    target_tmax = cfg_gr.resolved_targets()[0]
    res_var_g = adjust.run_variable(cfg_gr, "tmax", [])
    res_tgt_g = adjust.run_target(cfg_gr, target_tmax, [])["tmax"]
    xr.testing.assert_identical(res_var_g["scen"].coords, res_tgt_g["scen"].coords)
    xr.testing.assert_equal(res_var_g["scen"], res_tgt_g["scen"])
    assert res_var_g["scen"].attrs["units"] == res_tgt_g["scen"].attrs["units"]
    xr.testing.assert_equal(res_var_g["adj"].ds, res_tgt_g["adj"].ds)
    pd.testing.assert_frame_equal(res_var_g["evaluation"], res_tgt_g["evaluation"])
    xr.testing.assert_equal(res_var_g["hist_eval"], res_tgt_g["hist_eval"])


def test_run_target_early_method_validation_before_loading(toy_config, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("No loader should run when target method check fails")

    monkeypatch.setattr(adjust, "load_station_variable", _boom)
    monkeypatch.setattr(adjust, "open_grid_reference", _boom)
    cfg = load_config(toy_config)

    bad_targets = [
        (
            TargetConfig(name="t_unk", variables=["tmax", "precip"], method="nope"),
            "method:t_unk:unknown",
        ),
        (
            TargetConfig(name="t_post", variables=["tmax"], method="extreme_values"),
            "method:t_post:invalid_family",
        ),
        (
            TargetConfig(
                name="t_arity", variables=["tmax"], method="mbcn", group="none"
            ),
            "method:t_arity:min_vars",
        ),
        (
            TargetConfig(name="t_uni", variables=["tmax", "precip"], method="scaling"),
            "method:t_uni:univariate_only",
        ),
        (
            TargetConfig(
                name="t_bad_post",
                variables=["tmax"],
                method="variance_scaling",
                post=[PostConfig(method="scaling")],
            ),
            "post:t_bad_post:invalid_family",
        ),
    ]
    for target, expected_qa in bad_targets:
        qa: list[QACheck] = []
        with pytest.raises(ValueError, match="(?i)method"):
            adjust.run_target(cfg, target, qa)
        assert any(c.name == expected_qa and c.status == "fail" for c in qa)

    real_find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda mod: object() if mod == "ot" else real_find_spec(mod),
    )
    qa_otc: list[QACheck] = []
    with pytest.raises(ValueError, match="does not support projection"):
        adjust.run_target(
            cfg,
            TargetConfig(
                name="t_otc", variables=["tmax", "precip"], method="otc", group="none"
            ),
            qa_otc,
        )
    assert any(
        c.name == "method:t_otc:no_projection" and c.status == "fail" for c in qa_otc
    )


def test_run_target_multivariate_stations_and_intersection(toy_config):
    cfg_dict = copy.deepcopy(toy_config)
    cfg_dict.pop("correction", None)
    cfg_dict["targets"] = [
        {
            "name": "joint",
            "variables": ["tmax", "precip"],
            "method": "principal_components",
            "group": "month",
        }
    ]
    cfg = load_config(cfg_dict)
    target = cfg.resolved_targets()[0]
    qa: list[QACheck] = []
    out = adjust.run_target(cfg, target, qa)
    assert set(out) == {"tmax", "precip"}
    assert not any(c.status == "fail" for c in qa)
    assert out["tmax"]["adj"] is out["precip"]["adj"]
    assert float(out["precip"]["scen"].min()) >= 0.0
    assert out["tmax"]["evaluation"] is not None

    # Drop precip column from one station -> warn & continue on common stations.
    st2 = Path(cfg_dict["stations"]["data_dir"]) / "ST02.csv"
    pd.read_csv(st2).drop(columns=["precip"]).to_csv(st2, index=False)
    qa_drop: list[QACheck] = []
    out_drop = adjust.run_target(cfg, target, qa_drop)
    warn = next(c for c in qa_drop if c.name == "target:joint:station_intersection")
    assert warn.status == "warn"
    assert warn.context["dropped_stations"] == ["ST02"]
    assert (
        out_drop["tmax"]["scen"].sizes["station"] < out["tmax"]["scen"].sizes["station"]
    )

    # Drop precip from ST01 and tmax from ST03 -> 0 common stations -> fail cleanly.
    st1 = Path(cfg_dict["stations"]["data_dir"]) / "ST01.csv"
    st3 = Path(cfg_dict["stations"]["data_dir"]) / "ST03.csv"
    pd.read_csv(st1).drop(columns=["precip"]).to_csv(st1, index=False)
    pd.read_csv(st3).drop(columns=["tmax"]).to_csv(st3, index=False)
    qa_empty: list[QACheck] = []
    with pytest.raises(ValueError, match="0 common stations"):
        adjust.run_target(cfg, target, qa_empty)
    assert any(
        c.name == "target:joint:station_intersection" and c.status == "fail"
        for c in qa_empty
    )


def test_run_target_multivariate_grid_parallel_matches_sequential_and_ipc_safe(
    grid_config, monkeypatch
):
    raw = copy.deepcopy(grid_config)
    raw.pop("correction", None)
    raw["grid"].update(region={"lat": [15, 16], "lon": [105, 107]}, block_size=3)
    raw["periods"] = {"calibration": ["2000", "2001"], "validation": ["2002", "2002"]}
    raw["targets"] = [
        {
            "name": "joint",
            "variables": ["tmax", "precip"],
            "method": "principal_components",
            "group": "month",
        }
    ]

    open_reference = adjust.open_grid_reference
    load_model = adjust.load_model_variable

    def short_reference(*args, **kwargs):
        ref, lat, lon = open_reference(*args, **kwargs)
        return ref.sel(time=slice("2000", "2002")), lat, lon

    def short_model(*args, **kwargs):
        return load_model(*args, **kwargs).sel(time=slice("2000", "2002"))

    def select(requested, fraction, remaining, estimated):
        budget = remaining * estimated
        return WorkerSelection(
            workers=min(requested, remaining),
            cpu_limit=8,
            memory_limit=remaining,
            available_bytes=budget * 2,
            budget_bytes=budget,
            estimated_task_bytes=estimated,
            over_budget=False,
        )

    monkeypatch.setattr(adjust, "open_grid_reference", short_reference)
    monkeypatch.setattr(adjust, "load_model_variable", short_model)
    monkeypatch.setattr(adjust, "select_workers", select)

    regrid_methods: dict[str, set[str]] = {"tmax": set(), "precip": set()}
    orig_regrid = adjust.regrid_to_points

    def spy_regrid(da, target, qa, **kwargs):
        var = kwargs["source_label"].split(":")[0]
        regrid_methods[var].add(kwargs["method"])
        return orig_regrid(da, target, qa, **kwargs)

    monkeypatch.setattr(adjust, "regrid_to_points", spy_regrid)

    outputs = []
    qas = []
    for workers in (1, 2):
        raw["grid"]["workers"] = workers
        cfg = load_config(raw)
        target = cfg.resolved_targets()[0]
        qa: list[QACheck] = []
        outputs.append(adjust.run_target(cfg, target, qa))
        qas.append(qa)

    assert regrid_methods["precip"] == {"conservative"}
    assert regrid_methods["tmax"] == {"bilinear"}

    seq, par = outputs
    assert not [c for c in qas[0] if c.status == "fail"]
    assert not [c for c in qas[1] if c.status == "fail"]
    # precip has bounds (0.0, None) -> 1 aggregated bounds check; tmax has (None, None) -> 0.
    assert sum(c.name.startswith("bounds:precip:") for c in qas[1]) == 1
    assert sum(c.name.startswith("bounds:tmax:") for c in qas[1]) == 0
    for v in ("tmax", "precip"):
        xr.testing.assert_identical(seq[v]["scen"].coords, par[v]["scen"].coords)
        xr.testing.assert_allclose(seq[v]["scen"], par[v]["scen"])
        xr.testing.assert_allclose(seq[v]["adj"].ds, par[v]["adj"].ds)
        pd.testing.assert_frame_equal(seq[v]["evaluation"], par[v]["evaluation"])
        xr.testing.assert_allclose(seq[v]["hist_eval"], par[v]["hist_eval"])

    # Verify _correct_block_task strips live TrainAdjust/ZeroHandling/post_trained.
    ds = _make_dataset(years=1, start="2000-01-01", seed=141)
    cfg = load_config(raw)
    target = cfg.resolved_targets()[0]
    specs = {v: cfg.spec(v) for v in target.variables}
    plan = adjust._build_target_plan(target, specs)
    part, _ = adjust._correct_block_task(
        cfg,
        target,
        specs,
        {"tmax": ds["tmax"], "precip": ds["precip"]},
        {"tmax": ds["tmax"], "precip": ds["precip"]},
        {"tmax": ds["tmax"], "precip": ds["precip"]},
        [],
        plan,
    )
    assert isinstance(part["adj"], adjust._CombinedAdjustment)
    assert "zeros" not in part and "post_trained" not in part
    pickle.loads(pickle.dumps(part))


def test_worker_error_carries_its_cause_and_the_checks_before_it(grid_config):
    """dask sends back an exception without its cause, plus a whole traceback."""
    grid_config["variables"] = ["tmax"]
    grid_config["correction"] = {"tmax": {"adjust_params": {"interp": "cubicc"}}}
    cfg = load_config(grid_config)
    [target] = cfg.resolved_targets()
    specs = {"tmax": cfg.spec("tmax")}
    ds = _make_dataset(years=1, start="2000-01-01", seed=141)
    data = {"tmax": ds["tmax"]}
    plan = adjust._build_target_plan(target, specs)
    with pytest.raises(ValueError, match="cubicc") as caught:
        adjust._correct_block_task(cfg, target, specs, data, data, data, [], plan)
    received = pickle.loads(pickle.dumps(caught.value))
    assert "cubicc" in received.message and "\n" not in received.message
    assert "units:tmax:summary" in [c.name for c in received.checks]


def test_run_target_grid_memory_estimate_uses_max_time_steps(grid_config, monkeypatch):
    raw = copy.deepcopy(grid_config)
    raw.pop("correction", None)
    raw["grid"].update(
        region={"lat": [15, 16], "lon": [105, 107]}, block_size=3, workers=1
    )
    raw["periods"] = {"calibration": ["2000", "2001"], "validation": None}
    raw["targets"] = [
        {
            "name": "joint",
            "variables": ["tmax", "precip"],
            "method": "principal_components",
            "group": "month",
        }
    ]
    open_reference = adjust.open_grid_reference
    load_model = adjust.load_model_variable
    lengths: dict[tuple[str, str], int] = {}

    def varied_reference(grid_cfg, variable, qa):
        ref, lat, lon = open_reference(grid_cfg, variable, qa)
        end = "2002" if variable == "tmax" else "2001"
        sliced = ref.sel(time=slice("2000", end))
        lengths[("ref", variable)] = sliced.sizes["time"]
        return sliced, lat, lon

    def varied_model(model_cfg, kind, variable, qa):
        da = load_model(model_cfg, kind, variable, qa)
        end = "2002" if variable == "tmax" else "2001"
        sliced = da.sel(time=slice("2000", end))
        lengths[(kind, variable)] = sliced.sizes["time"]
        return sliced

    seen_steps: list[tuple[int, int, int, int, float]] = []
    real_estimate = adjust.estimate_task_bytes

    def spy_estimate(ref_steps, hist_steps, sim_steps, cells, **kwargs):
        seen_steps.append(
            (
                ref_steps,
                hist_steps,
                sim_steps,
                kwargs["n_vars"],
                kwargs["method_factor"],
            )
        )
        return real_estimate(ref_steps, hist_steps, sim_steps, cells, **kwargs)

    monkeypatch.setattr(adjust, "open_grid_reference", varied_reference)
    monkeypatch.setattr(adjust, "load_model_variable", varied_model)
    monkeypatch.setattr(adjust, "estimate_task_bytes", spy_estimate)

    cfg = load_config(raw)
    target = cfg.resolved_targets()[0]
    qa: list[QACheck] = []
    adjust.run_target(cfg, target, qa)

    assert seen_steps
    assert lengths[("ref", "tmax")] > lengths[("ref", "precip")]
    expected_ref = max(lengths[("ref", "tmax")], lengths[("ref", "precip")])
    expected_hist = max(lengths[("hist", "tmax")], lengths[("hist", "precip")])
    expected_sim = max(lengths[("sim", "tmax")], lengths[("sim", "precip")])
    assert all(
        r == expected_ref and h == expected_hist and s == expected_sim
        for r, h, s, _, _ in seen_steps
    )
    assert all(n == 2 and f == 1.5 for _, _, _, n, f in seen_steps)


@pytest.mark.parametrize(
    ("train_params", "adjust_params", "expected"),
    [
        ({}, {}, 50),
        ({"nquantiles": 15}, {}, 15),
        ({"nquantiles": np.int64(75)}, {}, 75),
        ({"nquantiles": [0.1, 0.5, 0.9]}, {}, 3),
        ({"base_kws": {"nquantiles": 200}}, {}, 200),
        ({}, {"base_kws": {"nquantiles": 10_000}}, 10_000),
        ({}, {"nquantiles": 300}, 300),
        ({"nquantiles": 20, "base_kws": {"nquantiles": 400}}, {}, 400),
        (
            {"nquantiles": 20, "base_kws": {"nquantiles": 400}},
            {"nquantiles": 600, "base_kws": {"nquantiles": 500}},
            600,
        ),
        (
            {"nquantiles": 20},
            {"base_kws": {"nquantiles": np.linspace(0, 1, 100)}},
            100,
        ),
        (
            {"base_kws": {"nquantiles": 400}},
            {"base_kws_vars": {"tmax": {"nquantiles": 800}}},
            800,
        ),
    ],
)
def test_grid_quantile_count_uses_largest_known_parameter_path(
    train_params, adjust_params, expected
):
    plan = CellPlan(
        target_name="joint",
        variables=("tmax", "precip"),
        method="npdf_transform",
        train_params=tuple(train_params.items()),
        adjust_params=tuple(adjust_params.items()),
    )
    assert adjust._quantile_count(plan) == expected


@pytest.mark.parametrize(
    "bad",
    [50.0, "50", True, 0, -3, [], [5, 50, 95], ["a"], [0.9, 0.5, 0.1], [0.5, 0.5]],
)
def test_unusable_quantile_count_is_refused_with_its_value(bad):
    plan = CellPlan(
        target_name="tmax",
        variables=("tmax",),
        method="scaling",
        train_params=(("nquantiles", bad),),
    )
    with pytest.raises(ValueError, match="nquantiles must be a whole number.*got"):
        adjust._quantile_count(plan)


def test_quantiles_may_be_listed_as_a_config_file_does():
    """xsdba wants an array, which YAML cannot write."""
    ds = _make_dataset(years=3, seed=7)
    data = {"ref": ds, "hist": ds, "sim": ds}

    def run(nquantiles):
        plan = CellPlan(
            target_name="tmax",
            variables=("tmax",),
            method="empirical_quantile_mapping",
            train_params=(("nquantiles", nquantiles),),
        )
        return run_cell(plan, **data, specs=_specs("tmax"), units=_units("tmax"))

    listed, array = run([0.1, 0.5, 0.9]), run(np.array([0.1, 0.5, 0.9]))
    np.testing.assert_array_equal(listed.scen["tmax"], array.scen["tmax"])
    [check] = [c for c in listed.qa if c.name == "grouping:tmax:sample_size"]
    assert check.context["nquantiles"] == 3


@pytest.mark.parametrize(
    ("method", "name"), [("npdf_transform", "base_kws"), ("mbcn", "base_kws_vars")]
)
def test_quantiles_may_be_listed_inside_other_parameters(method, name):
    names = ("precip", "tmax")
    ds = _make_dataset(years=1, seed=7)
    levels = {"nquantiles": [0.1, 0.5, 0.9]}
    value = {"tmax": levels} if name == "base_kws_vars" else levels
    adjust_params = ((name, value), *((("n_iter", 2),) if method != "mbcn" else ()))
    plan = CellPlan("joint", names, method, group="none", adjust_params=adjust_params)
    if method == "mbcn":
        plan = replace(plan, train_params=(("n_iter", 2),))
    scen = run_cell(
        plan, ref=ds, hist=ds, sim=ds, specs=_specs(*names), units=_units(*names)
    ).scen
    assert scen["tmax"].notnull().all()
    assert levels == {"nquantiles": [0.1, 0.5, 0.9]}  # the plan is not changed


def test_mbcn_keeps_the_kind_of_a_variable_without_its_own_settings():
    """Rain was corrected additively once base_kws_vars named only tmax."""
    names = ("precip", "tmax")
    data = {
        "ref": _make_dataset(years=1, seed=61),
        "hist": _make_dataset(years=1, seed=62, scale=8.0),
        "sim": _make_dataset(years=1, seed=63, scale=8.0),
    }
    common = {**data, "specs": _specs(*names), "units": _units(*names)}
    plan = _build_mbcn_plan()
    only_tmax = {"tmax": {"kind": "+"}}
    changed = replace(plan, adjust_params=(("base_kws_vars", only_tmax),))
    for name in names:
        xr.testing.assert_allclose(
            run_cell(changed, **common).scen[name], run_cell(plan, **common).scen[name]
        )


def test_concat_adj_no_future_warning_on_non_station_vars():
    parts = [
        {
            "adj": SimpleNamespace(
                ds=xr.Dataset(
                    {
                        "af": xr.DataArray(
                            np.ones((1, 2)),
                            dims=("station", "time"),
                            coords={"station": [station], "time": [0, 1]},
                        ),
                        "rot_matrices": xr.DataArray(
                            np.eye(2)[None, :, :],
                            dims=("iterations", "multivar", "multivar_prime"),
                        ),
                    }
                )
            )
        }
        for station in ("s0", "s1")
    ]
    with warnings.catch_warnings():
        warnings.simplefilter("error", FutureWarning)
        combined = adjust._concat_adj(parts)

    assert combined is not None
    assert "station" in combined.ds["rot_matrices"].dims
    assert combined.ds["rot_matrices"].sizes["station"] == 2
