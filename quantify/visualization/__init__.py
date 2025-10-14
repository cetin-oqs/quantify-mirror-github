# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
The visualization module contains tools for real-time visualization as
well as utilities to help in plotting.

.. list-table::
    :header-rows: 1
    :widths: auto

    * - Import alias
      - Maps to
    * - :class:`!quantify.visualization.InstrumentMonitor`
      - :class:`.InstrumentMonitor`
    * - :class:`!quantify.visualization.PlotMonitor_pyqt`
      - :class:`.PlotMonitor_pyqt`
"""

import importlib
from types import ModuleType


def __getattr__(name: str) -> ModuleType:
    if name == "InstrumentMonitor":
        return importlib.import_module(
            "quantify.visualization.instrument_monitor"
        ).InstrumentMonitor
    if name == "PlotMonitor_pyqt":
        return importlib.import_module(
            "quantify.visualization.pyqt_plotmon"
        ).PlotMonitor_pyqt
    raise AttributeError(f"module {__name__} has no attribute {name}")


# Commented out because it messes up Sphinx and sphinx extensions
__all__ = ["PlotMonitor_pyqt", "InstrumentMonitor"]  # type: ignore
