"""Public API, loaded on demand so discovery needs only the standard library."""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .adjust import run_variable
    from .cli import main
    from .config_schema import OutputConfig, PipelineConfig, load_config
    from .pipeline import run_pipeline
    from .qa import QACheck, all_pass, failures, warnings_only
    from .variables import DEFAULTS, VARIABLES, VariableSpec
    from .writers import (
        write_evaluation_csv,
        write_hist_eval_csv,
        write_run,
        write_station_csv,
    )

_EXPORT_MODULES = {
    "main": ".cli",
    "run_pipeline": ".pipeline",
    "run_variable": ".adjust",
    "write_run": ".writers",
    "write_station_csv": ".writers",
    "write_evaluation_csv": ".writers",
    "write_hist_eval_csv": ".writers",
    "load_config": ".config_schema",
    "OutputConfig": ".config_schema",
    "PipelineConfig": ".config_schema",
    "VariableSpec": ".variables",
    "VARIABLES": ".variables",
    "DEFAULTS": ".variables",
    "QACheck": ".qa",
    "all_pass": ".qa",
    "failures": ".qa",
    "warnings_only": ".qa",
}

__all__ = [
    "DEFAULTS",
    "VARIABLES",
    "OutputConfig",
    "PipelineConfig",
    "QACheck",
    "VariableSpec",
    "all_pass",
    "failures",
    "load_config",
    "main",
    "run_pipeline",
    "run_variable",
    "warnings_only",
    "write_evaluation_csv",
    "write_hist_eval_csv",
    "write_run",
    "write_station_csv",
]


def __getattr__(name: str):
    module = _EXPORT_MODULES.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module, __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
