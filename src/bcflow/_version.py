"""Installed versions of bcflow and other packages, kept in their own module so
writers.py and service.py can both use them without importing each other."""

from importlib.metadata import PackageNotFoundError, version


def get_installed_version(package: str) -> str:
    try:  # boundary: io
        return version(package)
    except PackageNotFoundError:  # running from a source tree that is not installed
        return "unknown"


def bcflow_version() -> str:
    return get_installed_version("bcflow")
