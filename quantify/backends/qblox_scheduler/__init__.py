# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Qblox-scheduler backend: direct construction of ``TimeableSchedule`` objects."""

COMPONENT_NAME = "qblox_scheduler"
"""Instrument name used by
``QbloxSchedulerInstrumentCoordinatorComponent``.

This constant is also the key under which the compilation pass stores the execution
payload in ``compiled_instructions``. Both values must match for the
:class:`~quantify.instrument_coordinator.InstrumentCoordinator` to route the program
correctly.
"""

from .backend import (
    QbloxSchedulerHardwareCompilationConfig,
    build_timeable_schedule,
    prepare_qblox_scheduler_execution_program,
)
from .types import (
    QbloxHardwareCompilationConfig,
    QbloxHardwareDescription,
    QbloxHardwareOptions,
)

__all__ = [
    "COMPONENT_NAME",
    "QbloxHardwareCompilationConfig",
    "QbloxHardwareDescription",
    "QbloxHardwareOptions",
    "QbloxSchedulerHardwareCompilationConfig",
    "build_timeable_schedule",
    "prepare_qblox_scheduler_execution_program",
]
