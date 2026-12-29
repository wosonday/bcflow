"""Tests for writers.write_run and the CLI wiring: the on-disk layout of a run."""

from __future__ import annotations

import copy
import json
from datetime import date
from typing import get_args

import numpy as np
import pandas as pd
import pytest
import xarray as xr
import xsdba
import yaml

from bcflow import adjust
from bcflow._version import get_installed_version
from bcflow.cli import main
from bcflow.config_schema import OutputConfig, OutputFormat, load_config
from bcflow.pipeline import run_pipeline
from bcflow.regrid import TargetGrid
from bcflow.results import read_change_signal
from bcflow.writers import _WRITERS, _write_netcdf, write_run


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_output_formats_in_schema_match_registered_writers():
    """Otherwise a format could pass config validation but have no writer."""
    assert set(get_args(OutputFormat)) == set(_WRITERS)


def test_manifest_records_the_version_of_xsdba(tmp_path):
    """Rain on single days can differ between two versions of xsdba."""
    manifest_path = write_run({"results": {}, "qa": []}, OutputConfig(path=str(tmp_path)))
    assert _read_json(manifest_path)["xsdba_version"] == xsdba.__version__


def test_version_of_a_package_that_is_not_installed_is_unknown():
    """Reading it must not cost a finished run its manifest."""
    assert get_installed_version("bcflow-not-installed") == "unknown"


def test_netcdf_sanitizes_multivariate_metadata_without_mutating_source(tmp_path):
    source = xr.Dataset(
        {"af": ("multivar", [1.5, 2.0], {"options": {"n_iter": 2}, "enabled": True})},
        coords={"multivar": np.array(["tmax", "precip"], dtype=object)},
        attrs={
            "missing": None,
            "flag": np.bool_(False),
            "parameters": {"group": "time"},
        },
    )
    source.multivar.attrs = {
        "_units": ["degC", "mm d-1"],
        "_standard_name": [None, None],
    }
    original = source.copy(deep=True)
    path = tmp_path / "adj.nc"
    assert _write_netcdf(source, path) == path
    xr.testing.assert_identical(source, original)
    assert source.multivar.dtype == object
    with xr.open_dataset(path) as written:
        np.testing.assert_array_equal(written.af, source.af)
        np.testing.assert_array_equal(written.multivar, source.multivar)
        assert written.attrs["missing"] == "null"
        assert written.attrs["flag"] == 0
        assert json.loads(written.attrs["parameters"]) == {"group": "time"}
        assert json.loads(written.af.attrs["options"]) == {"n_iter": 2}
        assert written.af.attrs["enabled"] == 1
        assert list(written.multivar.attrs["_units"]) == ["degC", "mm d-1"]
        assert json.loads(written.multivar.attrs["_standard_name"]) == [None, None]


