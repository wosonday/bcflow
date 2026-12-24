"""Tests for calibration/validation periods: schema rules and their effect on a run."""

from __future__ import annotations

import copy
from datetime import date

import pytest
from pydantic import ValidationError

from bcflow.config_schema import PeriodsConfig
from bcflow.pipeline import run_pipeline


def test_overlapping_periods_rejected():
    with pytest.raises(ValidationError, match="overlap"):
        PeriodsConfig(calibration=("2000", "2010"), validation=("2010-06-01", "2015"))


def test_validation_requires_calibration():
    with pytest.raises(ValidationError, match="requires"):
        PeriodsConfig(validation=("2015", "2020"))


def test_start_after_end_rejected():
    with pytest.raises(ValidationError, match="after"):
        PeriodsConfig(calibration=("2010", "2000"))


def test_invalid_date_rejected():
    with pytest.raises(ValidationError, match="invalid date"):
        PeriodsConfig(calibration=("2000-13-01", "2010"))


def test_unquoted_yaml_years_and_dates_are_accepted():
    """YAML reads `2000` as an int and `2012-12-31` as a date; a non-coder
    should not have to know that and quote them."""
    p = PeriodsConfig.model_validate({"calibration": [2000, date(2012, 12, 31)]})
    assert p.calibration == ("2000", "2012-12-31")


def test_out_of_sample_evaluation_with_validation_period(toy_config):
    cfg = copy.deepcopy(toy_config)
    cfg["periods"] = {"calibration": ["2000", "2012"], "validation": ["2013", "2020"]}

    out = run_pipeline(cfg)

    for name in ("tmax", "precip"):
        res = out["results"][name]
        table = res["evaluation"]
        assert {"mean_bias", "sd_ratio", "qq_rmse", "rmse"} <= set(table["metric"])
        assert set(table["period"]) == {"calibration", "validation"}
        # The correction is applied to hist over BOTH periods, each day labelled.
        hist_eval = res["hist_eval"]
        assert set(hist_eval["period"].values) == {"calibration", "validation"}
        years = hist_eval["time"].dt.year
        assert int(years.min()) == 2000 and int(years.max()) == 2020
        assert {f"evaluation:{name}:calibration", f"evaluation:{name}:validation"} <= {
            c.name for c in out["qa"]
        }
    assert "wet_day_freq_diff" in set(out["results"]["precip"]["evaluation"]["metric"])
    assert not any(c.name.endswith(":in_sample") for c in out["qa"])
    done = next(c for c in out["qa"] if c.name == "train_adjust:tmax:done")
    assert done.context["calibration"]["start"].startswith("2000")
    assert done.context["calibration"]["end"].startswith("2012")


def test_without_periods_evaluation_is_in_sample_and_flagged(toy_config):
    out = run_pipeline(toy_config)
    assert set(out["results"]["tmax"]["evaluation"]["period"]) == {"calibration"}
    assert any(
        c.name == "evaluation:tmax:in_sample" and c.status == "warn" for c in out["qa"]
    )


@pytest.mark.parametrize(
    "thresh", ["1 foo", "1,0 mm d-1", "1 mm/(day", "1 mm**d", "mm()"]
)
def test_unusable_wet_day_threshold_costs_only_the_wet_day_metrics(toy_config, thresh):
    """They used to vanish without a word; the other variable must not pay for it."""
    toy_config["correction"] = {"precip": {"adapt_freq_thresh": thresh}}
    toy_config["targets"] = [
        {
            "name": "pair",
            "variables": ["precip", "tmax"],
            "method": "principal_components",
            "group": "none",
        }
    ]

    out = run_pipeline(toy_config)

    evaluation_qa = [c for c in out["qa"] if c.name.startswith("evaluation:")]
    assert not any(c.name.endswith(":skipped") for c in evaluation_qa)
    warned = [c for c in evaluation_qa if c.name.endswith(":wet_days_skipped")]
    assert [(c.name, c.status) for c in warned] == [
        ("evaluation:precip:calibration:wet_days_skipped", "warn")
    ]
    assert thresh in warned[0].message
    rain, heat = (
        set(out["results"][name]["evaluation"]["metric"]) for name in ("precip", "tmax")
    )
    assert "mean_bias" in rain and rain == heat


def test_calibration_period_outside_data_fails_clearly(toy_config):
    cfg = copy.deepcopy(toy_config)
    cfg["periods"] = {"calibration": ["1950", "1960"]}

    out = run_pipeline(cfg)

    assert out["results"] == {"tmax": None, "precip": None}
    assert any(
        c.name == "periods:tmax:ref:calibration_empty" and c.status == "fail"
        for c in out["qa"]
    )
