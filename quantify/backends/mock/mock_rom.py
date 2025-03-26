# Repository: https://gitlab.com/quantify-os/quantify-scheduler
# Licensed according to the LICENCE file on the main branch

# pyright: reportIncompatibleVariableOverride=false

"""Compiler backend for a mock readout module."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import xarray as xr
from qcodes.instrument.base import InstrumentBase

from quantify.instrument_coordinator.components.base import (
    InstrumentCoordinatorComponentBase,
)
from quantify.structure.model import DataStructure
from quantify.structure.types import NDArray  # noqa: TCH001, pydantic

if TYPE_CHECKING:
    from collections.abc import Hashable

    from quantify.enums import BinMode


class MockReadoutModule:
    """Mock readout module that just supports "TRACE" instruction."""

    def __init__(  # noqa: D107
        self,
        name: str,
        sampling_rate: float = 1e9,
        gain: float = 1.0,
    ) -> None:
        self.name = name
        self.data = []
        self.waveforms = {}
        self.instructions = []
        self.gain = gain
        self.sampling_rate = sampling_rate

    def upload_waveforms(self, waveforms: dict[str, NDArray]) -> None:
        """Upload a dictionary of waveforms defined on a 1 ns grid."""
        self.waveforms = waveforms

    def upload_instructions(self, instructions: list[str]) -> None:
        """Upload a sequence of instructions."""
        self.instructions = instructions

    def execute(self) -> None:
        """Execute the instruction sequence (only "TRACE" is supported)."""
        if self.instructions == []:
            raise RuntimeError(
                "No instructions available. Did you upload instructions?"
            )
        for instruction in self.instructions:
            if "TRACE" in instruction:
                self.data = []  # Clear data
                for wf in self.waveforms.values():
                    sampling_idx = np.arange(0, len(wf), int(self.sampling_rate / 1e9))
                    self.data.append(wf[sampling_idx] * self.gain)
            else:
                raise NotImplementedError(f"Instruction {instruction} not supported")

    def get_results(self) -> list[np.ndarray]:
        """Return the results of the execution."""
        if self.data == []:
            raise RuntimeError("No data available. Did you execute the sequence?")
        return self.data


class MockROMGettable:
    """Mock readout module gettable."""

    def __init__(
        self,
        mock_rom: MockReadoutModule,
        waveforms: dict[str, NDArray],
        instructions: list[str],
        sampling_rate: float = 1e9,
        gain: float = 1.0,
    ) -> None:
        """Initialize a mock rom gettable from a set of (compiled) settings."""
        self.mock_rom = mock_rom
        self.waveforms = waveforms
        self.instructions = instructions
        self.sampling_rate = sampling_rate
        self.gain = gain

    def get(self) -> list[np.ndarray]:
        """Execute the sequence and return the results."""
        # Set the sampling rate and gain
        self.mock_rom.sampling_rate = self.sampling_rate
        self.mock_rom.gain = self.gain
        # Upload waveforms and instructions
        self.mock_rom.upload_waveforms(self.waveforms)
        self.mock_rom.upload_instructions(self.instructions)
        # Execute and return results
        self.mock_rom.execute()
        return self.mock_rom.get_results()


class MockROMAcquisitionConfig(DataStructure):
    """
    Acquisition configuration for the mock readout module.

    This information is used in the instrument coordinator component to convert the
    acquired data to an xarray dataset.
    """

    n_acquisitions: int
    acq_protocols: dict[int, str]
    bin_mode: BinMode


class MockROMSettings(DataStructure):
    """Settings that can be uploaded to the mock readout module."""

    waveforms: dict[str, NDArray]
    instructions: list[str]
    sampling_rate: float = 1e9
    gain: float = 1.0
    acq_config: MockROMAcquisitionConfig


class MockROMInstrumentCoordinatorComponent(InstrumentCoordinatorComponentBase):
    """Mock readout module instrument coordinator component."""

    def __new__(  # noqa: D102
        cls, mock_rom: MockReadoutModule
    ) -> InstrumentCoordinatorComponentBase:  # noqa: D102
        # The InstrumentCoordinatorComponentBase.__new__ currently requires a QCoDeS
        # instrument Create a dummy instrument to be compatible with
        # InstrumentCoordinatorComponentBase.__new__
        instrument = InstrumentBase(name=mock_rom.name)
        instance = super().__new__(cls, instrument)
        return instance

    def __init__(self, mock_rom: MockReadoutModule) -> None:  # noqa: D107
        # The InstrumentCoordinatorComponentBase.__new__ currently requires a QCoDeS
        # instrument Create a dummy instrument to be compatible with
        # InstrumentCoordinatorComponentBase.__init__
        instrument = InstrumentBase(name=mock_rom.name)
        super().__init__(instrument)
        self.rom = mock_rom
        self.acq_config = None

    @property
    def is_running(self) -> bool:  # noqa: D102
        return True

    def prepare(self, options: MockROMSettings) -> None:
        """Upload the settings to the ROM."""
        self.rom.upload_waveforms(options.waveforms)
        self.rom.upload_instructions(options.instructions)
        self.rom.sampling_rate = options.sampling_rate
        self.rom.gain = options.gain

        self.acq_config = options.acq_config

    def start(self) -> None:
        """Execute the sequence."""
        self.rom.execute()

    def stop(self) -> None:
        """Stop the execution."""

    def retrieve_acquisition(self) -> xr.Dataset:
        """Get the acquired data and return it as an xarray dataset."""
        data = self.rom.get_results()

        # TODO: convert to xarray dataset
        acq_config = self.acq_config
        if acq_config is None:
            raise RuntimeError(
                "Attempting to retrieve acquisition from an instrument coordinator"
                " component that was not prepared. Execute"
                " MockROMInstrumentCoordinatorComponent.prepare(mock_rom_settings)"
                "first."
            )
        acq_channel_results: list[dict[Hashable, xr.DataArray]] = []
        for acq_channel, acq_protocol in acq_config.acq_protocols.items():
            if acq_protocol == "Trace":
                complex_data = data[2 * acq_channel] + 1j * data[2 * acq_channel + 1]
                acq_channel_results.append(
                    {
                        acq_channel: xr.DataArray(
                            # Should be one averaged array
                            complex_data.reshape((1, -1)),
                            dims=(
                                f"acq_index_{acq_channel}",
                                f"trace_index_{acq_channel}",
                            ),
                            attrs={"acq_protocol": acq_protocol},
                        )
                    }
                )
            else:
                raise NotImplementedError(
                    f"Acquisition protocol {acq_protocol} not supported."
                )

        return xr.merge(acq_channel_results, compat="no_conflicts")
