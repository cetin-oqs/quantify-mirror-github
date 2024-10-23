"""
.. list-table::
    :header-rows: 1
    :widths: auto

    * - Import alias
      - Target
    * - :class:`.QuantumDevice`
      - :class:`!quantify.QuantumDevice`
    * - :class:`.Schedule`
      - :class:`!quantify.Schedule`
    * - :class:`.Resource`
      - :class:`!quantify.Resource`
    * - :class:`.ClockResource`
      - :class:`!quantify.ClockResource`
    * - :class:`.BasebandClockResource`
      - :class:`!quantify.BasebandClockResource`
    * - :class:`.DigitalClockResource`
      - :class:`!quantify.DigitalClockResource`
    * - :class:`.Operation`
      - :class:`!quantify.Operation`
    * - :obj:`.structure`
      - :obj:`!quantify.structure`
    * - :class:`.ScheduleGettable`
      - :class:`!quantify.ScheduleGettable`
    * - :class:`.BasicElectronicNVElement`
      - :class:`!quantify.BasicElectronicNVElement`
    * - :class:`.BasicSpinElement`
      - :class:`!quantify.BasicSpinElement`
    * - :class:`.BasicTransmonElement`
      - :class:`!quantify.BasicTransmonElement`
    * - :class:`.CompositeSquareEdge`
      - :class:`!quantify.CompositeSquareEdge`
    * - :class:`.InstrumentCoordinator`
      - :class:`!quantify.InstrumentCoordinator`
    * - :class:`.GenericInstrumentCoordinatorComponent`
      - :class:`!quantify.GenericInstrumentCoordinatorComponent`
    * - :class:`.SerialCompiler`
      - :class:`!quantify.SerialCompiler`
    * - :class:`.MockLocalOscillator`
      - :class:`!quantify.MockLocalOscillator`
"""

from . import structure
from ._version import __version__
from .backends import SerialCompiler
from .device_under_test import (
    BasicElectronicNVElement,
    BasicSpinElement,
    BasicTransmonElement,
    CompositeSquareEdge,
    QuantumDevice,
)
from .gettables import ScheduleGettable
from .helpers.mock_instruments import MockLocalOscillator
from .instrument_coordinator import InstrumentCoordinator
from .instrument_coordinator.components.generic import (
    GenericInstrumentCoordinatorComponent,
)
from .operations import Operation
from .resources import (
    BasebandClockResource,
    ClockResource,
    DigitalClockResource,
    Resource,
)
from .schedules import Schedule

__all__ = [
    "QuantumDevice",
    "Schedule",
    "Resource",
    "Operation",
    "ClockResource",
    "BasebandClockResource",
    "DigitalClockResource",
    "structure",
    "ScheduleGettable",
    "BasicElectronicNVElement",
    "BasicSpinElement",
    "BasicTransmonElement",
    "CompositeSquareEdge",
    "InstrumentCoordinator",
    "GenericInstrumentCoordinatorComponent",
    "SerialCompiler",
    "MockLocalOscillator",
]
