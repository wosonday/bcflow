"""Tests for the JSON command-line interface used by the desktop (GPUI) app.

The contract under test: in --json mode every stdout line is JSON, and the
exit code says success (0) / finished with failures (1) / could not start (2).
"""

from __future__ import annotations

import copy
import importlib.util
import io
import json
import sys
from pathlib import Path

import pandas as pd
import pytest
import xarray as xr
import yaml
from make_toy_data import generate_toy_dataset

from bcflow.cli import main
from bcflow.loaders import _can_open_unicode_paths, check_netcdf_path
from bcflow.pipeline import run_pipeline


def _write_config(tmp_path: Path, cfg: dict) -> Path:
    path = tmp_path / "cfg.yaml"
    path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return path


def _json_lines(text: str) -> list[dict]:
    return [json.loads(line) for line in text.splitlines() if line.strip()]


@pytest.fixture
def hide_pot(monkeypatch):
    """Make the optional POT package look absent, whether it is installed or not."""
    real_find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name, *args, **kwargs: (
            None if name == "ot" else real_find_spec(name, *args, **kwargs)
        ),
    )


def test_methods_json_lists_the_registry(capsys):
    assert main(["methods", "--json"]) == 0
    names = {m["name"] for m in json.loads(capsys.readouterr().out)}
    assert {"empirical_quantile_mapping", "quantile_delta_mapping"} <= names


def test_schema_describes_the_config(capsys):
    assert main(["schema"]) == 0
    schema = json.loads(capsys.readouterr().out)
    assert {"stations", "variables", "model", "correction", "output"} <= set(
        schema["properties"]
    )


