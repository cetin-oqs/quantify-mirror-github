# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
.. list-table::
    :header-rows: 1
    :widths: 1 2

    * - Import alias
      - Maps to
    * - :class:`!quantify.instrument_coordinator.components.InstrumentCoordinatorComponentBase`
      - :class:`.InstrumentCoordinatorComponentBase`
    * - :class:`!quantify.instrument_coordinator.components.QbloxSchedulerInstrumentCoordinatorComponent`
      - :class:`.QbloxSchedulerInstrumentCoordinatorComponent`
"""  # noqa: E501

from .base import InstrumentCoordinatorComponentBase
from .qblox_scheduler import QbloxSchedulerInstrumentCoordinatorComponent

__all__ = [
    "InstrumentCoordinatorComponentBase",
    "QbloxSchedulerInstrumentCoordinatorComponent",
]
