# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for snapshot poller warmup and callback ingestion."""

from __future__ import annotations

from datetime import UTC, datetime
import threading
import time
from typing import TYPE_CHECKING

from quantify.visualization.instrument_monitor.config import (
    DEFAULT_INGESTION_CONFIG,
    IngestionConfig,
)
from quantify.visualization.instrument_monitor.models import Reading
from quantify.visualization.instrument_monitor.poller import SnapshotPoller

if TYPE_CHECKING:
    import pytest


def _reading(parameter: str, value: object) -> Reading:
    return Reading(
        full_name=f"inst0.{parameter}",
        qcodes_full_name=f"inst0_{parameter}",
        instrument="inst0",
        parameter=parameter,
        value=value,
        unit="V",
        ts=datetime.now(UTC),
    )


class _RecordingDiscovery:
    """Discovery double that records the batches the poller hands over."""

    def __init__(self) -> None:
        self.delta_updates: list[list[Reading]] = []

    def direct_update_readings(self, new_readings: list[Reading]) -> list[object]:
        self.delta_updates.append(list(new_readings))
        return []


def _poller_after_warmup(
    discovery: _RecordingDiscovery, event_batch_limit: int
) -> SnapshotPoller:
    poller = SnapshotPoller(
        discovery=discovery,  # type: ignore[arg-type]
        config=IngestionConfig(
            warmup_total_passes=1,
            warmup_interval_s=0.0,
            event_batch_limit=event_batch_limit,
        ),
    )
    poller._warmup_complete = True
    return poller


def test_burst_of_sets_beyond_the_batch_limit_loses_no_parameter() -> None:
    discovery = _RecordingDiscovery()
    poller = _poller_after_warmup(discovery, event_batch_limit=3)

    for i in range(5):
        poller._event_queue.append(_reading(f"p{i}", float(i)))
    poller._tick_once()
    poller._tick_once()

    batches = [[r.parameter for r in batch] for batch in discovery.delta_updates]
    assert batches == [["p0", "p1", "p2"], ["p3", "p4"]]


def test_repeated_sets_of_one_parameter_reach_the_monitor_as_its_latest_value() -> None:
    discovery = _RecordingDiscovery()
    poller = _poller_after_warmup(discovery, event_batch_limit=10)

    poller._event_queue.append(_reading("freq", 1.0))
    poller._event_queue.append(_reading("power", 5.0))
    poller._event_queue.append(_reading("freq", 3.0))
    poller._tick_once()

    (batch,) = discovery.delta_updates
    assert [(r.parameter, r.value) for r in batch] == [("freq", 3.0), ("power", 5.0)]


def test_tick_switches_to_direct_updates_after_warmup(monkeypatch) -> None:
    class _FakeCallbackManager:
        def __init__(self, _on_change) -> None:
            self.started = False
            self.stopped = False

        def start(self) -> None:
            self.started = True

        def stop(self) -> None:
            self.stopped = True

    class _FakeDiscovery:
        def __init__(self) -> None:
            self.snapshot_updates: list[list[Reading]] = []
            self.delta_updates: list[list[Reading]] = []

        def update_readings(self, new_readings: list[Reading]) -> list[object]:
            self.snapshot_updates.append(list(new_readings))
            return []

        def direct_update_readings(self, new_readings: list[Reading]) -> list[object]:
            self.delta_updates.append(list(new_readings))
            return []

        def discover_instruments(self) -> list[object]:
            return ["inst0"]

    monkeypatch.setattr(
        "quantify.visualization.instrument_monitor.poller.GlobalParameterCallbackManager",
        _FakeCallbackManager,
    )

    discovery = _FakeDiscovery()
    poller = SnapshotPoller(
        discovery=discovery,  # type: ignore[arg-type]
        config=IngestionConfig(
            warmup_total_passes=1,
            warmup_interval_s=0.0,
            event_batch_limit=10,
        ),
    )

    snapshot_passes: list[list[object]] = []
    monkeypatch.setattr(
        poller,
        "_run_snapshot_pass",
        lambda instruments: snapshot_passes.append(list(instruments)),
    )

    poller._event_queue.append(_reading("freq", 1.0))
    poller._tick_once()

    assert len(discovery.snapshot_updates) == 1
    assert discovery.delta_updates == []
    assert snapshot_passes == [["inst0"]]
    assert poller._warmup_complete is True

    poller._event_queue.append(_reading("freq", 2.0))
    poller._tick_once()

    assert len(discovery.delta_updates) == 1
    assert discovery.delta_updates[0][0].value == 2.0


