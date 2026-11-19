# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Instrument coordinator component for the qblox-scheduler backend."""

from __future__ import annotations

import importlib
import json
import logging
from typing import TYPE_CHECKING, Any

from qcodes.instrument import Instrument, InstrumentBase
from xarray import Dataset

from quantify.backends.qblox_scheduler import COMPONENT_NAME
from quantify.backends.qblox_scheduler.backend import ACQ_INDEX_COORD_PREFIX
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


def _config_key(value: Any) -> str:
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True, default=str)
    return str(value)


class QbloxSchedulerInstrumentCoordinatorComponent(InstrumentCoordinatorComponentBase):
    """Executes schedules through ``qblox-scheduler``'s ``HardwareAgent``.

    Creates an ``Instrument`` named ``'qblox_scheduler'`` automatically.
    This instrument is named ``'qblox_scheduler'`` as the
    :class:`~quantify.instrument_coordinator.InstrumentCoordinator` routes
    compiled instructions by matching the instrument name to the key in
    ``compiled_instructions``, and that key is fixed to
    :data:`~quantify.backends.qblox_scheduler.COMPONENT_NAME`.

    Parameters
    ----------
    recreate_instruments
        If True (default), ``HardwareAgent`` closes any existing instrument with the
        same name as one in the hardware description and creates a new one. If False,
        it reuses an already-connected instrument, so a ``Cluster`` created beforehand
        stays valid after a schedule has run.

    """

    _DEFAULT_INSTRUMENT_NAME = COMPONENT_NAME

    def __new__(
        cls,
        recreate_instruments: bool = True,  # noqa: ARG004
    ) -> InstrumentCoordinatorComponentBase:
        instrument = Instrument(name=cls._DEFAULT_INSTRUMENT_NAME)
        return super().__new__(cls, instrument)

    def __init__(self, recreate_instruments: bool = True) -> None:
        instrument = self._no_gc_instances.get(self._DEFAULT_INSTRUMENT_NAME)
        if instrument is None:
            raise RuntimeError(
                f"Missing instrument instance for '{self._DEFAULT_INSTRUMENT_NAME}'."
            )
        super().__init__(instrument)
        self._program: dict[str, Any] | None = None
        self._dataset: Dataset | None = None
        self._is_running: bool = False
        self._pending: bool = False
        self._hardware_agent: Any = None
        self._hardware_description_key: str | None = None
        self._other_config_key: str | None = None
        self._recreate_instruments = recreate_instruments

    @property
    def is_running(self) -> bool:
        """Return whether the component is currently executing."""
        return self._is_running

    @property
    def hardware_agent(self) -> Any:
        """Return the ``HardwareAgent``, or ``None`` if no schedule has run yet.

        The agent is built from the compiled hardware configuration, which the
        component only receives in :meth:`prepare`, so it does not exist until
        :meth:`wait_done` runs a program. That happens inside
        :meth:`InstrumentCoordinator.retrieve_acquisition`, which
        ``gettable.get()`` calls internally; compiling a schedule without
        running it does not create the agent.
        """
        return self._hardware_agent

    @property
    def clusters(self) -> dict[str, Any]:
        """Return the clusters owned by the hardware agent, keyed by name.

        The names are the keys of the ``hardware_description`` entry of the
        hardware configuration.
        """
        if self._hardware_agent is None:
            raise RuntimeError(
                "The hardware agent is created when "
                "`instrument_coordinator.retrieve_acquisition()` runs (called by "
                "`gettable.get()`). Run a schedule before accessing the clusters."
            )
        return self._hardware_agent.get_clusters()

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
            # qblox-scheduler reports some protocols under its own names, e.g.
            # SSBIntegrationComplex as IQIntegration, which quantify does not know.
            protocols = self._program.get("acquisition_protocols", {})
            for acq_channel, data_array in result.data_vars.items():
                if acq_channel in protocols:
                    data_array.attrs["acq_protocol"] = protocols[acq_channel]
            # The backend only adds these to keep acquisitions apart.
            self._dataset = result.drop_vars(
                [
                    name
                    for name in result.coords
                    if str(name).startswith(ACQ_INDEX_COORD_PREFIX)
                ]
            )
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
        hardware_configuration = program["hardware_configuration"]
        hardware_description_key = _config_key(
            hardware_configuration.get("hardware_description")
        )
        other_config_key = _config_key(
            {
                name: value
                for name, value in hardware_configuration.items()
                if name != "hardware_description"
            }
        )

        if (
            self._hardware_agent is None
            or self._hardware_description_key != hardware_description_key
        ):
            if self._hardware_agent is not None:
                logger.info(
                    "Hardware description changed; replacing the qblox-scheduler "
                    "hardware agent. The cluster connection will be %s.",
                    "re-established" if self._recreate_instruments else "kept",
                )
            return self._replace_hardware_agent(
                program, hardware_description_key, other_config_key
            )

        if self._other_config_key == other_config_key:
            return self._hardware_agent

        config_updated = self._update_hardware_agent_config(
            self._hardware_agent, hardware_configuration
        )
        if config_updated:
            self._other_config_key = other_config_key
            logger.debug(
                "Updated the hardware configuration of the running "
                "qblox-scheduler hardware agent."
            )
            return self._hardware_agent

        return self._replace_hardware_agent(
            program, hardware_description_key, other_config_key
        )

    def _replace_hardware_agent(
        self,
        program: dict[str, Any],
        hardware_description_key: str,
        other_config_key: str,
    ) -> Any:
        """Close the current hardware agent, if any, and build a new one."""
        self._close_hardware_agent_instruments()
        self._hardware_agent = self._create_hardware_agent(program)
        self._hardware_description_key = hardware_description_key
        self._other_config_key = other_config_key
        return self._hardware_agent

    def _update_hardware_agent_config(
        self, agent: Any, hardware_configuration: dict[str, Any]
    ) -> bool:
        """Write the new configuration onto a running hardware agent.

        Everything except ``hardware_description`` is used at compile time
        only, so it can be written onto the agent that is already connected.
        Returns ``False`` when the caller has to replace the agent instead.
        """
        try:
            live_configuration = agent.hardware_configuration
        except (TypeError, AttributeError):
            logger.debug(
                "The qblox-scheduler hardware agent has no validated hardware "
                "configuration yet; replacing it.",
                exc_info=True,
            )
            return False

        try:
            for name, value in hardware_configuration.items():
                if name == "hardware_description":
                    continue
                setattr(live_configuration, name, value)
        except Exception:
            logger.warning(
                "Could not apply the new hardware configuration to the running "
                "qblox-scheduler hardware agent; replacing it.",
                exc_info=True,
            )
            return False
        return True

    def _close_hardware_agent_instruments(self) -> None:
        """Close the qcodes instruments created by the current hardware agent.

        ``HardwareAgent`` instantiates its own ``InstrumentCoordinator`` and
        ``MeasurementControl`` and never closes them, so replacing an agent
        without closing these leaks qcodes instruments. ``QuantumDevice`` is
        not a qcodes instrument in qblox-scheduler and does not need closing.
        """
        agent = self._hardware_agent
        self._hardware_agent = None
        self._hardware_description_key = None
        self._other_config_key = None
        if agent is None:
            return
        for attribute in (
            "measurement_control",
            "instrument_coordinator",
            "quantum_device",
        ):
            instrument = getattr(agent, attribute, None)
            if not isinstance(instrument, InstrumentBase):
                logger.debug(
                    "Skipping close of %s: not a qcodes instrument (got %s).",
                    attribute,
                    type(instrument).__name__,
                )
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
            recreate_instruments=self._recreate_instruments,
        )


__all__ = [
    "QbloxSchedulerInstrumentCoordinatorComponent",
]
