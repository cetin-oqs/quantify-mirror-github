# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for snapshot poller warmup and callback ingestion."""

from __future__ import annotations

from datetime import datetime, timezone

from quantify.visualization.instrument_monitor.config import IngestionConfig
from quantify.visualization.instrument_monitor.models import Reading
from quantify.visualization.instrument_monitor.poller import SnapshotPoller


def _reading(parameter: str, value: object) -> Reading:
    return Reading(
        full_name=f"inst0.{parameter}",
        qcodes_full_name=f"inst0_{parameter}",
        instrument="inst0",
        parameter=parameter,
        value=value,
        unit="V",
        ts=datetime.now(timezone.utc),
    )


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
            warmup_total_passes=0,
            warmup_interval_s=1.0,
            event_batch_limit=10,
        ),
    )
    monkeypatch.setattr(poller, "_poll_loop", lambda: None)

    poller.start()
    assert poller._subscriber_mgr.started is True  # type: ignore[attr-defined]
    poller.stop()
    assert poller._subscriber_mgr.stopped is True  # type: ignore[attr-defined]
