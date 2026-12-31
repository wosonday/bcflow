"""A wrong config must be rejected when it is validated, before any data file is opened."""

from __future__ import annotations

import copy
from typing import get_args

import pytest
import yaml
from pydantic import ValidationError

from bcflow.config_schema import OutputConfig, TargetConfig, VariableName, load_config
from bcflow.discovery import get_method_meta
from bcflow.variables import (
    DEFAULTS,
    VARIABLES,
    VariableSpec,
    resolve,
    resolve_method_params,
)


def test_valid_config_loads(toy_config):
    cfg = load_config(toy_config)
    assert cfg.variables == ["tmax", "precip"]
    assert cfg.spec("precip").adapt_freq_thresh == "0.5 mm d-1"


@pytest.mark.parametrize(
    "text", ["[1, .nan]", "-.inf", "{.nan: 1}", "{2000-01-01: 1}", "&a [*a]"]
)
def test_parameter_json_cannot_hold_is_refused_with_its_place(toy_config, text):
    """The run saves config.json after computing, too late to refuse a value."""
    toy_config["correction"]["tmax"]["regrid_params"] = {"lookup": yaml.safe_load(text)}
    with pytest.raises(ValidationError, match="not valid in JSON") as info:
        load_config(toy_config)
    assert [e["loc"] for e in info.value.errors()] == [
        ("correction", "tmax", "regrid_params", "lookup")
    ]


def test_every_non_finite_value_is_reported_at_once(toy_config):
    """A form highlights each place, so none may hide the others or an unknown key."""
    nan, inf = float("nan"), float("inf")
    bad = {"train_params": {"a": nan, "fine": 1}, "adjust_params": {"a": inf}}
    toy_config["correction"]["tmax"] = {
        **bad,
        "regrid_params": {"a": nan},
        "post": [{"method": "x", **bad}],
    }
    toy_config["targets"] = [{"name": "t", "variables": ["tmax"], **bad}]
    toy_config["custom_variables"] = {
        "evap": {
            "units": "mm d-1",
            "kind": "*",
            "bounds": [0, inf],
            "regrid_params": {"a": nan},
        }
    }
    region = {"lat": [-inf, "inf"], "lon": ["nan", 110]}  # YAML text counts as well
    toy_config["grid"] = {"path": "obs.nc", "var_map": {}, "region": region}
    toy_config["typo"] = 1

    with pytest.raises(ValidationError) as info:
        load_config(toy_config)

    assert {".".join(map(str, e["loc"])) for e in info.value.errors()} == {
        "correction.tmax.train_params.a",
        "correction.tmax.adjust_params.a",
        "correction.tmax.regrid_params.a",
        "correction.tmax.post.0.train_params.a",
        "correction.tmax.post.0.adjust_params.a",
        "targets.0.train_params.a",
        "targets.0.adjust_params.a",
        "custom_variables.evap.bounds.1",
        "custom_variables.evap.regrid_params.a",
        "grid.region.lat.0",
        "grid.region.lat.1",
        "grid.region.lon.0",
        "typo",
    }


def test_variable_names_match_the_defaults():
    assert set(get_args(VariableName)) == set(VARIABLES) == set(DEFAULTS)


def test_spec_merges_defaults_and_overrides(toy_config):
    cfg = load_config(toy_config)
    precip, tmax = cfg.spec("precip"), cfg.spec("tmax")
    # overridden
    assert precip.group == "none" and precip.method == "empirical_quantile_mapping"
    assert tmax.group == "dayofyear" and tmax.window == 15
    # kept from the defaults
    assert (
        precip.kind == "*"
        and precip.adapt_freq is True
        and precip.bounds == (0.0, None)
    )
    assert tmax.kind == "+" and tmax.units == "degC"


def test_defaults_alone_are_valid(toy_config):
    raw = copy.deepcopy(toy_config)
    del raw["correction"]
    cfg = load_config(raw)
    assert cfg.spec("precip").adapt_freq_thresh == "1 mm d-1"
    assert cfg.spec("tmax").group == "month"


def test_model_path_replaces_var_placeholder(toy_config):
    cfg = load_config(toy_config)
    assert cfg.model.path("hist", "precip").endswith("model_hist_pr.nc")
    assert cfg.model.path("sim", "tmax").endswith("model_sim_tasmax.nc")


