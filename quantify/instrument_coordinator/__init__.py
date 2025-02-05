# Repository: https://gitlab.com/quantify-os/quantify-scheduler
# Licensed according to the LICENCE file on the main branch
"""
Standard library of instrument coordinators.

.. list-table::
    :header-rows: 1
    :widths: auto

    * - Import alias
      - Target
    * - :class:`.InstrumentCoordinator`
      - :class:`!quantify.instrument_coordinator.InstrumentCoordinator`

"""

from quantify.instrument_coordinator import InstrumentCoordinator

__all__ = ["InstrumentCoordinator"]