def test_write_run_writes_every_variable_qa_and_manifest(toy_config, tmp_path):
    toy_config["periods"] = {"calibration": ["2000", "2012"], "validation": ["2013", "2020"]}
    out = run_pipeline(toy_config)
    manifest_path = write_run(
        out,
        OutputConfig(path=str(tmp_path), formats=["netcdf", "csv"]),
        config=toy_config,
    )
    run_dir = manifest_path.parent

    manifest = _read_json(manifest_path)
    assert (
        manifest["schema_version"] == 1
        and manifest["qa"] == "qa.json"
        and manifest["config"] == "config.json"
    )
    variables = manifest["variables"]
    assert {name: v["status"] for name, v in variables.items()} == {
        "tmax": "ok",
        "precip": "ok",
    }
    # Relative paths: the run folder stays valid when moved or shared.
    assert variables["tmax"]["scen"] == {
        "netcdf": "tmax/scen.nc",
        "csv": "tmax/scen.csv",
    }
    assert variables["precip"]["adj"] == "precip/adj.nc"
    assert variables["precip"]["evaluation"] == "precip/evaluation.csv"
    assert variables["precip"]["hist_eval"] == {
        "netcdf": "precip/hist_eval.nc",
        "csv": "precip/hist_eval.csv",
    }
    for name, kind in (("tmax", "+"), ("precip", "*")):
        result = out["results"][name]
        signal = result["change_signal"]
        assert variables[name]["change_signal"] == f"{name}/change_signal.csv"
        assert list(signal.columns) == ["station", "kind", "raw", "corrected", "difference"]
        assert signal["station"].tolist() == result["scen"].station.values.tolist()
        assert signal["kind"].unique().tolist() == [kind]
        hist = result["hist_eval"].where(result["hist_eval"].period == "calibration", drop=True)
        baseline = hist["corrected"].mean("time").values
        future = result["scen"].mean("time").values
        expected = future - baseline if kind == "+" else future / baseline
        np.testing.assert_allclose(signal["corrected"], expected)
        np.testing.assert_allclose(signal["difference"], signal["corrected"] - signal["raw"])
        pd.testing.assert_frame_equal(read_change_signal(manifest_path, name), signal)

    with xr.open_dataset(run_dir / "tmax" / "scen.nc") as ds:
        assert "tmax" in ds.data_vars
        assert ds.sizes["station"] == out["results"]["tmax"]["scen"].sizes["station"]

    csv = pd.read_csv(run_dir / "precip" / "scen.csv", index_col="time")
    assert len(csv) == out["results"]["precip"]["scen"].sizes["time"]

    evaluation = pd.read_csv(run_dir / "precip" / "evaluation.csv")
    assert {"period", "station", "metric", "raw", "corrected", "improved"} <= set(
        evaluation.columns
    )
    hist_csv = pd.read_csv(run_dir / "precip" / "hist_eval.csv")
    assert list(hist_csv.columns) == [
        "time",
        "station",
        "period",
        "obs",
        "raw",
        "corrected",
    ]
    with xr.open_dataset(run_dir / "precip" / "hist_eval.nc") as ds:
        assert {"obs", "raw", "corrected"} <= set(
            ds.data_vars
        ) and "period" in ds.coords

    assert len(_read_json(run_dir / "qa.json")) == len(out["qa"])
    assert _read_json(run_dir / "config.json") == toy_config


def test_run_variable_without_calibration_evaluation_has_no_change_signal(
    toy_config, monkeypatch
):
    toy_config["periods"] = {"calibration": ["2000", "2012"], "validation": ["2013", "2020"]}
    evaluate = adjust.evaluate

    def evaluate_validation(*args, period, **kwargs):
        if period == "calibration":
            raise ValueError("Calibration evaluation unavailable")
        return evaluate(*args, period=period, **kwargs)

    monkeypatch.setattr(adjust, "evaluate", evaluate_validation)
    result = adjust.run_variable(load_config(toy_config), "tmax", [])
    assert result["hist_eval"].period.to_index().unique().tolist() == ["validation"]
    assert result["change_signal"] is None


def test_failed_variable_is_listed_in_manifest_and_others_still_written(
    toy_config, tmp_path
):
    bad = copy.deepcopy(toy_config)
    bad["correction"]["tmax"]["method"] = "does_not_exist"
    out = run_pipeline(bad)

    manifest_path = write_run(out, OutputConfig(path=str(tmp_path)))
    variables = _read_json(manifest_path)["variables"]

    assert variables["tmax"] == {"status": "failed"}
    assert variables["precip"]["status"] == "ok"
    assert not (manifest_path.parent / "tmax").exists()
    assert (manifest_path.parent / "precip" / "scen.nc").is_file()


def test_write_failure_is_isolated_and_reported_in_qa(toy_config, tmp_path):
    """tmax gets an extra dimension, so its CSV cannot be written; precip must
    still be written and the failure must be visible in out['qa']."""
    out = run_pipeline(toy_config)
    out["results"]["tmax"]["scen"] = out["results"]["tmax"]["scen"].expand_dims(
        extra=[0]
    )

    manifest_path = write_run(out, OutputConfig(path=str(tmp_path), formats=["csv"]))
    variables = _read_json(manifest_path)["variables"]

    assert variables["tmax"] == {"status": "failed"}
    assert variables["precip"]["status"] == "ok"
    assert any(
        c.name == "writers:tmax:exception" and c.status == "fail" for c in out["qa"]
    )


