"""Per-variable correction defaults, keyed by swat-preprocessing variable names.

Station data follow the swatprep conventions: one CSV per station with a
`date` column and one column per variable, in fixed units (precip mm/day,
temperature degC, wind m/s, solar MJ/m2/day, humidity fraction 0-1). Each
variable therefore gets a sensible correction setup by default, and the
optional `correction:` block of config.yaml overrides any field for one
variable, e.g. `correction: {tmax: {group: dayofyear, window: 31}}`.

Defaults use Quantile Delta Mapping, which preserves the model's projected
changes in quantiles (Cannon et al., 2015, J. Climate 28(17), 6938-6959,
doi:10.1175/JCLI-D-14-00754.1), grouped by month.

Exact zeros (dry days) break the multiplicative methods: the adjustment
factor ref/hist of a quantile where hist is 0 is inf or NaN. As in Cannon
et al. (2015, section 3), values below a small trace threshold are replaced
by uniform random values below it before training and adjusting, and set
back to 0 afterwards (`jitter_under_thresh`).

With a gridded reference the model is regridded onto it first (regrid.py):
precipitation conservatively, so area totals of rain are kept (Jones, 1999,
Mon. Wea. Rev. 127(9), 2204-2210), the other variables bilinearly.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from .discovery import MethodMeta

VARIABLES = ("precip", "tmax", "tmin", "wind", "solar", "humidity")

GROUPS = ("dayofyear", "month", "season", "none")


@dataclass(frozen=True)
class VariableSpec:
    """Everything needed to correct one variable."""

    name: str
    units: str  # units of the station data (swatprep convention)
    kind: str  # "+" additive (temperature), "*" multiplicative (precip, wind, ...)
    method: str = "quantile_delta_mapping"
    group: str = "month"  # "dayofyear" | "month" | "season" | "none"
    window: int = 1  # days around each day of year; only used with group="dayofyear"
    adapt_freq: bool = False
    adapt_freq_thresh: str | None = None
    train_params: dict[str, Any] = field(default_factory=dict)
    adjust_params: dict[str, Any] = field(default_factory=dict)
    bounds: tuple[float | None, float | None] = (None, None)  # physical limits
    jitter_under_thresh: str | None = (
        None  # trace threshold for exact zeros, e.g. "0.01 mm d-1"
    )
    # How the model is put on a gridded reference (regrid.py); unused with stations.
    regrid: str = "bilinear"
    regrid_params: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in ("+", "*"):
            raise ValueError(
                f"variable {self.name!r}: kind must be '+' or '*', got {self.kind!r}"
            )
        if self.kind == "*" and (self.bounds[0] is None or self.bounds[0] < 0.0):
            raise ValueError(
                f"variable {self.name!r}: kind '*' requires a non-negative lower bound, "
                f"got {self.bounds[0]!r}"
            )


DEFAULTS: dict[str, VariableSpec] = {
    "precip": VariableSpec(
        name="precip",
        units="mm d-1",
        kind="*",
        adapt_freq=True,  # matches the observed share of wet days
        adapt_freq_thresh="1 mm d-1",  # ETCCDI wet-day threshold
        adjust_params={"interp": "nearest"},
        bounds=(0.0, None),
        jitter_under_thresh="0.01 mm d-1",
        regrid="conservative",  # keeps area totals of rain (Jones, 1999)
    ),
    "tmax": VariableSpec(name="tmax", units="degC", kind="+"),
    "tmin": VariableSpec(name="tmin", units="degC", kind="+"),
    "wind": VariableSpec(name="wind", units="m s-1", kind="*", bounds=(0.0, None)),
    "solar": VariableSpec(
        name="solar", units="MJ m-2 d-1", kind="*", bounds=(0.0, None)
    ),
    "humidity": VariableSpec(name="humidity", units="1", kind="+", bounds=(0.0, 1.0)),
}


def resolve(name: str, overrides: dict[str, Any] | None = None) -> VariableSpec:
    """The default spec of `name`, with the given fields replaced."""
    return replace(DEFAULTS[name], **(overrides or {}))


def resolve_method_params(
    spec: VariableSpec,
    meta: MethodMeta,
    *,
    explicit_train: dict[str, Any] | None = None,
    explicit_adjust: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Merge the parameters key by key: method, variable, `spec`, then the explicit ones."""
    train = {
        **dict(meta.default_train_params),
        **spec.train_params,
        **(explicit_train or {}),
    }
    adjust = dict(meta.default_adjust_params)
    default_spec = DEFAULTS.get(spec.name)
    default_adjust = default_spec.adjust_params if default_spec is not None else {}
    if meta.uses_quantiles:  # interp of precip is not meant for the other methods
        adjust.update(default_adjust)
    if spec.adjust_params != default_adjust:
        adjust.update(spec.adjust_params)
    if explicit_adjust:
        adjust.update(explicit_adjust)
    return train, adjust
