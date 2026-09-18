from __future__ import annotations

import numpy as np
import pytest

from quantify.backends.qblox_scheduler import qrc_compat
from quantify.backends.qblox_scheduler.qrc_compat import (
    _initial_clock_freq_for_qrc,
    _is_qrc_channel,
    _is_qrc_channel_safe,
    _qrc_lo_freq_for_batch,
    _qrc_max_batch_size,
    _resolve_qrc_lo_param,
    apply_qrc_workarounds,
    pop_swept_signal_type,
)


def _max_batch_size(
    frequencies: np.ndarray, if_freq: float, if_bandwidth: float, if_minimum: float
) -> int:
    """
    Minimal, self-contained reimplementation of a generic max-batch-size function, to
    exercise `_qrc_max_batch_size`'s orchestration (computing `if_freq`, delegating to
    the injected function) independently of any specific caller's own implementation.
    """
    sweeping_up = frequencies[0] < frequencies[1]

    if np.abs(if_freq) < if_minimum:
        return 1
    elif if_freq < 0:
        if_range = (
            abs(if_freq) - if_minimum if sweeping_up else if_bandwidth - abs(if_freq)
        )
    else:
        if_range = if_bandwidth - if_freq if sweeping_up else if_freq - if_minimum

    nr_of_batches = np.ceil((np.max(frequencies) - np.min(frequencies)) / if_range)

    return (
        1
        if np.isnan(nr_of_batches)
        else max(1, int(np.floor(len(frequencies) / nr_of_batches)))
    )


class _FakePorts:
    def __init__(self, **values: str):
        self._values = values
        self.parameters = {name: (lambda v=v: v) for name, v in values.items()}

    def __getattr__(self, name: str):
        try:
            value = self._values[name]
        except KeyError:
            raise AttributeError(name) from None
        return lambda: value


class _FakeElement:
    """Minimal stand-in exposing just the `ports`/`quantum_device()` shape these
    helpers need -- not a real quantify or scqt device element."""

    def __init__(self, name: str, **ports: str):
        self.name = name
        self.ports = _FakePorts(**ports)

    def quantum_device(self) -> str:
        return f"{self.name}_device"


class _FakeParameter:
    """Stand-in for a settable QCoDeS `Parameter`: callable with 0 args to get,
    1 arg to set."""

    def __init__(self, value: float | None = None):
        self._value = value

    def __call__(self, *args):
        if args:
            (self._value,) = args
            return None
        return self._value


class _FakeModulationFrequencies:
    def __init__(self):
        self.ro_lo_freq = _FakeParameter()
        self.mw_lo_freq = _FakeParameter()
        self.ro_interm_freq = _FakeParameter()
        self.mw_interm_freq = _FakeParameter()


class _FakeHardwareOptions:
    def __init__(self):
        self.modulation_frequencies = _FakeModulationFrequencies()


class _FakeQuantumDevice:
    def __init__(self, graph):
        self._graph = graph

    def generate_hardware_config(self):
        return {"connectivity": {"graph": self._graph}}


class _FakeCluster:
    def __init__(self, is_qrc_type: bool = True):
        self.submodules = {"module9": type("_Mod", (), {"is_qrc_type": is_qrc_type})()}


def _patch_qrc_connectivity(monkeypatch, element, graph, is_qrc_type: bool = True):
    fake_instruments = {
        element.quantum_device(): _FakeQuantumDevice(graph),
        "cluster1": _FakeCluster(is_qrc_type),
    }
    monkeypatch.setattr(
        qrc_compat.Instrument,
        "find_instrument",
        staticmethod(lambda name: fake_instruments[name]),
    )


@pytest.fixture
def qubit():
    return _FakeElement("q0", readout="q0:res", microwave="q0:mw")


def test_qrc_lo_freq_for_batch_returns_on_grid_midpoint():
    frequencies = np.array([6.9e9, 7.3e9])
    assert _qrc_lo_freq_for_batch(frequencies) == 7.1e9


