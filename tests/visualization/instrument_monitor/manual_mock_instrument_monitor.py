# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Manual stress script for Instrument Monitor with many mock instruments.

Usage examples
--------------
python tests/visualization/instrument_monitor/manual_mock_instrument_monitor.py
python tests/visualization/instrument_monitor/manual_mock_instrument_monitor.py \
    --num-instruments 24 --update-period 0.2 --port 5011
python tests/visualization/instrument_monitor/manual_mock_instrument_monitor.py \
    --no-browser --seed 123
"""

from __future__ import annotations

import argparse
import contextlib
import random
import threading
import time

from qcodes.instrument import Instrument, InstrumentChannel
from qcodes.parameters import ManualParameter
from qcodes.station import Station
from qcodes.validators import Bool, Enum, Ints, Numbers

from quantify.visualization.instrument_monitor import launch_instrument_monitor


class MockFineChannel(InstrumentChannel):
    """Nested fine-control channel."""

    def __init__(self, parent: InstrumentChannel, name: str) -> None:
        super().__init__(parent, name)
        self.add_parameter(
            "trim_voltage",
            unit="V",
            vals=Numbers(-2.0, 2.0),
            parameter_class=ManualParameter,
            initial_value=0.0,
        )
        self.add_parameter(
            "trim_current",
            unit="mA",
            vals=Numbers(-20.0, 20.0),
            parameter_class=ManualParameter,
            initial_value=0.0,
        )

    def randomize(self, rng: random.Random) -> None:
        self.trim_voltage.set(rng.uniform(-1.5, 1.5))
        self.trim_current.set(rng.uniform(-10.0, 10.0))


class MockControlChannel(InstrumentChannel):
    """Channel with mixed parameter types and nested submodule."""

    MODES = ("idle", "armed", "sweep", "hold")

    def __init__(self, parent: Instrument, name: str) -> None:
        super().__init__(parent, name)
        self.add_parameter(
            "enabled",
            vals=Bool(),
            parameter_class=ManualParameter,
            initial_value=True,
        )
        self.add_parameter(
            "gain_db",
            unit="dB",
            vals=Numbers(-60.0, 30.0),
            parameter_class=ManualParameter,
            initial_value=0.0,
        )
        self.add_parameter(
            "phase_deg",
            unit="deg",
            vals=Numbers(-180.0, 180.0),
            parameter_class=ManualParameter,
            initial_value=0.0,
        )
        self.add_parameter(
            "attenuation_steps",
            vals=Ints(0, 31),
            parameter_class=ManualParameter,
            initial_value=0,
        )
        self.add_parameter(
            "mode",
            vals=Enum(*self.MODES),
            parameter_class=ManualParameter,
            initial_value="idle",
        )
        self.add_parameter(
            "setpoint_vector",
            parameter_class=ManualParameter,
            initial_value=[0.0, 0.0, 0.0, 0.0],
        )

        self.add_submodule("fine", MockFineChannel(self, "fine"))

        # Read-only parameter (settable=False) for error-path testing in the UI.
        self.add_parameter(
            "readback_gain",
            unit="dB",
            get_cmd=lambda: float(self.gain_db.get()),
            set_cmd=False,
        )

    def randomize(self, rng: random.Random) -> None:
        self.enabled.set(rng.random() > 0.1)
        self.gain_db.set(rng.uniform(-30.0, 12.0))
        self.phase_deg.set(rng.uniform(-180.0, 180.0))
        self.attenuation_steps.set(rng.randint(0, 31))
        self.mode.set(rng.choice(self.MODES))
        self.setpoint_vector.set([round(rng.uniform(-1.0, 1.0), 4) for _ in range(4)])
        self.fine.randomize(rng)


class MockRig(Instrument):
    """Top-level mock instrument with several channels."""

    def __init__(self, name: str, *, channels: int = 4) -> None:
        super().__init__(name)
        self.add_parameter(
            "temperature_k",
            unit="K",
            vals=Numbers(0.0, 500.0),
            parameter_class=ManualParameter,
            initial_value=300.0,
        )
        self.add_parameter(
            "uptime_s",
            vals=Numbers(0.0, 1e9),
            parameter_class=ManualParameter,
            initial_value=0.0,
        )
        self.add_parameter(
            "state",
            vals=Enum("boot", "ready", "error"),
            parameter_class=ManualParameter,
            initial_value="boot",
        )

        self._channels: list[MockControlChannel] = []
        for idx in range(channels):
            channel = MockControlChannel(self, f"ch{idx}")
            self.add_submodule(f"ch{idx}", channel)
            self._channels.append(channel)

    def get_idn(self) -> dict[str, str | None]:
        """Provide a synthetic IDN response to avoid transport warnings."""
        return {
            "vendor": "Quantify",
            "model": "MockRig",
            "serial": self.name,
            "firmware": "manual-test",
        }

    def randomize(self, rng: random.Random, elapsed_s: float) -> None:
        self.temperature_k.set(rng.uniform(260.0, 340.0))
        self.uptime_s.set(elapsed_s)
        self.state.set("ready" if rng.random() > 0.01 else "error")
        for channel in self._channels:
            channel.randomize(rng)


def _build_station_with_mocks(
    *, num_instruments: int, channels_per_instrument: int
) -> tuple[Station, list[MockRig]]:
    station = Station.default or Station()
    Station.default = station

    instruments: list[MockRig] = []
    for idx in range(num_instruments):
        inst = MockRig(f"mock_rig_{idx:03d}", channels=channels_per_instrument)
        station.add_component(inst)
        instruments.append(inst)
    return station, instruments


def _update_loop(
    *,
    instruments: list[MockRig],
    update_period: float,
    seed: int,
    stop_event: threading.Event,
) -> None:
    rng = random.Random(seed)
    start = time.monotonic()
    while not stop_event.is_set():
        elapsed = time.monotonic() - start
        for inst in instruments:
            inst.randomize(rng, elapsed)
        stop_event.wait(update_period)


def _cleanup(station: Station, instruments: list[MockRig]) -> None:
    for inst in instruments:
        with contextlib.suppress(Exception):
            station.remove_component(inst.name)
        with contextlib.suppress(Exception):
            inst.close()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Launch Instrument Monitor with many mock QCoDeS instruments."
    )
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--num-instruments", type=int, default=12)
    parser.add_argument("--channels-per-instrument", type=int, default=4)
    parser.add_argument("--update-period", type=float, default=0.3)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument(
        "--open-browser",
        action="store_true",
        help="Automatically open the monitor URL in the default browser.",
    )
    # Backward-compatible alias; kept hidden to reduce help noise.
    parser.add_argument("--no-browser", action="store_true", help=argparse.SUPPRESS)
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    station, instruments = _build_station_with_mocks(
        num_instruments=args.num_instruments,
        channels_per_instrument=args.channels_per_instrument,
    )

    handle = launch_instrument_monitor(
        host=args.host,
        port=args.port,
        open_browser=args.open_browser and not args.no_browser,
        log_level="INFO",
    )

    stop_event = threading.Event()
    updater = threading.Thread(
        target=_update_loop,
        kwargs={
            "instruments": instruments,
            "update_period": args.update_period,
            "seed": args.seed,
            "stop_event": stop_event,
        },
        daemon=True,
        name="MockInstrumentUpdater",
    )
    updater.start()

    total_channels = args.num_instruments * args.channels_per_instrument
    print(
        "Instrument monitor ready:",
        handle.url,
        f"(instruments={args.num_instruments}, channels={total_channels})",
    )
    print("Press Ctrl+C to stop.")

    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        updater.join(timeout=2.0)
        handle.stop()
        _cleanup(station, instruments)


if __name__ == "__main__":
    main()
