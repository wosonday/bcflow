"""Public result readers work without the web application."""

from __future__ import annotations

import json
import subprocess
import sys

import pandas as pd
import pytest

from bcflow import results


def test_results_import_is_lightweight():
    script = """
import sys
class BlockBackend:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'app', 'streamlit', 'pandas', 'xarray', 'xsdba'}:
            raise AssertionError('Unexpected import: ' + fullname)
sys.meta_path.insert(0, BlockBackend())
import bcflow.results
assert 'bcflow.service' not in sys.modules
assert 'bcflow.writers' not in sys.modules
"""
    completed = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=False
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_config_path_resolution_is_public_and_non_mutating(tmp_path):
    config = {"model": {"hist": "../data/{var}.nc"}, "other": [{"path": "x.nc"}]}
    resolved = results.resolve_config_paths(config, tmp_path / "configs")
    assert resolved == {
        "model": {"hist": str((tmp_path / "data/{var}.nc").resolve())},
        "other": [{"path": str((tmp_path / "configs/x.nc").resolve())}],
    }
    assert config["model"]["hist"] == "../data/{var}.nc"


def test_manifest_and_artifacts_are_readable_without_app(tmp_path):
    run = tmp_path / "run_one"
    run.mkdir()
    manifest = run / "manifest.json"
    document = {
        "created": "2026-11-01",
        "status": "ok",
        "qa": "qa.json",
        "variables": {"tas": {"status": "ok", "evaluation": "tas/evaluation.csv"}},
    }
    manifest.write_text(json.dumps(document), encoding="utf-8")
    (run / "qa.json").write_text("[]", encoding="utf-8")
    (run / "tas").mkdir()
    (run / "tas/evaluation.csv").write_text(
        "station,metric,raw,corrected\n001,mean_bias,inf,0.5\n",
        encoding="utf-8",
    )
    assert results.load_manifest(manifest) == document
    assert results.list_manifests(tmp_path)[0]["variables"] == {"tas": "ok"}
    assert results.artifact_path(manifest, "qa.json") == (run / "qa.json").resolve()
    assert results.read_qa(manifest) == []
    assert results.declared_artifacts(document) == [
        ("qa", "qa.json"), ("tas / evaluation", "tas/evaluation.csv")
    ]
    data = results.read_evaluation(manifest, "tas")
    assert data["station"].tolist() == ["001"]
    assert pd.isna(results.finite_values(data)["raw"].iloc[0])
    assert data["raw"].iloc[0] == float("inf")
    with pytest.raises(ValueError, match="relative"):
        results.artifact_path(manifest, "../qa.json")

    variables = document["variables"]["tas"]
    variables["change_signal"] = None
    assert results.declared_artifacts(document) == [
        ("qa", "qa.json"), ("tas / evaluation", "tas/evaluation.csv")
    ]
    variables["change_signal"] = "tas/change_signal.csv"
    assert results.declared_artifacts(document) == [
        ("qa", "qa.json"),
        ("tas / evaluation", "tas/evaluation.csv"),
        ("tas / change_signal", "tas/change_signal.csv"),
    ]


def test_read_change_signal_limits_rows_and_preserves_station_ids(tmp_path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        '{"variables": {"tas": {"change_signal": "change_signal.csv"}}}', encoding="utf-8"
    )
    (tmp_path / "change_signal.csv").write_text(
        "station,kind,raw,corrected,difference\n01,+,1.5,2,0.5\nNA,+,inf,3,\n02,+,4,5,1\n",
        encoding="utf-8",
    )
    read_csv = pd.read_csv
    row_limits = []

    def read_bounded(*args, **kwargs):
        row_limits.append(kwargs["nrows"])
        return read_csv(*args, **kwargs)

    monkeypatch.setattr(pd, "read_csv", read_bounded)
    table = results.read_change_signal(manifest, "tas", max_rows=2)
    assert row_limits == [3]
    assert table.attrs["truncated"] is True
    assert table["station"].tolist() == ["01", "NA"]
    assert table["station"].dtype == pd.StringDtype()
    assert table["raw"].tolist() == [1.5, float("inf")]
    assert table["corrected"].tolist() == [2, 3]
    assert table["difference"].iloc[0] == 0.5
    assert pd.isna(table["difference"].iloc[1])
    assert results.read_change_signal(manifest, "tas", max_rows=3).attrs["truncated"] is False


@pytest.mark.parametrize(
    ("content", "error"),
    [
        ("station,raw,corrected,difference\n01,1,2,1\n", "missing required columns: kind"),
        ("station,kind,raw,corrected\n01,+,1,2\n", "missing required columns: difference"),
        ("lat,kind,raw,corrected,difference\n15,+,1,2,1\n", "requires 'station' or both"),
        ("station,kind,raw,corrected,difference\n01,+,1,2,bad\n", "'difference' must be numeric"),
    ],
)
def test_read_change_signal_validates_csv(tmp_path, content, error):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        '{"variables": {"tas": {"change_signal": "change_signal.csv"}}}', encoding="utf-8"
    )
    (tmp_path / "change_signal.csv").write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        results.read_change_signal(manifest, "tas")


def test_read_change_signal_requires_a_safe_declared_path(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    manifest = run / "manifest.json"
    manifest.write_text('{"variables": {"tas": {}}}', encoding="utf-8")
    with pytest.raises(ValueError, match="No change signal artifact declared"):
        results.read_change_signal(manifest, "tas")
    with pytest.raises(ValueError, match="max_rows must be a positive integer"):
        results.read_change_signal(manifest, "tas", max_rows=0)

    (tmp_path / "change_signal.csv").write_text(
        "station,kind,raw,corrected,difference\n01,+,1,2,1\n", encoding="utf-8"
    )
    manifest.write_text(
        '{"variables": {"tas": {"change_signal": "../change_signal.csv"}}}', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="relative"):
        results.read_change_signal(manifest, "tas")


def test_flat_minimal_manifest_is_readable(tmp_path):
    manifest = tmp_path / "manifest.json"
    document = {
        "status": "ok",
        "schema_version": 1,
        "bcflow_version": "0.6.0",
        "xsdba_version": "0.7.0",
        "created": "2026-12-31T22:50:00+07:00",
        "artifacts": ["evaluation"],
        "qa": None,
        "config": None,
        "variables": {
            "precip": {
                "status": "ok",
                "method": "quantile_delta_mapping",
                "scen": {"csv": "precip/qdm.csv"},
                "adj": None,
                "evaluation": "precip/evaluation.csv",
                "change_signal": None,
                "hist_eval": None,
            }
        },
    }
    manifest.write_text(json.dumps(document), encoding="utf-8")
    (tmp_path / "precip").mkdir()
    (tmp_path / "precip/evaluation.csv").write_text(
        "station,metric,raw,corrected\n001,mean_bias,1.2,0.1\n",
        encoding="utf-8",
    )

    assert results.load_manifest(manifest) == document
    assert results.list_manifests(tmp_path)[0]["variables"] == {"precip": "ok"}
    assert results.read_qa(manifest) == []
    assert results.declared_artifacts(document) == [
        ("precip / evaluation", "precip/evaluation.csv"),
        ("precip / scen / csv", "precip/qdm.csv"),
    ]
    evaluation = results.read_evaluation(manifest, "precip")
    assert evaluation["station"].tolist() == ["001"]
