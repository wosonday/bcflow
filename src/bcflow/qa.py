"""QA primitives used throughout the bias-correction pipeline.

Core idea (ported from swatprep/qa.py): instead of scattered raise/
warnings.warn() calls, every processing step appends a QACheck to one shared
list passed through the pipeline. The final result carries that list, so a
frontend can render it as a pass/warn/fail table -- no warning "disappears"
into stderr, which warnings.warn() cannot guarantee behind a user interface.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from textwrap import shorten
from typing import Any, Literal

Status = Literal["pass", "warn", "fail"]


@dataclass
class QACheck:
    """Check passed through the pipeline."""

    name: str
    status: Status
    message: str
    context: dict[str, Any] = field(default_factory=dict)

    def is_ok(self) -> bool:
        """True unless the status is 'fail'."""
        return self.status in ("pass", "warn")

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "message": self.message,
            "context": self.context,
        }


def failures(checks: list[QACheck]) -> list[QACheck]:
    """Only the checks with status 'fail'."""
    return [c for c in checks if c.status == "fail"]


def warnings_only(checks: list[QACheck]) -> list[QACheck]:
    """Only the checks with status 'warn'."""
    return [c for c in checks if c.status == "warn"]


def all_pass(checks: list[QACheck]) -> bool:
    """True if no check has status 'fail'."""
    return not failures(checks)


def describe_error(exc: BaseException) -> str:
    """Text of `exc`; if another error is behind it, its first line and that cause.

    xsdba only says "... failed on block with coords ..." and keeps the real error in
    __cause__, where a report would not show it.
    """
    root = exc
    while root.__cause__ is not None:
        root = root.__cause__
    text, cause = str(exc), str(root)
    if root is exc or (cause and cause in text):
        return text
    first_line = text.split("\n", 1)[0]
    return f"{first_line} Cause: {type(root).__name__}: {shorten(cause, 500)}"