def test_runs_never_overwrite_each_other(tmp_path):
    empty = {"results": {}, "qa": []}
    cfg = OutputConfig(path=str(tmp_path))
    first, second = write_run(empty, cfg), write_run(empty, cfg)  # same second
    assert first.parent != second.parent
    assert first.is_file() and second.is_file()


def test_cli_writes_outputs_relative_to_config_file(toy_config, tmp_path):
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    config_file = cfg_dir / "run.yaml"
    config_file.write_text(
        yaml.safe_dump(
            {**toy_config, "output": {"path": "../results", "formats": ["netcdf"]}}
        ),
        encoding="utf-8",
    )

    assert main(["run", str(config_file)]) == 0

    # ../results is resolved from configs/, not from the current directory.
    run_dirs = list((tmp_path / "results").iterdir())
    assert len(run_dirs) == 1
    assert (
        _read_json(run_dirs[0] / "manifest.json")["variables"]["tmax"]["status"] == "ok"
    )


def test_cli_rejects_invalid_output_section_before_running(
    toy_config, tmp_path, capsys
):
    config_file = tmp_path / "run.yaml"
    config_file.write_text(
        yaml.safe_dump({**toy_config, "output": {"formats": ["excel"]}}),
        encoding="utf-8",
    )

    assert main(["run", str(config_file)]) == 2
    assert "formats" in capsys.readouterr().err
    assert not (tmp_path / "outputs").exists()


def test_netcdf_sanitizes_ragged_and_unknown_attributes(tmp_path):
    class Unknown:
        def __str__(self):
            return "unknown metadata"

    unknown = Unknown()
    ragged = [[1, 2], [3], (None, {"flag": np.bool_(True), "value": unknown})]
    source = xr.Dataset(
        {"af": ("multivar", [1.5, 2.0], {"ragged": ragged})},
        coords={"multivar": ["tmax", "precip"]},
        attrs={
            "ragged": ragged,
            "unknown": unknown,
            "nested": {"values": ragged, "count": np.int64(2)},
            "numeric": (1, 2.5),
        },
    )
    path = tmp_path / "ragged.nc"
    _write_netcdf(source, path)
    expected = [[1, 2], [3], [None, {"flag": 1, "value": "unknown metadata"}]]
    with xr.open_dataset(path) as written:
        assert json.loads(written.attrs["ragged"]) == expected
        assert json.loads(written.af.attrs["ragged"]) == expected
        assert json.loads(written.attrs["nested"]) == {"values": expected, "count": 2}
        assert written.attrs["unknown"] == "unknown metadata"
        np.testing.assert_array_equal(written.attrs["numeric"], [1, 2.5])
        np.testing.assert_array_equal(written.af, source.af)
    assert source.attrs["ragged"] is ragged
    assert source.af.attrs["ragged"] is ragged
    assert source.attrs["unknown"] is unknown
    assert ragged[2][1]["value"] is unknown