def test_qrc_lo_freq_for_batch_rounds_to_nearest_grid_point():
    frequencies = np.array([6.95e9, 7.02e9])
    # midpoint = 6.985e9 -> nearest 100 MHz grid point is 7.0e9.
    assert _qrc_lo_freq_for_batch(frequencies) == 7.0e9


def test_qrc_lo_freq_for_batch_uses_span_not_element_order():
    ascending = np.array([6.9e9, 7.0e9, 7.1e9, 7.2e9, 7.3e9])
    descending = ascending[::-1]

    assert _qrc_lo_freq_for_batch(ascending) == 7.1e9
    assert _qrc_lo_freq_for_batch(descending) == 7.1e9


def test_is_qrc_channel_finds_port_grouped_into_a_list_edge(qubit, monkeypatch):
    """
    Quantify's connectivity syntax allows one hardware channel to be wired to
    several qubit ports at once -- the standard way to wire a multiplexed QRC
    feedline, e.g. `["cluster.module.complex_output_0", ["q0:res", "q1:res"]]`.
    """
    _patch_qrc_connectivity(
        monkeypatch,
        qubit,
        graph=[
            ["cluster1.module9.complex_output_0", ["q0:res", "some_other_qubit:res"]],
            ["cluster1.module9.complex_input_0", ["q0:res", "some_other_qubit:res"]],
        ],
    )

    assert _is_qrc_channel(signal_type="readout", element=qubit) is True


def test_is_qrc_channel_finds_port_as_list_edge_source(qubit, monkeypatch):
    _patch_qrc_connectivity(
        monkeypatch,
        qubit,
        graph=[
            [["q0:res", "some_other_qubit:res"], "cluster1.module9.complex_output_0"]
        ],
    )

    assert _is_qrc_channel(signal_type="readout", element=qubit) is True


def test_is_qrc_channel_false_when_port_not_in_connectivity(qubit, monkeypatch):
    _patch_qrc_connectivity(
        monkeypatch,
        qubit,
        graph=[["cluster1.module9.complex_output_0", "some_other_qubit:res"]],
    )

    assert _is_qrc_channel(signal_type="readout", element=qubit) is False


def test_is_qrc_channel_false_for_non_qrc_module(qubit, monkeypatch):
    _patch_qrc_connectivity(
        monkeypatch,
        qubit,
        graph=[["cluster1.module9.complex_output_0", "q0:res"]],
        is_qrc_type=False,
    )

    assert _is_qrc_channel(signal_type="readout", element=qubit) is False


def test_is_qrc_channel_finds_feedline_via_input_or_output_port(monkeypatch):
    """A feedline-style element exposes `input`/`output` instead of a single
    `readout` port -- `_resolve_element_ports` must fall back to those."""
    feedline = _FakeElement("feedline1", input="feedline1:in", output="feedline1:out")
    _patch_qrc_connectivity(
        monkeypatch,
        feedline,
        graph=[
            ["cluster1.module9.complex_output_0", "feedline1:in"],
            ["feedline1:out", "cluster1.module9.complex_input_0"],
        ],
    )

    assert _is_qrc_channel(signal_type="readout", element=feedline) is True


def test_resolve_element_ports_reraises_when_neither_shape_matches():
    """A port lookup failure that isn't the known qubit-vs-feedline shape mismatch
    must still raise, so detection failure stays visible instead of being silently
    misattributed to "not a QRC channel"."""
    feedline = _FakeElement("f1", input="f1:in", output="f1:out")

    with pytest.raises(KeyError):
        qrc_compat._resolve_element_ports("microwave", feedline)


def test_is_qrc_channel_safe_treats_detection_failure_as_false(qubit, monkeypatch):
    def _raise(signal_type, element):
        raise RuntimeError("no connectivity graph")

    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", _raise)

    assert _is_qrc_channel_safe(signal_type="readout", element=qubit) is False