def test_unknown_variable_rejected(toy_config):
    bad = copy.deepcopy(toy_config)
    bad["variables"] = ["tmax", "rain"]
    with pytest.raises(ValidationError):
        load_config(bad)


def test_variable_without_var_map_entry_rejected(toy_config):
    bad = copy.deepcopy(toy_config)
    bad["variables"] = ["tmax", "precip", "tmin"]
    with pytest.raises(ValidationError, match="var_map"):
        load_config(bad)


def test_duplicated_variable_rejected(toy_config):
    bad = copy.deepcopy(toy_config)
    bad["variables"] = ["tmax", "tmax"]
    with pytest.raises(ValidationError, match="more than once"):
        load_config(bad)


def test_correction_for_unlisted_variable_rejected(toy_config):
    bad = copy.deepcopy(toy_config)
    bad["variables"] = ["tmax"]
    with pytest.raises(ValidationError, match="precip"):
        load_config(bad)


def test_adapt_freq_without_threshold_rejected(toy_config):
    bad = copy.deepcopy(toy_config)
    bad["correction"]["tmax"]["adapt_freq"] = True  # tmax has no default threshold
    with pytest.raises(ValidationError, match="adapt_freq_thresh"):
        load_config(bad)


@pytest.mark.parametrize(
    "override",
    [{"group": "week"}, {"window": 0}, {"kind": "+"}],  # kind is fixed per variable
)
def test_invalid_correction_rejected(toy_config, override):
    bad = copy.deepcopy(toy_config)
    bad["correction"]["tmax"].update(override)
    with pytest.raises(ValidationError):
        load_config(bad)


def test_file_pattern_needs_a_placeholder(toy_config):
    bad = copy.deepcopy(toy_config)
    bad["stations"]["file_pattern"] = "station.csv"
    with pytest.raises(ValidationError, match="file_pattern"):
        load_config(bad)


def test_search_radius_is_bounded(toy_config):
    bad = copy.deepcopy(toy_config)
    bad["model"]["search_radius"] = 6
    with pytest.raises(ValidationError):
        load_config(bad)


def test_old_match_key_is_rejected(toy_config):
    bad = copy.deepcopy(toy_config)
    bad["stations"]["match_key"] = "name"
    with pytest.raises(ValidationError):
        load_config(bad)


def test_multiplicative_variable_requires_non_negative_lower_bound():
    with pytest.raises(ValueError, match="non-negative lower bound"):
        VariableSpec(name="x", units="1", kind="*", bounds=(None, None))
    with pytest.raises(ValueError, match="non-negative lower bound"):
        VariableSpec(name="x", units="1", kind="*", bounds=(-0.1, None))
    with pytest.raises(ValueError, match="kind must be"):
        VariableSpec(name="x", units="1", kind="/", bounds=(0.0, None))


def test_resolve_method_params_parity():
    train_qdm, adjust_qdm = resolve_method_params(
        DEFAULTS["precip"], get_method_meta("quantile_delta_mapping")
    )
    assert train_qdm == {"nquantiles": 50}
    assert adjust_qdm == {"interp": "nearest", "extrapolation": "constant"}

    train_eqm, adjust_eqm = resolve_method_params(
        DEFAULTS["tmax"], get_method_meta("empirical_quantile_mapping")
    )
    assert train_eqm == {"nquantiles": 50}
    assert adjust_eqm == {"interp": "linear", "extrapolation": "constant"}

    train_sc, adjust_sc = resolve_method_params(
        DEFAULTS["precip"], get_method_meta("scaling")
    )
    assert train_sc == {}
    assert adjust_sc == {}
    assert "nquantiles" not in adjust_sc
    assert "extrapolation" not in adjust_sc
    assert "interp" not in adjust_sc


def test_resolve_method_params_explicit_adjust_on_scaling_passes_through():
    spec = resolve(
        "precip", {"method": "scaling", "adjust_params": {"interp": "linear"}}
    )
    train, adjust = resolve_method_params(spec, get_method_meta("scaling"))
    assert train == {}
    assert adjust == {"interp": "linear"}

    _, explicit_adjust = resolve_method_params(
        DEFAULTS["precip"],
        get_method_meta("scaling"),
        explicit_adjust={"interp": "nearest"},
    )
    assert explicit_adjust == {"interp": "nearest"}


