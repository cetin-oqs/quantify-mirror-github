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
    build_timeable_schedule,
    prepare_qblox_scheduler_execution_program,
)
from .qrc_compat import apply_qrc_workarounds, pop_swept_signal_type
from .types import (
    QbloxHardwareDescription,
    QbloxHardwareOptions,
    QbloxSchedulerHardwareCompilationConfig,
)

__all__ = [
    "COMPONENT_NAME",
    "QbloxHardwareDescription",
    "QbloxHardwareOptions",
    "QbloxSchedulerHardwareCompilationConfig",
    "apply_qrc_workarounds",
    "build_timeable_schedule",
    "pop_swept_signal_type",
    "prepare_qblox_scheduler_execution_program",
]