def test_start_and_stop_manage_callback_lifecycle(monkeypatch) -> None:
    class _FakeCallbackManager:
        def __init__(self, _on_change) -> None:
            self.started = False
            self.stopped = False

        def start(self) -> None:
            self.started = True

        def stop(self) -> None:
            self.stopped = True

    class _FakeDiscovery:
        def update_readings(self, new_readings: list[Reading]) -> list[object]:
            return []

        def direct_update_readings(self, new_readings: list[Reading]) -> list[object]:
            return []

        def discover_instruments(self) -> list[object]:
            return []

    monkeypatch.setattr(
        "quantify.visualization.instrument_monitor.poller.GlobalParameterCallbackManager",
        _FakeCallbackManager,
    )

    discovery = _FakeDiscovery()
    poller = SnapshotPoller(
        discovery=discovery,  # type: ignore[arg-type]
        config=IngestionConfig(
            warmup_total_passes=1,
            warmup_interval_s=1.0,
            event_batch_limit=10,
        ),
    )
    monkeypatch.setattr(poller, "_poll_loop", lambda: None)

    poller.start()
    assert poller._subscriber_mgr.started is True  # type: ignore[attr-defined]
    poller.stop()
    assert poller._subscriber_mgr.stopped is True  # type: ignore[attr-defined]


def test_stop_does_not_wait_for_an_instrument_that_is_slow_to_answer() -> None:
    snapshot_running = threading.Event()
    release_snapshot = threading.Event()

    class _SlowDiscovery:
        def discover_instruments(self) -> list[object]:
            return ["slow_instrument"]

        def get_snapshot(self, _instrument: object) -> dict[str, object]:
            snapshot_running.set()
            release_snapshot.wait(timeout=30)
            return {}

        def process_snapshot(
            self, _instrument: object, _snapshot: dict[str, object]
        ) -> list[Reading]:
            return []

        def update_readings(self, _readings: list[Reading]) -> list[object]:
            return []

    poller = SnapshotPoller(
        discovery=_SlowDiscovery(),  # type: ignore[arg-type]
        config=IngestionConfig(warmup_total_passes=1, warmup_interval_s=0.0),
    )
    poller.start()
    stopper = threading.Thread(target=poller.stop)
    try:
        assert snapshot_running.wait(timeout=5)
        stopper.start()
        stopper.join(timeout=2)
        stopped_while_instrument_is_slow = not stopper.is_alive()
    finally:
        release_snapshot.set()
        poller.stop()
    assert stopped_while_instrument_is_slow


def test_poller_without_a_config_uses_the_documented_defaults() -> None:
    poller = SnapshotPoller(discovery=_RecordingDiscovery())  # type: ignore[arg-type]

    assert poller._config == DEFAULT_INGESTION_CONFIG


def test_restarting_a_stopped_poller_leaves_one_polling_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    in_first_tick = threading.Event()
    finish_first_tick = threading.Event()
    ticks: list[threading.Thread] = []

    def tick() -> None:
        ticks.append(threading.current_thread())
        if len(ticks) == 1:
            in_first_tick.set()
            finish_first_tick.wait(timeout=5)
        time.sleep(0.01)

    poller = SnapshotPoller(
        discovery=_RecordingDiscovery(),  # type: ignore[arg-type]
        poll_interval=0.0,
        config=IngestionConfig(warmup_total_passes=1, warmup_interval_s=0.0),
    )
    monkeypatch.setattr(poller, "_tick_once", tick)
    poller.start()
    first_thread = poller._poll_thread
    try:
        assert in_first_tick.wait(timeout=5)
        poller.stop()
        poller.start()
        finish_first_tick.set()
        assert first_thread is not None
        first_thread.join(timeout=2)
        first_thread_ended = not first_thread.is_alive()
        second_thread = poller._poll_thread
        assert second_thread is not first_thread
        assert second_thread is not None
        second_thread_runs = second_thread.is_alive()
    finally:
        finish_first_tick.set()
        poller.stop()
    assert first_thread_ended
    assert second_thread_runs


def test_restarted_poller_still_takes_its_warmup_snapshots(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Discovery:
        def __init__(self) -> None:
            self.updates: list[list[Reading]] = []

        def discover_instruments(self) -> list[object]:
            return ["inst0"]

        def get_snapshot(self, _instrument: object) -> dict[str, object]:
            return {}

        def process_snapshot(
            self, _instrument: object, _snapshot: dict[str, object]
        ) -> list[Reading]:
            return [_reading("freq", 1.0)]

        def update_readings(self, readings: list[Reading]) -> list[object]:
            self.updates.append(list(readings))
            return []

    discovery = _Discovery()
    poller = SnapshotPoller(
        discovery=discovery,  # type: ignore[arg-type]
        config=IngestionConfig(warmup_total_passes=2, warmup_interval_s=0.0),
    )
    monkeypatch.setattr(poller, "_poll_loop", lambda: None)
    poller.start()
    poller.stop()
    poller.start()
    try:
        poller._tick_once()
    finally:
        poller.stop()

    assert [[r.parameter for r in batch] for batch in discovery.updates] == [["freq"]]