@pytest.mark.parametrize(
    ("method", "correction", "target", "expected"),
    [
        (
            "quantile_delta_mapping",
            {},
            {},
            {"interp": "nearest", "extrapolation": "constant"},
        ),
        (
            "quantile_delta_mapping",
            {"rank_window": False},
            {"extrapolation": "nan"},
            {"interp": "nearest", "extrapolation": "nan", "rank_window": False},
        ),
        (
            "quantile_delta_mapping",
            {"interp": "linear"},
            {},
            {"interp": "linear", "extrapolation": "constant"},
        ),
        # loci interpolates linearly by itself: the default of precip is not meant for it
        ("loci", {"skip_input_checks": True}, {}, {"skip_input_checks": True}),
    ],
)
def test_adjust_params_keep_the_defaults_they_do_not_name(
    toy_config, method, correction, target, expected
):
    """precip has interp: nearest, and any other parameter used to remove it."""
    toy_config["correction"]["precip"] = {"method": method, "adjust_params": correction}
    spec = load_config(toy_config).spec("precip")
    _, adjust = resolve_method_params(
        spec, get_method_meta(method), explicit_adjust=target
    )
    assert adjust == expected


def test_season_group_accepted(toy_config):
    raw = copy.deepcopy(toy_config)
    raw["correction"]["tmax"] = {"group": "season"}
    cfg = load_config(raw)
    assert cfg.spec("tmax").group == "season"


def test_window_with_group_none_rejected(toy_config):
    bad = copy.deepcopy(toy_config)
    bad["correction"]["precip"]["group"] = "none"
    bad["correction"]["precip"]["window"] = 5
    with pytest.raises(ValidationError, match="window > 1"):
        load_config(bad)


def test_post_config_shape_and_extra_forbid(toy_config):
    raw = copy.deepcopy(toy_config)
    raw["correction"]["precip"]["post"] = [
        {
            "method": "extreme_values",
            "train_params": {"cluster_thresh": "10 mm d-1"},
            "adjust_params": {"interp": "linear"},
        }
    ]
    cfg = load_config(raw)
    assert len(cfg.correction["precip"].post) == 1
    assert cfg.correction["precip"].post[0].method == "extreme_values"
    assert cfg.correction["precip"].post[0].train_params == {
        "cluster_thresh": "10 mm d-1"
    }
    assert cfg.spec("precip").method == "empirical_quantile_mapping"

    bad = copy.deepcopy(raw)
    bad["correction"]["precip"]["post"][0]["unknown_field"] = 123
    with pytest.raises(ValidationError):
        load_config(bad)


def test_pool_dims_accepted_and_excluded_from_spec(toy_config):
    raw = copy.deepcopy(toy_config)
    raw["correction"]["tmax"]["pool_dims"] = ["station"]
    cfg = load_config(raw)
    assert cfg.correction["tmax"].pool_dims == ["station"]
    assert cfg.spec("tmax").window == 15


def test_custom_variables_valid_and_spec_with_overrides(toy_config):
    raw = copy.deepcopy(toy_config)
    raw["variables"] = ["tmax", "precip", "evap"]
    raw["model"]["var_map"]["evap"] = "evspsbl"
    raw["custom_variables"] = {
        "evap": {
            "units": "mm d-1",
            "kind": "*",
            "bounds": [0.0, None],
            "regrid": "conservative",
        }
    }
    raw["correction"]["evap"] = {
        "group": "season",
        "pool_dims": ["station"],
        "post": [{"method": "extreme_values"}],
    }
    cfg = load_config(raw)
    spec = cfg.spec("evap")
    assert spec.name == "evap"
    assert spec.units == "mm d-1"
    assert spec.kind == "*"
    assert spec.bounds == (0.0, None)
    assert spec.regrid == "conservative"
    assert spec.group == "season"


def test_custom_variables_collision_and_empty_rejected(toy_config):
    bad_collision = copy.deepcopy(toy_config)
    bad_collision["custom_variables"] = {
        "precip": {"units": "mm d-1", "kind": "*", "bounds": [0.0, None]}
    }
    with pytest.raises(ValidationError, match="collides"):
        load_config(bad_collision)

    bad_empty = copy.deepcopy(toy_config)
    bad_empty["custom_variables"] = {"   ": {"units": "degC", "kind": "+"}}
    with pytest.raises(ValidationError, match="empty or whitespace"):
        load_config(bad_empty)


