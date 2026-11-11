# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Instrument coordinator component for the Rohde & Schwarz ZNL VNA."""

from typing import Any

import xarray as xr

from quantify.instrument_coordinator.components.base import (
    InstrumentCoordinatorComponentBase,
)
from quantify.schedules.schedule import CompiledSchedule


class VNAInstrumentCoordinatorComponent(InstrumentCoordinatorComponentBase):
    """IC component for a VNA instrument."""

    @property
    def is_running(self) -> bool:
        return False

    def prepare(self, params_config: dict[str, Any]) -> None:  # type: ignore[override]
        vna = self.instrument

        vna.clear_channels()

        for s_param in params_config["s_params"]:
            if s_param in ["S11", "S12", "S21", "S22"]:
                vna.add_channel(s_param)
            else:
                raise KeyError(f"{s_param} is not a supported VNA S-parameter")

        vna.channels.autoscale()

        if params_config["sweep_type"] in ["Linear", "CW_Point"]:
            vna.channels.sweep_type(params_config["sweep_type"])
        else:
            raise KeyError(
                f"{params_config['sweep_type']} is not a supported VNA sweep type"
            )

        vna.channels.start(params_config["start_frequency"])
        vna.channels.stop(params_config["stop_frequency"])
        vna.channels.npts(params_config["npts"])
        vna.channels.electrical_delay(params_config["electrical_delay"])
        vna.channels.power(params_config["power"])
        vna.channels.bandwidth(params_config["bandwidth"])

        self._params_config = params_config

    def start(self) -> None:
        self.instrument.rf_on()

    def stop(self) -> None:
        self.instrument.rf_off()

    def retrieve_acquisition(self) -> xr.Dataset | None:
        vna = self.instrument
        s_params = self._params_config["s_params"]
        acquisition_type = self._params_config["acquisition_type"]

        if len(vna.channels) == 0:
            raise KeyError("No acquisition channel specified")

        dataset = xr.Dataset()

        if len(s_params) == 1:
            if acquisition_type == "DBPhase":
                mag, phase = vna.channels[0].trace_db_phase.get_raw()
            elif acquisition_type == "MagPhase":
                mag, phase = vna.channels[0].trace_mag_phase.get_raw()
            else:
                raise KeyError(f"{acquisition_type} is not supported")

            # encode as complex so _process_acquired_data with real_imag=True
            # returns (magnitude, phase) correctly via vals.real / vals.imag
            data = (mag + 1j * phase).reshape(1, -1)
            dataset[0] = xr.DataArray(
                data,
                dims=["acq_index_0", "trace_index_0"],
                attrs={"acq_protocol": "SSBIntegrationComplex"},
            )
        else:
            raw = vna.channels.trace()
            for i, trace in enumerate(raw):
                mag, phase = trace
                data = (mag + 1j * phase).reshape(1, -1)
                dataset[i] = xr.DataArray(
                    data,
                    dims=[f"acq_index_{i}", f"trace_index_{i}"],
                    attrs={"acq_protocol": "SSBIntegrationComplex"},
                )

        return dataset

    def wait_done(self, timeout_sec: int = 10) -> None:
        pass

    def get_hardware_log(self, compiled_schedule: CompiledSchedule) -> dict | None:  # noqa: ARG002
        return None
