# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Identification (``IDN``) support for quantify's software-only instruments."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version


def _get_quantify_version() -> str:
    try:
        return version("quantify")
    except PackageNotFoundError:
        return "unknown"


_quantify_version = _get_quantify_version()


class QuantifyIDNMixin:
    """
    Gives a qcodes ``Instrument`` without a hardware connection a fixed ``IDN``.

    The default qcodes ``get_idn`` sends ``*IDN?`` through ``ask``. Quantify's
    software-only instruments have no ``ask``, so that query fails and qcodes logs
    a warning with a traceback. Since qcodes 0.62 a plain ``snapshot()`` reads
    ``IDN`` when its cache is empty, so the warning shows up in normal use.

    Put this mixin before ``Instrument`` in the base classes.
    """

    def get_idn(self) -> dict[str, str | None]:
        """Return the identification of this quantify instrument."""
        return {
            "vendor": "Quantify",
            "model": f"{self.__module__}.{self.__class__.__name__}",
            "serial": self.name,  # type: ignore[attr-defined]
            "firmware": _quantify_version,
        }