def test_qrc_max_batch_size_returns_none_when_not_qrc(qubit, monkeypatch):
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: False)

    result = _qrc_max_batch_size(
        qubit, np.arange(6.9e9, 8e9, 250e3), "readout", _max_batch_size
    )

    assert result is None


def test_qrc_max_batch_size_matches_real_wide_sweep(qubit, monkeypatch):
    """
    A 6.9-8 GHz sweep (1.1 GHz wide) on a QRC channel. Batch width must respect
    the NCO's real +/-500 MHz range around a grid-aligned LO. Expected value
    independently computed: worst-case start IF +/-50 MHz, NCO range 500 MHz, so
    usable range per batch is 450 MHz; ceil(1.1 GHz / 450 MHz) = 3 batches over
    4400 points -> 1466 points per batch.
    """
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: True)
    frequencies = np.arange(6.9e9, 8e9, 250e3)

    result = _qrc_max_batch_size(qubit, frequencies, "readout", _max_batch_size)

    assert result == 1466


def test_qrc_max_batch_size_sweeping_down(qubit, monkeypatch):
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: True)
    frequencies = np.arange(8e9, 6.9e9, -250e3)

    result = _qrc_max_batch_size(qubit, frequencies, "readout", _max_batch_size)

    assert result == 1466


def test_initial_clock_freq_for_qrc_grid_aligns_lo():
    # lo_ideal = 7.05e9 - 100e6 = 6.95e9 -> nearest 100 MHz grid point is 7.0e9.
    result = _initial_clock_freq_for_qrc(first_frequency=7.05e9, interm_freq=100e6)

    assert result == 7.0e9 + 100e6


def test_resolve_qrc_lo_param_returns_none_when_not_qrc(qubit, monkeypatch):
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: False)

    assert _resolve_qrc_lo_param(qubit, "readout") is None


def test_resolve_qrc_lo_param_returns_matching_lo_parameter(qubit, monkeypatch):
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: True)
    qubit.hardware_options = _FakeHardwareOptions()
    qubit.hardware_options.modulation_frequencies.ro_lo_freq(7e9)

    lo_param = _resolve_qrc_lo_param(qubit, "readout")

    assert lo_param is qubit.hardware_options.modulation_frequencies.ro_lo_freq
    assert lo_param() == 7e9


class _FakeGettable:
    """Minimal stand-in for a `quantify.gettables.ScheduleGettable` subclass,
    exposing just the state `apply_qrc_workarounds` reads/writes."""

    def __init__(self, schedule_kwargs, quantum_device, evaluated_sched_kwargs):
        self.schedule_kwargs = schedule_kwargs
        self.quantum_device = quantum_device
        self._evaluated_sched_kwargs = evaluated_sched_kwargs


class _FakeBatchedParameter:
    batched = True

    def __call__(self):
        return None


class _FakeUnbatchedParameter:
    """Stand-in for a kwarg that has a `.batched` attribute but is never the
    swept one -- e.g. `states` in `measure_acquisition_weights`, always `False`."""

    batched = False

    def __call__(self):
        return 0


class _FakeQuantumDeviceWithElement:
    def __init__(self, element, name="q0"):
        self._element = element
        self._name = name

    def get_element(self, name):
        assert name == self._name
        return self._element


def test_pop_swept_signal_type_pops_and_returns_tag():
    schedule_kwargs = {"qubit_name": "q0", "_swept_signal_type": "readout"}

    result = pop_swept_signal_type(schedule_kwargs)

    assert result == "readout"
    assert "_swept_signal_type" not in schedule_kwargs


def test_pop_swept_signal_type_none_when_untagged_or_absent():
    assert pop_swept_signal_type({"qubit_name": "q0"}) is None
    assert pop_swept_signal_type(None) is None


def test_apply_qrc_workarounds_noop_when_not_tagged():
    gettable = _FakeGettable(
        schedule_kwargs={"qubit_name": "q0"},
        quantum_device=None,
        evaluated_sched_kwargs={},
    )

    apply_qrc_workarounds(gettable, swept_signal_type=None)

    assert gettable._evaluated_sched_kwargs == {}