def test_validate_accepts_a_good_config(toy_config, tmp_path, capsys):
    assert main(["validate", str(_write_config(tmp_path, toy_config)), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["valid"] is True and result["errors"] == []
    assert result["variables"] == ["tmax", "precip"]
    # toy stations are complete, but their 21-year record is shorter than 30 years
    assert {w["name"] for w in result["warnings"]} == {
        "coverage:tmax:short_period",
        "coverage:precip:short_period",
    }


def test_validate_reports_schema_errors_with_their_location(
    toy_config, tmp_path, capsys
):
    bad = copy.deepcopy(toy_config)
    bad["correction"]["tmax"]["window"] = 0
    bad["correction"]["precip"]["group"] = "week"

    assert main(["validate", str(_write_config(tmp_path, bad)), "--json"]) == 1

    result = json.loads(capsys.readouterr().out)
    assert result["valid"] is False
    located = {(e["variable"], tuple(e["loc"])) for e in result["errors"]}
    assert ("tmax", ("correction", "tmax", "window")) in located
    assert ("precip", ("correction", "precip", "group")) in located


def test_validate_reports_every_missing_input_and_bad_method(
    toy_config, tmp_path, capsys
):
    bad = copy.deepcopy(toy_config)
    bad["correction"]["tmax"]["method"] = "does_not_exist"
    bad["model"]["sim"] = str(tmp_path / "missing_{var}.nc")
    bad["stations"]["file_pattern"] = "{name}.csv"  # toy files are named by id

    assert main(["validate", str(_write_config(tmp_path, bad)), "--json"]) == 1

    located = {
        (e["variable"], tuple(e["loc"]))
        for e in json.loads(capsys.readouterr().out)["errors"]
    }
    assert ("tmax", ("correction", "tmax", "method")) in located
    assert ("tmax", ("model", "sim")) in located and (
        "precip",
        ("model", "sim"),
    ) in located
    assert (None, ("stations", "file_pattern")) in located


def _errors_by_loc(result: dict) -> dict[tuple, str]:
    return {(e["variable"], tuple(e["loc"])): e["message"] for e in result["errors"]}


def test_validate_reports_post_only_and_multivariate_primary_methods(
    toy_config, tmp_path, capsys
):
    bad = copy.deepcopy(toy_config)
    bad["correction"]["tmax"]["method"] = "extreme_values"  # family == "post"
    bad["correction"]["precip"]["method"] = "mbcn"  # min_vars == 2

    assert main(["validate", str(_write_config(tmp_path, bad)), "--json"]) == 1

    messages = _errors_by_loc(json.loads(capsys.readouterr().out))
    post = messages[("tmax", ("correction", "tmax", "method"))]
    assert "post" in post and "'post:'" in post
    multi = messages[("precip", ("correction", "precip", "method"))]
    assert "at least 2 variables" in multi and "'targets:'" in multi
    # "(Phase 4)" was a stage of our own roadmap and means nothing to a user.
    failed = [c.message for c in run_pipeline(bad)["qa"] if c.status == "fail"]
    assert len(failed) == 4 and "Phase" not in " ".join([post, multi, *failed])


def test_validate_reports_train_params_on_adjust_only_method(
    toy_config, tmp_path, capsys
):
    bad = copy.deepcopy(toy_config)
    bad["correction"]["tmax"]["method"] = "npdf_transform"  # family == "adjust_only"
    bad["correction"]["tmax"]["train_params"] = {"nquantiles": 15}

    assert main(["validate", str(_write_config(tmp_path, bad)), "--json"]) == 1

    messages = _errors_by_loc(json.loads(capsys.readouterr().out))
    message = messages[("tmax", ("correction", "tmax", "train_params"))]
    assert "adjust_only" in message and "train_params" in message
    # The method-level min_vars error is collected too, not just the first one.
    assert ("tmax", ("correction", "tmax", "method")) in messages


@pytest.mark.usefixtures("hide_pot")
def test_validate_reports_missing_pot_with_the_other_input_errors(
    toy_config, tmp_path, capsys
):
    bad = copy.deepcopy(toy_config)
    bad["correction"]["tmax"]["method"] = "otc"  # needs POT
    bad["model"]["sim"] = str(tmp_path / "missing_{var}.nc")

    assert main(["validate", str(_write_config(tmp_path, bad)), "--json"]) == 1

    messages = _errors_by_loc(json.loads(capsys.readouterr().out))
    pot = messages[("tmax", ("correction", "tmax", "method"))]
    assert "POT" in pot and "pip install POT" in pot
    assert ("tmax", ("model", "sim")) in messages
    assert ("precip", ("model", "sim")) in messages


def test_validate_reports_invalid_post_steps(toy_config, tmp_path, capsys):
    bad = copy.deepcopy(toy_config)
    bad["correction"]["precip"]["post"] = [
        {"method": "scaling"},  # family == "train_adjust"
        {"method": "does_not_exist"},
    ]

    assert main(["validate", str(_write_config(tmp_path, bad)), "--json"]) == 1

    messages = _errors_by_loc(json.loads(capsys.readouterr().out))
    family = messages[("precip", ("correction", "precip", "post", 0, "method"))]
    assert "family 'post'" in family and "train_adjust" in family
    unknown = messages[("precip", ("correction", "precip", "post", 1, "method"))]
    assert "not registered" in unknown


def test_validate_accepts_season_post_and_custom_variables(
    toy_config, toy_paths, tmp_path, capsys
):
    import pandas as pd

    for path in sorted(toy_paths["weather_dir"].glob("*.csv")):
        df = pd.read_csv(path)
        df["cloud"] = 0.5
        df.to_csv(path, index=False)
    for key in ("hist_template", "sim_template"):
        Path(str(toy_paths[key]).replace("{var}", "clt")).touch()

    cfg = copy.deepcopy(toy_config)
    cfg["variables"].append("cloud")
    cfg["model"]["var_map"]["cloud"] = "clt"
    cfg["custom_variables"] = {
        "cloud": {"units": "1", "kind": "*", "bounds": [0.0, 1.0]}
    }
    cfg["correction"]["tmax"]["group"] = "season"
    cfg["correction"]["tmax"].pop("window", None)
    cfg["correction"]["precip"]["post"] = [{"method": "extreme_values"}]

    assert main(["validate", str(_write_config(tmp_path, cfg)), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["valid"] is True and result["errors"] == []
    assert set(result["variables"]) == {"tmax", "precip", "cloud"}


def test_validate_names_a_custom_variable_in_schema_errors(
    toy_config, tmp_path, capsys
):
    bad = copy.deepcopy(toy_config)
    bad["custom_variables"] = {
        "cloud": {"units": "fraction", "kind": "*"}  # '*' needs a lower bound
    }

    assert main(["validate", str(_write_config(tmp_path, bad)), "--json"]) == 1

    error = next(
        e
        for e in json.loads(capsys.readouterr().out)["errors"]
        if e["loc"][:1] == ["custom_variables"]
    )
    assert error["variable"] == "cloud"
    assert error["loc"][:2] == ["custom_variables", "cloud"]


def test_run_json_streams_events_then_a_summary(toy_config, tmp_path, capsys):
    cfg = {**toy_config, "output": {"path": str(tmp_path / "out")}}

    assert main(["run", str(_write_config(tmp_path, cfg)), "--json"]) == 0

    events = _json_lines(
        capsys.readouterr().out
    )  # fails if any stdout line is not JSON
    kinds = [e["event"] for e in events]
    assert kinds[0] == "run_started" and kinds[-1] == "run_finished"
    assert kinds.count("variable_finished") == 2 and "qa" in kinds
    final = events[-1]
    assert final["exit_code"] == 0 and final["status"] == "ok"
    assert final["variables"] == {"tmax": "ok", "precip": "ok"}
    assert Path(final["manifest"]).is_file()


def test_run_json_reports_an_unreadable_config_as_error(tmp_path, capsys):
    assert main(["run", str(tmp_path / "nope.yaml"), "--json"]) == 2
    final = _json_lines(capsys.readouterr().out)[-1]
    assert final["event"] == "run_finished" and final["status"] == "error"
    assert "not found" in final["error"]


@pytest.mark.parametrize("key", [".nan", "2000-01-01"])
def test_config_that_cannot_be_saved_is_refused_before_computing(
    toy_config, tmp_path, capsys, monkeypatch, key
):
    """Such a key used to lose every computed result when config.json was written."""
    params = yaml.safe_load(f"lookup: {{{key}: 1}}")
    toy_config["correction"]["tmax"]["regrid_params"] = params
    toy_config["output"] = {"path": str(tmp_path / "out")}
    path = str(_write_config(tmp_path, toy_config))
    monkeypatch.setattr(
        "bcflow.service.run_pipeline", lambda *_, **__: pytest.fail("computed")
    )

    assert main(["validate", path, "--json"]) == 1
    [error] = json.loads(capsys.readouterr().out)["errors"]
    assert error["variable"] == "tmax"
    assert error["loc"] == ["correction", "tmax", "regrid_params", "lookup"]

    assert main(["run", path, "--json"]) == 2
    final = _json_lines(capsys.readouterr().out)[-1]
    assert final["event"] == "run_finished" and final["status"] == "error"
    assert "correction.tmax.regrid_params.lookup" in final["error"]
    assert not (tmp_path / "out").exists()


def test_inspect_netcdf_station_folder_and_station_file(toy_paths, capsys):
    assert main(["inspect", str(toy_paths["hist_pr"]), "--json"]) == 0
    info = json.loads(capsys.readouterr().out)
    pr = next(v for v in info["variables"] if v["name"] == "pr")
    assert info["kind"] == "raster" and pr["units"] == "mm/day"
    assert info["time"]["start"] == "2000-01-01"

    assert main(["inspect", str(toy_paths["weather_dir"]), "--json"]) == 0
    folder = json.loads(capsys.readouterr().out)
    assert folder["kind"] == "station_folder" and folder["stations"] == [
        "ST01",
        "ST02",
        "ST03",
    ]

    assert main(["inspect", str(toy_paths["weather_dir"] / "ST01.csv"), "--json"]) == 0
    table = json.loads(capsys.readouterr().out)
    assert (
        table["columns"] == ["date", "precip", "tmax"]
        and table["time"]["start"] == "2000-01-01"
    )


def test_inspect_missing_path_exits_2(tmp_path, capsys):
    assert main(["inspect", str(tmp_path / "nothing.nc"), "--json"]) == 2
    assert "error" in json.loads(capsys.readouterr().out)


@pytest.mark.parametrize(
    "name", ["example_toy.yaml", "example_toy.json", "example_grid.yaml"]
)
def test_example_configs_are_valid(name, tmp_path, capsys):
    """The shipped examples must validate against the toy data, laid out as in
    the repository: configs/ next to data/toy/."""
    generate_toy_dataset(tmp_path / "data" / "toy")
    (tmp_path / "configs").mkdir()
    source = Path(__file__).resolve().parent.parent / "configs" / name
    target = tmp_path / "configs" / name
    target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

    assert main(["validate", str(target), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True


def test_json_and_yaml_configs_are_the_same():
    root = Path(__file__).resolve().parent.parent / "configs"
    as_yaml = yaml.safe_load((root / "example_toy.yaml").read_text(encoding="utf-8"))
    as_json = json.loads((root / "example_toy.json").read_text(encoding="utf-8"))
    assert as_yaml == as_json


def test_unsupported_config_suffix_is_rejected(toy_config, tmp_path, capsys):
    path = tmp_path / "config.toml"
    path.write_text("x = 1", encoding="utf-8")
    assert main(["validate", str(path), "--json"]) == 1
    assert (
        "Unsupported config format"
        in json.loads(capsys.readouterr().out)["errors"][0]["message"]
    )


@pytest.mark.parametrize(
    ("method", "group"),
    [
        ("mbcn", "none"),
        ("principal_components", "month"),
        ("npdf_transform", "none"),
    ],
)
def test_validate_accepts_multivariate_targets(
    toy_config, tmp_path, capsys, method, group
):
    cfg = copy.deepcopy(toy_config)
    cfg.pop("correction", None)
    cfg["targets"] = [
        {
            "name": "joint",
            "variables": ["tmax", "precip"],
            "method": method,
            "group": group,
        }
    ]

    assert main(["validate", str(_write_config(tmp_path, cfg)), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["valid"] is True and result["errors"] == []


def test_validate_reports_target_semantic_errors(toy_config, tmp_path, capsys):
    bad = copy.deepcopy(toy_config)
    bad.pop("correction", None)
    bad["targets"] = [
        {
            "name": "t_post",
            "variables": ["tmax"],
            "method": "extreme_values",  # family == "post"
            "post": [
                {"method": "scaling"},  # family != "post"
                {"method": "does_not_exist"},
            ],
        },
        {
            "name": "t_adjust_only",
            "variables": ["precip"],
            "method": "npdf_transform",  # min_vars == 2 & adjust_only
            "train_params": {"n_iter": 5},
        },
    ]

    assert main(["validate", str(_write_config(tmp_path, bad)), "--json"]) == 1
    messages = _errors_by_loc(json.loads(capsys.readouterr().out))

    assert "family 'post'" in messages[("tmax", ("targets", 0, "method"))]
    assert "family 'post'" in messages[("tmax", ("targets", 0, "post", 0, "method"))]
    assert "not registered" in messages[("tmax", ("targets", 0, "post", 1, "method"))]
    assert "at least 2 variables" in messages[("precip", ("targets", 1, "method"))]
    assert "adjust_only" in messages[("precip", ("targets", 1, "train_params"))]

    bad_unknown = copy.deepcopy(toy_config)
    bad_unknown.pop("correction", None)
    bad_unknown["targets"] = [
        {"name": "joint", "variables": ["tmax", "precip"], "method": "does_not_exist"}
    ]
    assert main(["validate", str(_write_config(tmp_path, bad_unknown)), "--json"]) == 1
    unknown_msgs = _errors_by_loc(json.loads(capsys.readouterr().out))
    assert "not registered" in unknown_msgs[(None, ("targets", 0, "method"))]


@pytest.mark.usefixtures("hide_pot")
def test_validate_reports_otc_non_projection_and_missing_pot_on_targets(
    toy_config, tmp_path, capsys
):
    bad = copy.deepcopy(toy_config)
    bad.pop("correction", None)
    bad["targets"] = [
        {
            "name": "joint_otc",
            "variables": ["tmax", "precip"],
            "method": "otc",
            "group": "none",
        }
    ]

    assert main(["validate", str(_write_config(tmp_path, bad)), "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    target_msgs = [
        e["message"] for e in result["errors"] if e["loc"] == ["targets", 0, "method"]
    ]
    assert any("does not support projection" in m for m in target_msgs)
    assert any("POT" in m and "pip install POT" in m for m in target_msgs)


def _validate(tmp_path: Path, capsys, cfg: dict) -> dict:
    """Result of `bcflow validate --json` for `cfg`."""
    code = main(["validate", str(_write_config(tmp_path, cfg)), "--json"])
    result = json.loads(capsys.readouterr().out)
    assert code == (0 if result["valid"] else 1)
    return result


def test_json_config_with_a_byte_order_mark_is_read(toy_config, tmp_path, capsys):
    """Windows PowerShell 5 writes one in front of UTF-8 text."""
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps(toy_config), encoding="utf-8-sig")
    assert main(["validate", str(path), "--json"]) == 0


@pytest.mark.parametrize(
    ("text", "encoding", "message"),
    [
        ("variables: [tmax]", "utf-16", "UTF-8"),
        ("variables: &a [*a]", "utf-8", "nested"),
        ("variables: " + "[" * 3000 + "]" * 3000, "utf-8", "nested"),
        ("model: {!!binary dG1heA==: 1}", "utf-8", "key"),
    ],
)
def test_config_file_that_cannot_be_used_is_named(
    tmp_path, capsys, text, encoding, message
):
    path = tmp_path / "broken.yaml"
    path.write_text(text, encoding=encoding)
    assert main(["validate", str(path), "--json"]) == 1
    [error] = json.loads(capsys.readouterr().out)["errors"]
    assert "broken.yaml" in error["message"] and message in error["message"]
    assert main(["run", str(path), "--json"]) == 2
    assert "broken.yaml" in _json_lines(capsys.readouterr().out)[-1]["error"]


def test_config_file_without_read_permission_is_named(
    toy_config, tmp_path, capsys, monkeypatch
):
    path = _write_config(tmp_path, toy_config)

    def refuse(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("bcflow.config_loader.Path.read_text", refuse)
    assert main(["run", str(path), "--json"]) == 2
    assert "cfg.yaml" in _json_lines(capsys.readouterr().out)[-1]["error"]


def test_parameter_named_like_a_variable_does_not_misplace_the_error(
    toy_config, tmp_path, capsys
):
    toy_config["targets"] = [
        {"name": "t", "variables": ["tmax"], "train_params": {"precip": float("nan")}}
    ]
    [error] = _validate(tmp_path, capsys, toy_config)["errors"]
    assert error["loc"] == ["targets", 0, "train_params", "precip"]
    assert error["variable"] is None


def test_validate_reports_settings_the_run_would_fail_on(toy_config, tmp_path, capsys):
    toy_config["correction"] = {
        "tmax": {
            "train_params": {"nquantile": 20},
            "adjust_params": {"interpolation": "linear"},
        },
        "precip": {"adapt_freq_thresh": "1 degC", "train_params": {"nquantiles": 50.0}},
    }
    toy_config["model"]["units"] = {"precip": "mm/(day", "tmax": "mm d-1"}

    messages = _errors_by_loc(_validate(tmp_path, capsys, toy_config))

    assert set(messages) == {
        ("tmax", ("correction", "tmax", "train_params", "nquantile")),
        ("tmax", ("correction", "tmax", "adjust_params", "interpolation")),
        ("tmax", ("model", "units", "tmax")),
        ("precip", ("correction", "precip", "adapt_freq_thresh")),
        ("precip", ("correction", "precip", "train_params", "nquantiles")),
        ("precip", ("model", "units", "precip")),
    }
    unknown = messages[("tmax", ("correction", "tmax", "train_params", "nquantile"))]
    assert "'nquantiles'" in unknown  # names what the method does take


def test_validate_checks_thresholds_of_targets_post_steps_and_custom_variables(
    toy_config, tmp_path, capsys
):
    toy_config["variables"] = ["precip", "evap"]
    toy_config["custom_variables"] = {
        "evap": {
            "units": "mm d-1",
            "kind": "*",
            "bounds": [0, None],
            "jitter_under_thresh": "0.01 mm/(day",
        }
    }
    toy_config["model"]["var_map"] = {"precip": "pr", "evap": "pr"}
    toy_config["model"]["units"] = {"precip": "kg m-2 s-1"}  # rain as a mass flux is fine
    toy_config["correction"] = {}
    toy_config["targets"] = [
        {
            "name": "rain",
            "variables": ["precip"],
            "method": "loci",
            "train_params": {"thresh": "1 degC"},
            "post": [
                {
                    "method": "extreme_values",
                    "train_params": {"cluster_thresh": "1 degC", "q": 0.9},
                }
            ],
        },
        {"name": "evap", "variables": ["evap"]},
    ]

    assert set(_errors_by_loc(_validate(tmp_path, capsys, toy_config))) == {
        ("precip", ("targets", 0, "train_params", "thresh")),
        ("precip", ("targets", 0, "post", 0, "train_params", "cluster_thresh")),
        ("precip", ("targets", 0, "post", 0, "train_params", "q")),
        ("evap", ("custom_variables", "evap", "jitter_under_thresh")),
    }


def test_validate_accepts_a_window_only_beside_a_text_group(
    toy_config, tmp_path, capsys
):
    """xsdba reads `window` and `add_dims` when `group` is text, and stops otherwise."""
    grouped = {"group": "time.dayofyear", "window": 15, "add_dims": ["station"]}
    toy_config["correction"] = {
        "tmax": {"method": "scaling", "train_params": grouped},
        "precip": {"method": "scaling", "train_params": {"window": 15}},
    }
    errors = _errors_by_loc(_validate(tmp_path, capsys, toy_config))
    assert set(errors) == {("precip", ("correction", "precip", "train_params", "window"))}


def test_validate_checks_the_parameters_a_target_ends_up_with(
    toy_config, tmp_path, capsys
):
    """A `correction.<var>` parameter counts only where the target does not set it."""
    toy_config["correction"] = {
        "tmax": {"train_params": {"nquantiles": 0}, "adjust_params": {"interpol": "x"}}
    }
    target = {"name": "t", "variables": ["tmax"], "train_params": {"nquantiles": 30}}
    toy_config["targets"] = [target, {"name": "p", "variables": ["precip"]}]
    assert set(_errors_by_loc(_validate(tmp_path, capsys, toy_config))) == {
        ("tmax", ("correction", "tmax", "adjust_params", "interpol"))
    }
    del target["train_params"], toy_config["correction"]["tmax"]["adjust_params"]
    assert set(_errors_by_loc(_validate(tmp_path, capsys, toy_config))) == {
        ("tmax", ("correction", "tmax", "train_params", "nquantiles"))
    }


def test_validate_refuses_a_univariate_method_for_several_variables(
    toy_config, tmp_path, capsys
):
    """The default method of a target is one, and the run stops on it."""
    toy_config["correction"] = {}
    toy_config["targets"] = [{"name": "j", "variables": ["precip", "tmax"]}]
    [error] = _validate(tmp_path, capsys, toy_config)["errors"]
    assert error["loc"] == ["targets", 0, "method"]
    assert "corrects one variable" in error["message"]


@pytest.mark.parametrize("as_target", [False, True])
def test_validate_asks_for_the_threshold_that_a_method_needs(
    toy_config, tmp_path, capsys, as_target
):
    toy_config["variables"] = ["tmax"]
    entry = {"method": "loci", "post": [{"method": "extreme_values"}]}
    toy_config["correction"] = {} if as_target else {"tmax": entry}
    prefix = ("correction", "tmax")
    if as_target:
        toy_config["targets"] = [{"name": "t", "variables": ["tmax"], **entry}]
        prefix = ("targets", 0)
    errors = _errors_by_loc(_validate(tmp_path, capsys, toy_config))
    assert set(errors) == {
        ("tmax", (*prefix, "train_params")),
        ("tmax", (*prefix, "post", 0, "train_params")),
    }
    assert "'thresh'" in errors[("tmax", (*prefix, "train_params"))]

    toy_config["correction"].setdefault("tmax", {})["adapt_freq_thresh"] = "20 degC"
    assert _validate(tmp_path, capsys, toy_config)["valid"]


@pytest.mark.parametrize(
    ("method", "step", "name", "value", "message"),
    [
        ("mbcn", "train", "base_kws", {"nquantiles": 0}, "nquantiles"),
        ("npdf_transform", "adjust", "base_kws", {"nquantiles": [0.9, 0.1]}, "nquantiles"),
        (
            "mbcn",
            "adjust",
            "base_kws_vars",
            {"precip": {"adapt_freq_thresh": "1 degC"}},
            "adapt_freq_thresh of precip '1 degC' cannot be converted to 'mm d-1'",
        ),
        ("dotc", "adjust", "adapt_freq_thresh", {"precip": "1 degC"}, "precip"),
        ("dotc", "adjust", "adapt_freq_thresh", "1 mm d-1", "'degC'"),
        ("dotc", "adjust", "adapt_freq_thresh", {"rain": "1 mm d-1"}, "'rain'"),
        ("dotc", "adjust", "adapt_freq_thresh", {"precip": "1 mm d-1"}, None),
        ("dotc", "adjust", "kind", {"rain": "*"}, "'rain'"),
        ("dotc", "adjust", "kind", {"precip": "*"}, None),
        ("mbcn", "adjust", "base_kws_vars", {"rain": {"kind": "*"}}, "'rain'"),
        ("mbcn", "adjust", "base_kws_vars", {"precip": "*"}, "base_kws_vars.precip"),
        ("mbcn", "adjust", "base_kws_vars", {"precip": {"kind": "*"}}, None),
    ],
)
def test_validate_looks_inside_the_parameters_of_joint_methods(
    toy_config, tmp_path, capsys, monkeypatch, method, step, name, value, message
):
    monkeypatch.setattr("bcflow.service.check_available", lambda spec: None)  # POT
    params = {f"{step}_params": {name: value}}
    target = {"name": "j", "variables": ["precip", "tmax"], "method": method}
    toy_config["targets"] = [{**target, "group": "none", **params}]
    toy_config["correction"] = {}
    result = _validate(tmp_path, capsys, toy_config)
    if message is None:
        assert result["valid"]
    else:
        [error] = result["errors"]
        assert error["loc"] == ["targets", 0, f"{step}_params", name]
        assert message in error["message"]


def test_validate_names_a_custom_unit_no_run_can_use(toy_config, tmp_path, capsys):
    toy_config["variables"], toy_config["correction"] = ["cloud"], {}
    toy_config["custom_variables"] = {"cloud": {"units": "fraction", "kind": "+"}}
    toy_config["model"]["var_map"] = {"cloud": "pr"}
    [error] = _validate(tmp_path, capsys, toy_config)["errors"]
    assert error["loc"] == ["custom_variables", "cloud", "units"]
    assert "'fraction' is not defined" in error["message"]


@pytest.mark.parametrize(
    ("change", "loc"),
    [
        ({"region": {"lat": [40, 41], "lon": [100, 101]}}, ["grid", "region"]),
        ({"lat_name": "latt"}, ["grid", "lat_name"]),
        ({"lon_name": "lonn"}, ["grid", "lon_name"]),
        ({"time_name": "tt"}, ["grid", "time_name"]),
        ({"units": {"tmax": "mm/(day"}}, ["grid", "units", "tmax"]),
        ({"units": {"tmax": "mm d-1"}}, ["grid", "units", "tmax"]),
    ],
)
def test_grid_error_points_at_the_wrong_setting(
    grid_config, tmp_path, capsys, change, loc
):
    grid_config["variables"] = ["tmax"]
    grid_config["correction"] = {}
    grid_config["grid"].update(change)
    [error] = _validate(tmp_path, capsys, grid_config)["errors"]
    assert (error["variable"], error["loc"]) == ("tmax", loc)
    assert "model." not in error["message"]


def test_correction_fields_that_targets_replace_are_reported(
    toy_config, tmp_path, capsys
):
    toy_config["targets"] = [
        {"name": "t", "variables": ["tmax"], "method": "scaling"},
        {"name": "p", "variables": ["precip"], "method": "scaling"},
    ]
    toy_config["correction"]["tmax"].pop("train_params")
    toy_config["correction"]["precip"] = {"adapt_freq": False}  # still used
    toy_config["output"] = {"path": str(tmp_path / "out")}

    result = _validate(tmp_path, capsys, toy_config)
    name = "targets:tmax:correction_ignored"
    [warning] = [w for w in result["warnings"] if w["name"].startswith("targets:")]
    assert (warning["name"], warning["loc"]) == (name, ["correction", "tmax"])
    assert warning["context"]["fields"] == ["group", "method", "window"]

    assert main(["run", str(tmp_path / "cfg.yaml"), "--json"]) == 0
    final = _json_lines(capsys.readouterr().out)[-1]
    assert [c["name"] for c in final["qa"] if c["name"].startswith("targets:")] == [name]


@pytest.mark.parametrize(
    ("time", "expected"),
    [
        (("time", [1, 2, 3]), None),
        (("time", ["a", "b", "c"]), None),
        (((), pd.Timestamp("2000-01-31")), ("2000-01-31", "2000-01-31", 1)),
    ],
)
def test_inspect_copes_with_any_time_coordinate(tmp_path, capsys, time, expected):
    path = tmp_path / "x.nc"
    xr.Dataset({"t": ("lat", [1.0, 2.0])}, coords={"time": time}).to_netcdf(path)
    assert main(["inspect", str(path), "--json"]) == 0
    info = json.loads(capsys.readouterr().out)["time"]
    assert (info and (info["start"], info["end"], info["n"])) == expected


def test_path_check_agrees_with_the_netcdf_library(tmp_path):
    """On Windows netCDF4 opens no path with accents, unless the system uses UTF-8."""
    path = tmp_path / "d\u1eef li\u1ec7u" / "x.nc"
    path.parent.mkdir()
    if _can_open_unicode_paths():
        check_netcdf_path(path)
        xr.Dataset().to_netcdf(path)
    else:
        with pytest.raises(ValueError, match="non-ASCII"):
            check_netcdf_path(path)
        with pytest.raises(PermissionError):
            xr.Dataset().to_netcdf(path)


@pytest.mark.parametrize(
    "broken", ["bcflow.loaders.TemporaryDirectory", "pathlib.Path.write_bytes"]
)
def test_path_check_does_not_take_a_full_disk_for_accents(monkeypatch, broken):
    def fail(*_args, **_kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(xr.Dataset, "to_netcdf", fail)
    assert not _can_open_unicode_paths.__wrapped__()  # the library alone fails
    monkeypatch.setattr(broken, fail)
    assert _can_open_unicode_paths.__wrapped__()


@pytest.mark.parametrize(
    ("method", "artifacts", "valid"),
    [
        ("npdf_transform", ["adj"], True),
        ("principal_components", ["adj"], False),
        ("principal_components", ["evaluation"], True),
    ],
)
def test_only_results_in_netcdf_need_a_folder_without_accents(
    toy_config, tmp_path, capsys, monkeypatch, method, artifacts, valid
):
    """principal_components needs an ASCII path only when adj.nc is requested."""
    monkeypatch.setattr("bcflow.loaders._can_open_unicode_paths", lambda: False)
    toy_config["correction"] = {}
    toy_config["targets"] = [
        {"name": "j", "variables": ["precip", "tmax"], "method": method}
    ]
    toy_config["output"] = {
        "path": str(tmp_path / "k\u1ebft qu\u1ea3"),
        "formats": ["csv"],
        "artifacts": artifacts,
    }
    assert _validate(tmp_path, capsys, toy_config)["valid"] is valid


def test_folder_netcdf_cannot_open_is_refused_before_computing(
    toy_config, grid_config, tmp_path, capsys, monkeypatch
):
    """The run used to compute everything, then fail to write a single file."""
    monkeypatch.setattr("bcflow.loaders._can_open_unicode_paths", lambda: False)
    monkeypatch.setattr(
        "bcflow.service.run_pipeline", lambda *_, **__: pytest.fail("computed")
    )
    folder = tmp_path / "k\u1ebft qu\u1ea3"

    # Default station run writes CSV only (no adj.nc) -> skips NetCDF path check.
    toy_config["output"] = {"path": str(folder / "stations")}
    assert _validate(tmp_path, capsys, toy_config)["valid"] is True

    # Explicit netcdf format is refused before computing.
    toy_config["output"] = {"path": str(folder / "out"), "formats": ["netcdf"]}
    [error] = _validate(tmp_path, capsys, toy_config)["errors"]
    assert error["loc"] == ["output", "path"] and "non-ASCII" in error["message"]

    assert main(["run", str(tmp_path / "cfg.yaml"), "--json"]) == 2
    assert "non-ASCII" in _json_lines(capsys.readouterr().out)[-1]["error"]
    assert not folder.exists()

    # Default grid run writes NetCDF -> refused before computing.
    grid_config["output"] = {"path": str(folder / "grid")}
    [grid_error] = _validate(tmp_path, capsys, grid_config)["errors"]
    assert grid_error["loc"] == ["output", "path"] and "non-ASCII" in grid_error["message"]


def test_output_path_that_is_a_regular_file_is_refused(
    toy_config, tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr(
        "bcflow.service.run_pipeline", lambda *_, **__: pytest.fail("computed")
    )
    target = tmp_path / "existing_file"
    target.write_text("not a directory", encoding="utf-8")
    toy_config["output"] = {"path": str(target)}

    [error] = _validate(tmp_path, capsys, toy_config)["errors"]
    assert error["loc"] == ["output", "path"] and "not a directory" in error["message"]
    assert main(["run", str(tmp_path / "cfg.yaml"), "--json"]) == 2


def test_cli_run_writes_flat_default_layout(toy_config, tmp_path, capsys):
    out_dir = tmp_path / "flat_out"
    toy_config["variables"] = ["precip"]
    toy_config["correction"] = {
        "precip": {
            "method": "quantile_delta_mapping",
            "train_params": {"nquantiles": 15},
        }
    }
    toy_config["output"] = {"path": str(out_dir)}
    cfg_path = tmp_path / "flat.yaml"
    cfg_path.write_text(yaml.safe_dump(toy_config), encoding="utf-8")

    assert main(["run", str(cfg_path)]) == 0
    assert sorted(
        p.relative_to(out_dir).as_posix() for p in out_dir.rglob("*") if p.is_file()
    ) == ["manifest.json", "precip/evaluation.csv", "precip/qdm.csv"]


def test_model_file_netcdf_cannot_open_is_reported(
    toy_config, toy_paths, tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr("bcflow.loaders._can_open_unicode_paths", lambda: False)
    path = tmp_path / "m\u00f4 h\u00ecnh.nc"
    path.write_bytes(toy_paths["sim_tasmax"].read_bytes())
    toy_config["variables"], toy_config["correction"] = ["tmax"], {}
    toy_config["model"]["sim"] = str(path)

    [error] = _validate(tmp_path, capsys, toy_config)["errors"]
    assert error["loc"] == ["model", "sim"] and "non-ASCII" in error["message"]
    assert main(["inspect", str(path), "--json"]) == 2
    assert "non-ASCII" in json.loads(capsys.readouterr().out)["error"]


def test_text_output_survives_a_legacy_code_page(toy_config, tmp_path, monkeypatch):
    """Redirected on Windows, stdout is often cp1252, which lacks many letters."""
    path = tmp_path / "tr\u1ea1m.yaml"
    path.write_text(yaml.safe_dump(toy_config), encoding="utf-8")
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252"))
    assert main(["validate", str(path)]) == 0
    sys.stdout.flush()
    assert "tr\\u1ea1m.yaml: valid" in raw.getvalue().decode("cp1252")
