# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Instrument coordinator component for the qblox-scheduler backend."""

from __future__ import annotations

import importlib
import json
import logging
from typing import TYPE_CHECKING, Any

from qcodes.instrument import InstrumentBase
from xarray import Dataset

from quantify.backends.qblox_scheduler import COMPONENT_NAME
from quantify.instrument_coordinator.components.base import (
    InstrumentCoordinatorComponentBase,
)

if TYPE_CHECKING:
    from quantify.schedules.schedule import CompiledSchedule

logger = logging.getLogger(__name__)

_MISSING_QBLOX_SCHEDULER_MSG = (
    "The qblox-scheduler backend requires optional dependencies. Install with uv"
    " if you have uv in your environment, otherwise use without uv the following"
    " command:\n"
    '  uv pip install --pre "qblox-scheduler>=1.0.0b5"'
)


def _stable_key_fragment(value: Any) -> str:
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True, default=str)
    return str(value)


class QbloxSchedulerInstrumentCoordinatorComponent(InstrumentCoordinatorComponentBase):
    """Executes schedules through ``qblox-scheduler``'s ``HardwareAgent``.

    Creates an ``InstrumentBase`` named ``'qblox_scheduler'`` automatically if no
    instrument is provided. If an instrument is passed explicitly, its name must be
    ``'qblox_scheduler'`` - the
    :class:`~quantify.instrument_coordinator.InstrumentCoordinator` routes
    compiled instructions by matching the instrument name to the key in
    ``compiled_instructions``, and that key is fixed to
    :data:`~quantify.backends.qblox_scheduler.COMPONENT_NAME`.
    """

    _DEFAULT_INSTRUMENT_NAME = COMPONENT_NAME

    def __new__(
        cls, instrument: InstrumentBase | None = None
    ) -> InstrumentCoordinatorComponentBase:
        if instrument is None:
            instrument = InstrumentBase(name=cls._DEFAULT_INSTRUMENT_NAME)
        return super().__new__(cls, instrument)

    def __init__(self, instrument: InstrumentBase | None = None) -> None:
        if instrument is None:
            stored = self._no_gc_instances.get(self._DEFAULT_INSTRUMENT_NAME)
            if not isinstance(stored, InstrumentBase):
                raise RuntimeError(
                    "No instrument provided and auto-created instrument not found."
                )
            instrument = stored
        elif instrument.name != COMPONENT_NAME:
            raise ValueError(
                f"Instrument name must be '{COMPONENT_NAME}', got '{instrument.name}'."
            )
        super().__init__(instrument)
        self._program: dict[str, Any] | None = None
        self._dataset: Dataset | None = None
        self._is_running: bool = False
        self._pending: bool = False
        self._hardware_agent: Any = None
        self._hardware_agent_key: str | None = None

    @property
    def is_running(self) -> bool:
        """Return whether the component is currently executing."""
        return self._is_running

    def prepare(self, program: Any) -> None:
        """Store the program to be executed."""
        if not isinstance(program, dict):
            raise TypeError("Program must be a dict.")
        self._program = program
        self._dataset = None
        self._pending = False

    def start(self) -> None:
        """Mark the prepared program as pending execution.

        The program is executed in :meth:`wait_done`, which receives the
        instrument coordinator's ``timeout`` parameter.
        """
        if self._program is None:
            raise RuntimeError(
                "Attempting to start a qblox-scheduler component that was not "
                "prepared. Call `.prepare(...)` first."
            )
        self._pending = True

    def stop(self) -> None:
        """Stop execution by discarding any pending program."""
        self._pending = False

    def retrieve_acquisition(self) -> Dataset:
        """Return the dataset produced by the most recent execution."""
        if self._dataset is None:
            raise RuntimeError(
                "No acquisition data found. Call `.start()` and `.wait_done(...)` "
                "before retrieval."
            )
        return self._dataset

    def wait_done(self, timeout_sec: int = 10) -> None:
        """Execute the pending program via HardwareAgent.

        ``timeout_sec`` is forwarded to ``HardwareAgent.run()``. When called
        through :meth:`InstrumentCoordinator.retrieve_acquisition`, it carries
        the coordinator's ``timeout`` parameter. A no-op when no program is
        pending, so repeated calls do not re-execute.

        Parameters
        ----------
        timeout_sec
            The maximum amount of time in seconds before a timeout.

        """
        if not self._pending or self._program is None:
            return

        hardware_agent = self._get_or_create_hardware_agent(self._program)

        self._is_running = True
        try:
            result = hardware_agent.run(
                schedule=self._program["timeable_schedule"],
                timeout=int(timeout_sec),
            )
            if not isinstance(result, Dataset):
                raise TypeError(f"Expected xarray.Dataset, got {type(result)}")
            self._dataset = result
        finally:
            self._is_running = False
            self._pending = False

    def get_hardware_log(self, compiled_schedule: CompiledSchedule) -> dict | None:
        """Return hardware logs if available."""
        _ = compiled_schedule
        return None

    def close(self) -> None:
        """Close the component and the instruments owned by its hardware agent."""
        self._close_hardware_agent_instruments()
        super().close()

    def _get_or_create_hardware_agent(self, program: dict[str, Any]) -> Any:
        cache_key = _stable_key_fragment(program["hardware_configuration"])
        if self._hardware_agent is not None and self._hardware_agent_key == cache_key:
            return self._hardware_agent
        if self._hardware_agent is not None:
            logger.info(
                "Hardware configuration changed; recreating the qblox-scheduler "
                "hardware agent. The cluster connection will be re-established."
            )
        self._close_hardware_agent_instruments()
        self._hardware_agent = self._create_hardware_agent(program)
        self._hardware_agent_key = cache_key
        return self._hardware_agent

    def _close_hardware_agent_instruments(self) -> None:
        """Close the qcodes instruments created by the current hardware agent.

        ``HardwareAgent`` instantiates its own ``InstrumentCoordinator``,
        ``MeasurementControl`` and ``QuantumDevice`` and never closes them, so
        replacing an agent without closing these leaks qcodes instruments.
        """
        agent = self._hardware_agent
        self._hardware_agent = None
        self._hardware_agent_key = None
        if agent is None:
            return
        for attribute in (
            "measurement_control",
            "instrument_coordinator",
            "quantum_device",
        ):
            instrument = getattr(agent, attribute, None)
            if instrument is None:
                continue
            try:
                instrument.close()
            except Exception:
                logger.warning(
                    "Failed to close %s of the replaced hardware agent.",
                    attribute,
                    exc_info=True,
                )

    def _create_hardware_agent(self, program: dict[str, Any]) -> Any:
        try:
            hardware_agent_module = importlib.import_module(
                "qblox_scheduler.qblox.hardware_agent"
            )
        except ModuleNotFoundError as exc:
            raise ModuleNotFoundError(_MISSING_QBLOX_SCHEDULER_MSG) from exc

        return hardware_agent_module.HardwareAgent(
            hardware_configuration=program["hardware_configuration"],
        )


__all__ = [
    "QbloxSchedulerInstrumentCoordinatorComponent",
]