def test_unknown_variable_in_mappings_rejected(toy_config, grid_config):
    for base, section, key in [
        (toy_config, "model", "var_map"),
        (toy_config, "model", "units"),
        (grid_config, "grid", "var_map"),
        (grid_config, "grid", "units"),
    ]:
        bad = copy.deepcopy(base)
        bad[section].setdefault(key, {})["ghost"] = "gh"
        with pytest.raises(ValidationError, match="ghost"):
            load_config(bad)

    bad_corr = copy.deepcopy(toy_config)
    bad_corr["correction"]["ghost"] = {}
    with pytest.raises(ValidationError, match="ghost"):
        load_config(bad_corr)


def test_custom_variables_bounds_validation(toy_config):
    for bounds in ([None, None], [-0.1, None], [10.0, 5.0]):
        bad = copy.deepcopy(toy_config)
        bad["custom_variables"] = {
            "evap": {"units": "mm d-1", "kind": "*", "bounds": bounds}
        }
        with pytest.raises(ValidationError):
            load_config(bad)


def test_config_schema_does_not_import_xsdba():
    import os
    import subprocess
    import sys

    env = os.environ.copy()
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, bcflow.config_schema; assert 'xsdba' not in sys.modules",
        ],
        check=True,
        env=env,
    )


def test_output_config_defaults_and_resolved_values(toy_config, grid_config):
    default_out = OutputConfig()
    assert default_out.formats is None
    assert default_out.artifacts == ["evaluation"]
    assert default_out.layout == "flat"
    assert default_out.resolved_artifacts() == ["evaluation"]

    all_out = OutputConfig(artifacts="all")
    assert all_out.resolved_artifacts() == [
        "adj",
        "evaluation",
        "change_signal",
        "hist_eval",
        "qa",
        "config",
    ]
    assert OutputConfig(artifacts=[]).resolved_artifacts() == []

    assert load_config(toy_config).resolved_output_formats() == ["csv"]
    assert load_config(grid_config).resolved_output_formats() == ["netcdf"]
    explicit = copy.deepcopy(toy_config)
    explicit["output"] = {"formats": ["netcdf", "csv"]}
    assert load_config(explicit).resolved_output_formats() == ["netcdf", "csv"]


@pytest.mark.parametrize(
    "output",
    [
        {"formats": []},
        {"formats": ["csv", "csv"]},
        {"formats": ["excel"]},
        {"artifacts": ["qa", "qa"]},
        {"artifacts": ["unknown"]},
        {"layout": "nested"},
    ],
)
def test_output_config_rejects_invalid_and_duplicate_values(output):
    with pytest.raises(ValidationError):
        OutputConfig.model_validate(output)


def test_target_config_valid_univariate_and_multivariate(toy_config):
    uni = TargetConfig(
        name="tmax_uni",
        variables=["tmax"],
        method="quantile_delta_mapping",
        group="month",
        window=1,
    )
    assert uni.variables == ["tmax"]

    multi = TargetConfig(
        name="joint",
        variables=["tmax", "precip"],
        method="mbcn",
        group="none",
        pool_dims=["station"],
        train_params={"n_iter": 5},
    )
    assert multi.group == "none" and multi.pool_dims == ["station"]

    raw = copy.deepcopy(toy_config)
    raw["targets"] = [multi.model_dump()]
    cfg = load_config(raw)
    assert cfg.targets is not None
    assert cfg.resolved_targets() == cfg.targets


def test_resolved_targets_derives_univariate_defaults_when_omitted(toy_config):
    raw = copy.deepcopy(toy_config)
    raw["correction"]["tmax"]["pool_dims"] = ["station"]
    raw["correction"]["precip"]["post"] = [
        {"method": "extreme_values", "train_params": {"cluster_thresh": "10 mm d-1"}}
    ]
    cfg = load_config(raw)
    targets = cfg.resolved_targets()
    assert [t.name for t in targets] == ["tmax", "precip"]

    tmax_t, precip_t = targets
    assert tmax_t.variables == ["tmax"]
    assert tmax_t.method == "empirical_quantile_mapping"
    assert tmax_t.group == "dayofyear"
    assert tmax_t.window == 15
    assert tmax_t.pool_dims == ["station"]
    assert tmax_t.train_params == {"nquantiles": 15}
    assert tmax_t.adjust_params == {}
    assert tmax_t.post == []

    assert precip_t.variables == ["precip"]
    assert precip_t.method == "empirical_quantile_mapping"
    assert precip_t.group == "none"
    assert precip_t.window == 1
    assert precip_t.train_params == {"nquantiles": 15}
    assert precip_t.adjust_params == {"interp": "linear", "extrapolation": "constant"}
    assert len(precip_t.post) == 1 and precip_t.post[0].method == "extreme_values"

    # Without explicit correction.precip.adjust_params, derived TargetConfig leaves it empty.
    raw_defaults = copy.deepcopy(toy_config)
    del raw_defaults["correction"]
    default_precip = load_config(raw_defaults).resolved_targets()[1]
    assert default_precip.train_params == {}
    assert default_precip.adjust_params == {}