def test_write_run_with_adj_none_for_station_and_grid(tmp_path):
    time = pd.date_range("2030-01-01", periods=3, freq="D")
    station_scen = xr.DataArray(
        np.ones((3, 2), dtype="float32"),
        dims=("time", "station"),
        coords={"time": time, "station": ["ST01", "ST02"]},
        attrs={"units": "degC"},
    )
    grid = TargetGrid(
        lat=np.array([15.0, 16.0]),
        lon=np.array([105.0, 106.0]),
        iy=np.array([0, 1]),
        ix=np.array([0, 1]),
    )
    grid_scen = xr.DataArray(
        np.full((3, grid.size), 2.0, dtype="float32"),
        dims=("time", "station"),
        coords={"time": time, "station": grid.ids},
        attrs={"units": "mm d-1"},
    )
    out = {
        "results": {
            "tmax": {
                "scen": station_scen,
                "adj": None,
                "evaluation": None,
                "hist_eval": None,
                "grid": None,
            },
            "precip": {
                "scen": grid_scen,
                "adj": None,
                "evaluation": None,
                "hist_eval": None,
                "grid": grid,
            },
        },
        "qa": [],
    }

    manifest_path = write_run(out, OutputConfig(path=str(tmp_path), formats=["netcdf"]))
    run_dir = manifest_path.parent
    manifest = _read_json(manifest_path)

    assert manifest["schema_version"] == 1
    assert manifest["variables"]["tmax"]["adj"] is None
    assert manifest["variables"]["precip"]["adj"] is None
    for name in ("tmax", "precip"):
        assert manifest["variables"][name]["change_signal"] is None
        assert not (run_dir / name / "change_signal.csv").exists()
    assert not (run_dir / "tmax" / "adj.nc").exists()
    assert not (run_dir / "precip" / "adj.nc").exists()
    assert (run_dir / "tmax" / "scen.nc").is_file()
    assert (run_dir / "precip" / "scen.nc").is_file()


def test_write_qa_sanitizes_non_finite_values_to_null(tmp_path):
    from bcflow.qa import QACheck
    from bcflow.writers import write_qa

    qa_path = write_qa(
        tmp_path,
        [
            QACheck(
                name="evaluation:tmax:validation",
                status="pass",
                message="short period",
                context={
                    "mean_abs_deviation": {
                        "annual_cycle_rmse": {
                            "raw": float("nan"),
                            "corrected": float("inf"),
                        }
                    },
                    "array_metric": np.array([1.0, float("nan")]),
                },
            )
        ],
    )

    def reject_constant(value):
        raise ValueError(f"Non-JSON constant: {value}")

    loaded = json.loads(
        qa_path.read_text(encoding="utf-8"), parse_constant=reject_constant
    )
    assert loaded[0]["context"]["mean_abs_deviation"]["annual_cycle_rmse"] == {
        "raw": None,
        "corrected": None,
    }
    assert loaded[0]["context"]["array_metric"] == [1.0, None]


def test_saved_config_reloads_to_the_same_config(toy_config, tmp_path):
    """config.json is there to reproduce the run, unquoted YAML dates included."""
    toy_config["periods"] = {"calibration": [date(2000, 1, 1), 2005]}
    manifest_path = write_run(
        {"results": {}, "qa": []},
        OutputConfig(path=str(tmp_path / "out")),
        config=toy_config,
    )
    saved = _read_json(manifest_path.parent / "config.json")
    assert load_config(saved) == load_config(toy_config)


class _Endless:
    """An object whose text contains itself: str() ends in RecursionError.

    So does a list with too many levels, but on Linux its indented JSON takes
    many gigabytes before that.
    """

    def __str__(self):
        return f"{self}"


@pytest.mark.parametrize(
    "config",
    [
        pytest.param({"share": float("nan")}, id="nan"),
        pytest.param({date(2000, 1, 1): 1}, id="date_key"),
        pytest.param({"note": _Endless()}, id="endless_text"),
    ],
)
def test_config_json_cannot_hold_does_not_cost_the_results(tmp_path, config):
    """load_config refuses such a config, but a Python caller may pass any dict."""
    scen = xr.DataArray(
        [[20.0]],
        dims=("time", "station"),
        coords={"time": pd.date_range("2000-01-01", periods=1), "station": ["S1"]},
        attrs={"units": "degC"},
    )
    out = {"results": {"tmax": {"scen": scen, "adj": None}}, "qa": []}

    manifest_path = write_run(out, OutputConfig(path=str(tmp_path)), config=config)

    run_dir, manifest = manifest_path.parent, _read_json(manifest_path)
    assert manifest["status"] == "ok" and manifest["config"] is None
    assert (run_dir / "tmax" / "scen.nc").is_file()
    assert not (run_dir / "config.json").exists()
    assert [(c["name"], c["status"]) for c in _read_json(run_dir / "qa.json")] == [
        ("writers:config:skipped", "warn")
    ]
