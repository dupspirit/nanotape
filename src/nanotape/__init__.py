"""nanotape runtime utilities."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version as _pkg_version

try:
    __version__ = _pkg_version("nanotape")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = ["__version__"]