def test_apply_qrc_workarounds_sets_lo_and_injects_clock_freq(qubit, monkeypatch):
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: True)
    qubit.hardware_options = _FakeHardwareOptions()
    qubit.hardware_options.modulation_frequencies.ro_interm_freq(100e6)

    gettable = _FakeGettable(
        schedule_kwargs={
            "qubit_name": "q0",
            "frequencies": _FakeBatchedParameter(),
        },
        quantum_device=_FakeQuantumDeviceWithElement(qubit),
        evaluated_sched_kwargs={"frequencies": np.array([6.9e9, 7.3e9])},
    )

    apply_qrc_workarounds(gettable, swept_signal_type="readout")

    assert qubit.hardware_options.modulation_frequencies.ro_lo_freq() == 7.1e9
    assert gettable._evaluated_sched_kwargs["initial_clock_freq"] == (
        _initial_clock_freq_for_qrc(first_frequency=6.9e9, interm_freq=100e6)
    )


def test_apply_qrc_workarounds_recomputes_lo_per_batch(qubit, monkeypatch):
    """
    The bug per-batch realignment fixes: without it, the LO gets grid-aligned once,
    from the sweep's overall first batch, and every later batch keeps reusing that
    same LO -- drifting outside the NCO's usable range for wide sweeps. Each call
    must recompute the grid-aligned LO fresh from whichever batch is about to
    compile, not the first one.
    """
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: True)
    qubit.hardware_options = _FakeHardwareOptions()
    quantum_device = _FakeQuantumDeviceWithElement(qubit)
    schedule_kwargs = {"qubit_name": "q0", "frequencies": _FakeBatchedParameter()}

    # First batch: midpoint = 5.98025e9, rounds to 6.0e9.
    gettable = _FakeGettable(
        schedule_kwargs=schedule_kwargs,
        quantum_device=quantum_device,
        evaluated_sched_kwargs={"frequencies": np.array([5.98e9, 5.9805e9])},
    )
    apply_qrc_workarounds(gettable, swept_signal_type="readout")
    assert qubit.hardware_options.modulation_frequencies.ro_lo_freq() == 6.0e9

    # A later, far-away batch must recompute, not reuse the first batch's LO:
    # midpoint = 7.90025e9, rounds to 7.9e9.
    gettable._evaluated_sched_kwargs = {"frequencies": np.array([7.9e9, 7.9005e9])}
    apply_qrc_workarounds(gettable, swept_signal_type="readout")
    assert qubit.hardware_options.modulation_frequencies.ro_lo_freq() == 7.9e9


def test_apply_qrc_workarounds_noop_when_channel_not_qrc(qubit, monkeypatch):
    """A tagged sweep whose signal path isn't actually on a QRC module must leave
    the LO untouched (distinct from an untagged sweep, see the no-op test above)."""
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: False)
    qubit.hardware_options = _FakeHardwareOptions()
    qubit.hardware_options.modulation_frequencies.ro_lo_freq(1.23e9)

    gettable = _FakeGettable(
        schedule_kwargs={
            "qubit_name": "q0",
            "frequencies": _FakeBatchedParameter(),
        },
        quantum_device=_FakeQuantumDeviceWithElement(qubit),
        evaluated_sched_kwargs={"frequencies": np.array([5.98e9])},
    )

    apply_qrc_workarounds(gettable, swept_signal_type="readout")

    assert qubit.hardware_options.modulation_frequencies.ro_lo_freq() == 1.23e9


