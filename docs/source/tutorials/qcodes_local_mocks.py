from __future__ import annotations

import logging
import time
from typing import Any

import numpy as np
from qcodes.instrument import Instrument
from qcodes.parameters import ArrayParameter, Parameter

log = logging.getLogger(__name__)


class _TimeMixin:
    def __init__(self) -> None:
        self._t0 = 0.0

    def _elapsed(self) -> float:
        t = time.time()
        if self._t0 == 0.0:
            self._t0 = t
        return t - self._t0


class MockInstrument(Instrument):
    """Lightweight base for local mocks."""

    def get_idn(self) -> dict[str, str | None]:
        return {
            "vendor": "LocalMock",
            "model": self.__class__.__name__,
            "serial": "NA",
            "firmware": None,
        }


class MockTransmon(MockInstrument, _TimeMixin):
    """Simple transmon-like mock with time-varying read-only params and settable knobs."""

    def __init__(self, name: str, **kwargs: Any):
        MockInstrument.__init__(self, name, **kwargs)
        _TimeMixin.__init__(self)

        # Settable knobs
        self.add_parameter(
            "drive_amp",
            unit="a.u.",
            parameter_class=Parameter,
            initial_value=0.0,
            set_cmd=None,
            get_cmd=None,
        )
        self.add_parameter(
            "flux_bias",
            unit="a.u.",
            parameter_class=Parameter,
            initial_value=0.0,
            set_cmd=None,
            get_cmd=None,
        )

        # Read-only, time varying
        self.add_parameter("frequency", unit="GHz", get_cmd=self._get_frequency)
        self.add_parameter("T1", unit="us", get_cmd=self._get_T1)
        self.add_parameter("T2", unit="us", get_cmd=self._get_T2)
        self.add_parameter("state", get_cmd=self._get_state)

    # getters simulate changes
    def _get_frequency(self) -> float:
        el = self._elapsed()
        bias = float(self.flux_bias.cache.get())
        return 5.0 + 0.3 * np.sin(el * 1.7) + 0.1 * bias

    def _get_T1(self) -> float:
        el = self._elapsed()
        return 80.0 + 40.0 * (1 - np.exp(-0.3 * el))

    def _get_T2(self) -> float:
        el = self._elapsed()
        return 60.0 + 25.0 * (1 - np.exp(-0.2 * el)) + 5.0 * np.sin(0.6 * el)

    def _get_state(self) -> int:
        el = self._elapsed()
        return int((np.sin(3.0 * el) + 1.0) // 1)


class MockDCSource(MockInstrument, _TimeMixin):
    """DC source with voltage/current, temperature and output state."""

    def __init__(self, name: str, **kwargs: Any):
        MockInstrument.__init__(self, name, **kwargs)
        _TimeMixin.__init__(self)

        self.add_parameter(
            "voltage",
            unit="V",
            parameter_class=Parameter,
            initial_value=0.0,
            set_cmd=None,
            get_cmd=None,
        )
        self.add_parameter(
            "current_limit",
            unit="A",
            parameter_class=Parameter,
            initial_value=0.5,
            set_cmd=None,
            get_cmd=None,
        )

        self.add_parameter("current", unit="A", get_cmd=self._get_current)
        self.add_parameter("power", unit="W", get_cmd=self._get_power)
        self.add_parameter("temperature", unit="C", get_cmd=self._get_temperature)
        self.add_parameter("output", get_cmd=self._get_output)

    def _get_current(self) -> float:
        el = self._elapsed()
        v = float(self.voltage.cache.get())
        i = 0.2 + 0.05 * np.sin(1.2 * el) + 0.01 * v
        return float(
            np.clip(
                i,
                -abs(self.current_limit.cache.get()),
                abs(self.current_limit.cache.get()),
            )
        )

    def _get_power(self) -> float:
        v = float(self.voltage.cache.get())
        return abs(v * self._get_current())

    def _get_temperature(self) -> float:
        el = self._elapsed()
        return 25.0 + 10.0 * (1 - np.exp(-0.1 * el)) + 3.0 * np.sin(0.25 * el)

    def _get_output(self) -> str:
        el = self._elapsed()
        return "ON" if int(el // 3) % 2 == 0 else "OFF"


class MockRFSource(MockInstrument, _TimeMixin):
    """RF source with freq/power/phase and output."""

    def __init__(self, name: str, **kwargs: Any):
        MockInstrument.__init__(self, name, **kwargs)
        _TimeMixin.__init__(self)

        self.add_parameter(
            "frequency_set",
            unit="Hz",
            parameter_class=Parameter,
            initial_value=1e6,
            set_cmd=None,
            get_cmd=None,
        )
        self.add_parameter("frequency", unit="Hz", get_cmd=self._get_frequency)
        self.add_parameter("power", unit="dBm", get_cmd=self._get_power)
        self.add_parameter("phase", unit="deg", get_cmd=self._get_phase)
        self.add_parameter("output", get_cmd=self._get_output)

    def _get_frequency(self) -> float:
        el = self._elapsed()
        target = float(self.frequency_set.cache.get())
        return target + 1e6 * np.sin(0.3 * el)

    def _get_power(self) -> float:
        el = self._elapsed()
        return -5.0 + 8.0 * np.sin(0.8 * el)

    def _get_phase(self) -> float:
        el = self._elapsed()
        return float((el * 45) % 360)

    def _get_output(self) -> str:
        el = self._elapsed()
        return "ON" if (el % 4) < 1.5 else "OFF"


class _Trace(ArrayParameter):
    """Array trace parameter with a fixed shape and setpoints for simplicity."""

    def __init__(self, instrument: Instrument, name: str = "trace"):
        self._n = 200
        self._x = np.linspace(0.0, 1.0, self._n)
        super().__init__(
            name=name,
            shape=(self._n,),
            instrument=instrument,
            unit="V",
            setpoints=(self._x,),
            setpoint_names=("t",),
            setpoint_labels=("time",),
            setpoint_units=("s",),
        )

    def get_raw(self) -> np.ndarray:
        inst: MockAWG = self.instrument  # type: ignore[assignment]
        el = inst._elapsed()
        amp = float(inst.amplitude.cache.get())
        freq = float(inst.frequency.cache.get())
        off = float(inst.offset.cache.get())
        y = amp * np.sin(2 * np.pi * freq * self._x + 0.5 * el) + off
        return y.astype(float)


class MockAWG(MockInstrument, _TimeMixin):
    """AWG-like mock with amplitude/frequency/offset and a generated trace."""

    def __init__(self, name: str, **kwargs: Any):
        MockInstrument.__init__(self, name, **kwargs)
        _TimeMixin.__init__(self)

        self.add_parameter(
            "amplitude",
            unit="V",
            parameter_class=Parameter,
            initial_value=1.0,
            set_cmd=None,
            get_cmd=None,
        )
        self.add_parameter(
            "frequency",
            unit="Hz",
            parameter_class=Parameter,
            initial_value=1.0,
            set_cmd=None,
            get_cmd=None,
        )
        self.add_parameter(
            "offset",
            unit="V",
            parameter_class=Parameter,
            initial_value=0.0,
            set_cmd=None,
            get_cmd=None,
        )
        self.add_parameter(
            "trace",
            parameter_class=_Trace,
        )


class _ExpDecayParam(Parameter):
    def __init__(self, name: str, **kwargs: Any):
        super().__init__(name, **kwargs)
        self._state = 0.0

    def get_raw(self) -> float:
        inst: MockDMM = self.root_instrument  # type: ignore[assignment]
        x = float(inst._setter.voltage.cache.get())
        # a * exp(-b * x) + noise
        a = 5.0
        b = 0.8
        val = a * np.exp(-b * abs(x)) + 0.02 * a * np.random.randn()
        return float(val)


class _Gauss2DParam(Parameter):
    def __init__(self, name: str, **kwargs: Any):
        super().__init__(name, **kwargs)
        self.x0 = 0.1
        self.y0 = -0.2
        self.sigma = 0.25
        self.noise = 5e-4

    def get_raw(self) -> float:
        inst: MockDMM = self.root_instrument  # type: ignore[assignment]
        x = float(inst._setter.voltage.cache.get())
        y = float(inst._setter.current_limit.cache.get())
        val = np.exp(-((self.x0 - x) ** 2 + (self.y0 - y) ** 2) / (2 * self.sigma**2))
        val *= np.exp(2 * self.sigma**2)
        val += np.random.randn() * self.noise
        return float(val)


class MockDMM(MockInstrument):
    """Measurement instrument reading values based on a setter instrument (e.g. DC source)."""

    def __init__(self, name: str, *, setter: MockDCSource, **kwargs: Any):
        super().__init__(name, **kwargs)
        self._setter = setter
        self.add_parameter("v1", parameter_class=_ExpDecayParam)
        self.add_parameter("v2", parameter_class=_Gauss2DParam)
