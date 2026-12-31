"""Gridded observations as the reference: config, run, and written files."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr
import yaml
from pydantic import ValidationError

from bcflow import adjust
from bcflow.cli import main
from bcflow.config_schema import load_config
from bcflow.loaders import open_grid_reference
from bcflow.pipeline import run_pipeline
from bcflow.progress import RunControl
from bcflow.resources import WorkerSelection
from bcflow.results import read_change_signal
from bcflow.writers import write_run


def test_exactly_one_reference(toy_config, grid_config):
    both = {**grid_config, "stations": toy_config["stations"]}
    with pytest.raises(ValidationError, match="exactly one reference"):
        load_config(both)
    neither = {k: v for k, v in grid_config.items() if k != "grid"}
    with pytest.raises(ValidationError, match="exactly one reference"):
        load_config(neither)


def test_regrid_defaults_and_override(grid_config):
    cfg = load_config(grid_config)
    assert cfg.spec("precip").regrid == "conservative"
    assert cfg.spec("tmax").regrid == "bilinear"
    raw = copy.deepcopy(grid_config)
    raw["correction"]["tmax"]["regrid"] = "bicubic"
    assert load_config(raw).spec("tmax").regrid == "bicubic"
    raw["correction"]["tmax"]["regrid"] = "spline"
    with pytest.raises(ValidationError):
        load_config(raw)


def test_grid_run_corrects_every_land_cell(grid_config):
    out = run_pipeline(grid_config)

    assert all(c.status != "fail" for c in out["qa"]), [
        c.message for c in out["qa"] if c.status == "fail"
    ]
    tmax = out["results"]["tmax"]
    assert tmax["grid"].size == 27 * 10 - 12  # sea corner skipped
    assert tmax["scen"].sizes["station"] == tmax["grid"].size
    done = next(c for c in out["qa"] if c.name == "train_adjust:tmax:done")
    assert "regrid=bilinear, 3 block(s)" in done.message
    # the model was too warm by ~2 degC; the correction removes most of it
    cal = tmax["evaluation"].query("metric == 'mean_bias' and period == 'calibration'")
    assert cal["corrected"].abs().mean() < cal["raw"].abs().mean() / 4


def test_blocks_do_not_change_the_result(grid_config):
    one = {
        **grid_config,
        "variables": ["tmax"],
        "correction": {"tmax": grid_config["correction"]["tmax"]},
    }
    many = copy.deepcopy(one)
    one["grid"] = {**one["grid"], "block_size": 10_000}

    a = run_pipeline(one)["results"]["tmax"]["scen"]
    b = run_pipeline(many)["results"]["tmax"]["scen"]

    np.testing.assert_allclose(
        a.values, b.sel(station=a["station"].values).values, rtol=1e-6
    )


def test_same_warning_from_many_blocks_is_reported_once(grid_config):
    grid_config["variables"] = ["precip"]
    grid_config["correction"] = {"precip": {"method": "scaling"}}
    grid_config["grid"]["region"] = {"lat": [15.0, 16.0], "lon": [107.0, 109.0]}
    grid_config["grid"]["block_size"] = 4
    qa = run_pipeline(grid_config)["qa"]
    done = next(c for c in qa if c.name == "train_adjust:precip:done")
    assert "1 block(s)" not in done.message
    assert [c.name for c in qa].count("adapt_freq:precip:skipped") == 1


def test_change_signal_matches_between_sequential_and_parallel_blocks(
    grid_config, monkeypatch
):
    def select_workers(requested, fraction, remaining, estimated):
        return WorkerSelection(
            min(requested, remaining), 2, 2, 4 * estimated, 2 * estimated, estimated, False
        )

    monkeypatch.setattr(adjust, "select_workers", select_workers)
    grid_config["grid"].update(region={"lat": [15, 16], "lon": [105, 107]}, block_size=3)
    grid_config["periods"] = {"calibration": ["2000", "2001"], "validation": ["2002", "2002"]}
    sequential = adjust.run_variable(load_config(grid_config), "tmax", [])
    grid_config["grid"]["workers"] = 2
    events = []
    parallel = adjust.run_variable(
        load_config(grid_config), "tmax", [], control=RunControl(events.append)
    )
    assert any(event.get("workers") == 2 for event in events)
    signals = sequential["change_signal"]
    assert signals["station"].tolist() == sequential["grid"].ids
    assert len(signals) == 8
    pd.testing.assert_frame_equal(signals, parallel["change_signal"], check_exact=True)


def test_region_limits_the_cells(grid_config):
    cfg = {
        **grid_config,
        "variables": ["tmax"],
        "correction": {"tmax": grid_config["correction"]["tmax"]},
    }
    cfg["grid"] = {**cfg["grid"], "region": {"lat": [15, 18], "lon": [105, 107]}}

    target = run_pipeline(cfg)["results"]["tmax"]["grid"]

    assert target.point_lat.min() >= 15 and target.point_lat.max() <= 18
    assert target.point_lon.min() >= 105 and target.point_lon.max() <= 107


def test_bad_units_need_an_override(grid_config):
    cfg = {
        **grid_config,
        "variables": ["tmax"],
        "correction": {"tmax": grid_config["correction"]["tmax"]},
    }
    cfg["grid"] = {k: v for k, v in cfg["grid"].items() if k != "units"}

    out = run_pipeline(cfg)

    assert out["results"]["tmax"] is None
    check = next(c for c in out["qa"] if c.name == "grid:tmax:ref:bad_units")
    assert "grid.units.tmax" in check.message


def test_written_files_are_on_the_reference_grid(grid_config, tmp_path):
    cfg = {
        **grid_config,
        "variables": ["precip"],
        "correction": {"precip": grid_config["correction"]["precip"]},
    }
    cfg["output"] = {
        "path": str(tmp_path / "out"),
        "formats": ["netcdf", "csv"],
        "artifacts": "all",
    }
    out = run_pipeline(cfg)

    manifest = write_run(out, load_config(cfg).output)

    var_dir = manifest.parent / "precip"
    pd.testing.assert_frame_equal(
        read_change_signal(manifest, "precip"), out["results"]["precip"]["change_signal"]
    )
    with xr.open_dataset(var_dir / "eqm.nc") as scen:
        assert scen["precip"].dims == ("time", "lat", "lon")
        assert scen.sizes["lat"] == 27 and scen.sizes["lon"] == 10
        assert bool(
            scen["precip"].isel(time=0, lat=0, lon=-1).isnull()
        )  # sea stays empty
        assert float(scen["precip"].min()) >= 0.0
    with xr.open_dataset(var_dir / "hist_eval.nc") as he:
        assert {"obs", "raw", "corrected", "period"} <= set(he.variables)
    head = pd.read_csv(var_dir / "eqm.csv", nrows=5)
    assert list(head.columns) == ["time", "lat", "lon", "precip"]
    head = pd.read_csv(var_dir / "hist_eval.csv", nrows=5)
    assert list(head.columns) == [
        "time",
        "lat",
        "lon",
        "period",
        "obs",
        "raw",
        "corrected",
    ]


def test_validate_checks_the_grid(grid_config, tmp_path, capsys):
    bad = copy.deepcopy(grid_config)
    bad["grid"]["var_map"]["tmax"] = "tx"
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(bad), encoding="utf-8")

    assert main(["validate", str(path), "--json"]) == 1

    errors = json.loads(capsys.readouterr().out)["errors"]
    assert [(e["variable"], e["loc"]) for e in errors] == [
        ("tmax", ["grid", "var_map", "tmax"])
    ]


def test_model_smaller_than_the_reference_grid_is_reported(grid_config, tmp_path):
    """Rain there used to be 0.0 in silence; temperature takes the edge cell."""
    for which in ("hist", "sim"):
        for name in ("pr", "tasmax"):
            source = Path(grid_config["model"][which].replace("{var}", name))
            with xr.open_dataset(source) as ds:
                south = ds.sel(lat=ds["lat"][ds["lat"] < 16])
                south.to_netcdf(tmp_path / f"south_{which}_{name}.nc")
        grid_config["model"][which] = str(tmp_path / f"south_{which}_{{var}}.nc")
    grid_config["variables"] = ["precip", "tmax"]
    grid_config["grid"]["region"] = {"lat": [14, 22], "lon": [105, 106]}

    out = run_pipeline(grid_config)

    checks = {c.name: c for c in out["qa"]}
    for role in ("precip:hist", "precip:sim", "tmax:hist", "tmax:sim"):
        assert checks[f"regrid:{role}:outside_grid"].status == "warn"
    north = {v: r["scen"].isel(station=-1) for v, r in out["results"].items()}
    assert float(north["precip"]["lat"]) > 20
    assert bool(north["precip"].isnull().all())
    assert bool(north["tmax"].notnull().all())


@pytest.mark.parametrize(
    ("workers", "setting", "name"),
    [
        (1, {"units": {"tmax": "mm d-1"}}, "units:tmax:hist:incompatible"),
        (2, {"units": {"tmax": "mm d-1"}}, "units:tmax:hist:incompatible"),
        (1, {"lat_name": "latt"}, "grid:tmax:hist:latlon_not_found"),
    ],
)
def test_failed_grid_run_keeps_the_check_its_error_names(
    grid_config, monkeypatch, workers, setting, name
):
    """The checks of a failed block used to be dropped with it."""
    grid_config["variables"], grid_config["correction"] = ["tmax"], {}
    grid_config["model"].update(setting)
    grid_config["grid"]["region"] = {"lat": [15, 16], "lon": [105, 107]}
    grid_config["grid"]["block_size"] = 4  # 8 cells, so two blocks
    monkeypatch.setattr(
        adjust,
        "select_workers",
        lambda *_: WorkerSelection(workers, 8, 8, 2**33, 2**32, 2**20, False),
    )
    failed = {c.name: c.message for c in run_pipeline(grid_config)["qa"] if not c.is_ok()}
    assert set(failed) == {name, "pipeline:tmax:exception"}
    message = failed["pipeline:tmax:exception"]
    assert f"see QACheck '{name}'" in message and "\n" not in message


def test_extra_reference_dimension_is_dropped_or_named(grid_config, tmp_path):
    grid_config["variables"], grid_config["correction"] = ["tmax"], {}
    cfg = load_config(grid_config)
    with xr.open_dataset(cfg.grid.path) as ds:
        ds.expand_dims(height=[2.0]).to_netcdf(tmp_path / "one.nc")
        ds.isel(time=slice(3)).expand_dims(member=[1, 2]).to_netcdf(tmp_path / "two.nc")
    cfg.grid.path = str(tmp_path / "one.nc")
    da, _, _ = open_grid_reference(cfg.grid, "tmax", [])
    assert da.dims == ("time", "lat", "lon")
    cfg.grid.path = str(tmp_path / "two.nc")
    with pytest.raises(ValueError, match="tmax:ref has extra dimension.*member"):
        open_grid_reference(cfg.grid, "tmax", [])