def test_target_config_rejections(toy_config):
    with pytest.raises(ValidationError, match="empty or whitespace"):
        TargetConfig(name="   ", variables=["tmax"])

    with pytest.raises(ValidationError, match="more than once"):
        TargetConfig(name="dup", variables=["tmax", "tmax"])

    with pytest.raises(ValidationError, match="window > 1"):
        TargetConfig(name="bad_win", variables=["tmax"], group="none", window=5)

    for grp in ("month", "dayofyear", "season"):
        with pytest.raises(ValidationError, match="mbcn"):
            TargetConfig(
                name="joint",
                variables=["tmax", "precip"],
                method="mbcn",
                group=grp,
            )

    # extreme_values fails on joint data, or empties a station if its threshold has no unit.
    with pytest.raises(ValidationError, match="one variable at a time"):
        TargetConfig(
            name="joint",
            variables=["tmax", "precip"],
            method="npdf_transform",
            post=[{"method": "extreme_values"}],
        )

    with pytest.raises(ValidationError):
        TargetConfig(name="extra", variables=["tmax"], unknown_key=1)


def test_pipeline_targets_partition_validation(toy_config):
    bad_empty = copy.deepcopy(toy_config)
    bad_empty["targets"] = []
    with pytest.raises(ValidationError, match="must not be empty"):
        load_config(bad_empty)

    bad_dup_name = copy.deepcopy(toy_config)
    bad_dup_name["targets"] = [
        {"name": "same", "variables": ["tmax"]},
        {"name": "same", "variables": ["precip"]},
    ]
    with pytest.raises(ValidationError, match="duplicate target name"):
        load_config(bad_dup_name)

    bad_unknown = copy.deepcopy(toy_config)
    bad_unknown["targets"] = [
        {"name": "t1", "variables": ["tmax", "tmin"]},
        {"name": "t2", "variables": ["precip"]},
    ]
    with pytest.raises(ValidationError, match="not in variables"):
        load_config(bad_unknown)

    bad_overlap = copy.deepcopy(toy_config)
    bad_overlap["targets"] = [
        {"name": "t1", "variables": ["tmax", "precip"]},
        {"name": "t2", "variables": ["precip"]},
    ]
    with pytest.raises(ValidationError, match="more than one target"):
        load_config(bad_overlap)

    bad_uncovered = copy.deepcopy(toy_config)
    bad_uncovered["targets"] = [{"name": "t1", "variables": ["tmax"]}]
    with pytest.raises(ValidationError, match="not covered"):
        load_config(bad_uncovered)


@pytest.mark.parametrize(
    ("regrid", "params", "message"),
    [
        ("idw", {"neighbors": 1}, "no parameter.*neighbors"),
        ("idw", {"neighbours": 0}, "neighbours"),
        ("idw", {"neighbours": 17}, "neighbours"),
        ("idw", {"neighbours": "four"}, "neighbours"),
        ("idw", {"neighbours": 4.5}, "neighbours"),
        ("idw", {"neighbours": None}, "neighbours"),
        ("idw", {"power": 0}, "power"),
        ("idw", {"power": "two"}, "power"),
        ("bilinear", {"power": 2}, "only 'idw'"),
        (None, {"power": 2}, "only 'idw'"),
    ],
)
def test_regrid_params_that_would_be_ignored_are_refused(
    toy_config, regrid, params, message
):
    toy_config["correction"]["tmax"].update(regrid=regrid, regrid_params=params)
    with pytest.raises(ValidationError, match=f"correction.tmax.*{message}"):
        load_config(toy_config)


@pytest.mark.parametrize(
    "params", [{"neighbours": 8, "power": 1.5}, {"neighbours": "4.0", "power": "2"}]
)
def test_idw_params_are_accepted(toy_config, params):
    toy_config["correction"]["tmax"].update(regrid="idw", regrid_params=params)
    assert load_config(toy_config).spec("tmax").regrid_params == params