def test_apply_qrc_workarounds_survives_missing_evaluated_kwargs(qubit, monkeypatch):
    """Calling before `initialize()` -- no `_evaluated_sched_kwargs` yet -- must not
    raise; there's simply no batch to realign to yet."""
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: True)

    gettable = _FakeGettable(
        schedule_kwargs={"qubit_name": "q0", "frequencies": _FakeBatchedParameter()},
        quantum_device=_FakeQuantumDeviceWithElement(qubit),
        evaluated_sched_kwargs={},
    )
    del gettable._evaluated_sched_kwargs

    apply_qrc_workarounds(gettable, swept_signal_type="readout")  # no raise


def test_apply_qrc_workarounds_disambiguates_readout_vs_microwave(qubit, monkeypatch):
    """When both signal paths are on QRC modules, realignment must act on whichever
    one the swept parameter actually belongs to, per the explicit `swept_signal_type`
    -- not blindly realign readout while a microwave sweep goes unaligned, or the
    reverse."""
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: True)
    qubit.hardware_options = _FakeHardwareOptions()
    qubit.hardware_options.modulation_frequencies.ro_lo_freq(1.23e9)
    qubit.hardware_options.modulation_frequencies.mw_lo_freq(4.56e9)

    gettable = _FakeGettable(
        schedule_kwargs={
            "qubit_name": "q0",
            "spec_frequencies": _FakeBatchedParameter(),
        },
        quantum_device=_FakeQuantumDeviceWithElement(qubit),
        evaluated_sched_kwargs={"spec_frequencies": np.array([5.98e9, 5.9805e9])},
    )

    apply_qrc_workarounds(gettable, swept_signal_type="microwave")

    # Only the microwave LO (the one actually swept) should have moved.
    assert qubit.hardware_options.modulation_frequencies.mw_lo_freq() == 6.0e9
    assert qubit.hardware_options.modulation_frequencies.ro_lo_freq() == 1.23e9


def test_apply_qrc_workarounds_skips_kwarg_with_falsy_batched_attribute(
    qubit, monkeypatch
):
    """A kwarg with a `.batched` attribute that's always `False` (e.g. `states` in
    `measure_acquisition_weights`) must not be picked as the swept frequency."""
    monkeypatch.setattr(qrc_compat, "_is_qrc_channel", lambda **_: True)
    qubit.hardware_options = _FakeHardwareOptions()
    qubit.hardware_options.modulation_frequencies.ro_lo_freq(1.23e9)

    gettable = _FakeGettable(
        schedule_kwargs={"qubit_name": "q0", "states": _FakeUnbatchedParameter()},
        quantum_device=_FakeQuantumDeviceWithElement(qubit),
        evaluated_sched_kwargs={"states": 0},
    )

    apply_qrc_workarounds(gettable, swept_signal_type="readout")

    # No genuinely swept frequency in schedule_kwargs -- the LO must be left
    # untouched, not clobbered with the state index (0) as Hz.
    assert qubit.hardware_options.modulation_frequencies.ro_lo_freq() == 1.23e9


def test_apply_qrc_workarounds_skips_when_swept_param_is_other_signal_path(
    qubit, monkeypatch
):
    """With only readout QRC-connected, a swept parameter tagged as microwave must
    not realign readout's LO."""
    monkeypatch.setattr(
        qrc_compat,
        "_is_qrc_channel",
        lambda signal_type, **_: signal_type == "readout",
    )
    qubit.hardware_options = _FakeHardwareOptions()
    qubit.hardware_options.modulation_frequencies.ro_lo_freq(1.23e9)

    gettable = _FakeGettable(
        schedule_kwargs={
            "qubit_name": "q0",
            "spec_frequencies": _FakeBatchedParameter(),
        },
        quantum_device=_FakeQuantumDeviceWithElement(qubit),
        evaluated_sched_kwargs={"spec_frequencies": np.array([5.98e9, 5.9805e9])},
    )

    apply_qrc_workarounds(gettable, swept_signal_type="microwave")

    # readout's LO must be left untouched -- the swept frequencies belong to the
    # microwave path, which isn't on a QRC module here.
    assert qubit.hardware_options.modulation_frequencies.ro_lo_freq() == 1.23e9
