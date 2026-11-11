# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for the dashboard-side subscriber that feeds snapshots and deltas."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import logging
from pathlib import Path
from typing import Any

import pytest

from quantify.juice.insmon import _publisher, _subscriber
from quantify.juice.insmon._events import (
    DeltaUpdate,
    FullUpdate,
    InstrumentMonitorSnapshotEvent,
    InstrumentMonitorUpdateEvent,
)
from quantify.juice.insmon._publisher import InstrumentMonitorPublisher
from quantify.juice.insmon._subscriber import InstrumentMonitorSubscriber
from quantify.visualization.instrument_monitor.discovery import InstrumentDiscovery
from quantify.visualization.instrument_monitor.models import Reading

_MISSING_SNAPSHOT_ID = 4


class _FakeJuiceSubscriber:
    """Hands out queued items; an exception in the queue is raised by ``get``."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[object] = asyncio.Queue()
        self.idle = asyncio.Event()
        self.get_calls = 0
        self.asked_once = asyncio.Event()
        self.always_fail = False

    def subscribe(self, *args: Any, **kwargs: Any) -> None:
        pass

    async def get(self) -> object:
        self.get_calls += 1
        self.asked_once.set()
        if self.always_fail:
            await asyncio.sleep(0)
            raise ConnectionError("socket closed")
        if self.queue.empty():
            # The loop asks for the next event: all queued events are handled.
            self.idle.set()
        item = await self.queue.get()
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def fake_juice(monkeypatch: pytest.MonkeyPatch) -> _FakeJuiceSubscriber:
    fake = _FakeJuiceSubscriber()
    monkeypatch.setattr(_subscriber, "subscriber_async", lambda: fake)
    monkeypatch.setattr(_subscriber, "_ERROR_BACKOFF_S", 0.0)
    return fake


@pytest.fixture
def snapshot_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    def snapshot_path_for_test(snapshot_id: int) -> Path:
        return tmp_path / f"snapshot_{snapshot_id}.json"

    monkeypatch.setattr(_publisher, "snapshot_path", snapshot_path_for_test)
    monkeypatch.setattr(_subscriber, "snapshot_path", snapshot_path_for_test)
    return tmp_path


def _reading(value: float, parameter: str = "param") -> Reading:
    return Reading(
        full_name=f"inst.{parameter}",
        qcodes_full_name=f"inst_{parameter}",
        instrument="inst",
        parameter=parameter,
        value=value,
        unit=None,
        ts=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _saved_snapshot_ids(*values: float) -> list[int]:
    """Save one snapshot per value with one publisher, so each gets its own file."""
    publisher = InstrumentMonitorPublisher()
    return [
        publisher._save_snapshot_to_disk([_reading(value)])  # pyright: ignore[reportPrivateUsage]
        for value in values
    ]


def _delta_update(
    value: float, parameter: str = "param"
) -> InstrumentMonitorUpdateEvent:
    return InstrumentMonitorUpdateEvent(
        mode="delta", update=DeltaUpdate(readings=[_reading(value, parameter)])
    )


def _full_update(
    snapshot_id: int, identity: str | None = None
) -> InstrumentMonitorUpdateEvent:
    return InstrumentMonitorUpdateEvent(
        mode="full", update=FullUpdate(snapshot_id=snapshot_id), identity=identity
    )


async def _run_until_all_handled(
    fake: _FakeJuiceSubscriber, *events: object
) -> tuple[InstrumentMonitorSubscriber, InstrumentDiscovery]:
    discovery = InstrumentDiscovery()
    subscriber = InstrumentMonitorSubscriber(discovery, loop=asyncio.get_running_loop())
    for event in events:
        fake.queue.put_nowait(event)
    await asyncio.wait_for(fake.idle.wait(), timeout=5)
    return subscriber, discovery


@pytest.mark.usefixtures("snapshot_dir")
async def test_subscriber_survives_a_missing_snapshot_file(
    fake_juice: _FakeJuiceSubscriber,
    caplog: pytest.LogCaptureFixture,
) -> None:
    (good_id,) = _saved_snapshot_ids(1.0)

    subscriber, discovery = await _run_until_all_handled(
        fake_juice, _full_update(_MISSING_SNAPSHOT_ID), _full_update(good_id)
    )

    assert not subscriber._process_future.done()  # pyright: ignore[reportPrivateUsage]
    assert [r.value for r in discovery.get_current_state()] == [1.0]
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert "Snapshot file not found" in str(errors[0].exc_info)
    subscriber.stop()


@pytest.mark.usefixtures("snapshot_dir")
async def test_subscriber_survives_a_failing_get(
    fake_juice: _FakeJuiceSubscriber,
) -> None:
    (good_id,) = _saved_snapshot_ids(2.0)

    subscriber, discovery = await _run_until_all_handled(
        fake_juice, ValueError("malformed frame"), _full_update(good_id)
    )

    assert not subscriber._process_future.done()  # pyright: ignore[reportPrivateUsage]
    assert [r.value for r in discovery.get_current_state()] == [2.0]
    subscriber.stop()


@pytest.mark.usefixtures("snapshot_dir")
async def test_subscriber_loads_a_later_snapshot_after_the_first_one_failed(
    fake_juice: _FakeJuiceSubscriber,
) -> None:
    (good_id,) = _saved_snapshot_ids(3.0)

    subscriber, discovery = await _run_until_all_handled(
        fake_juice,
        InstrumentMonitorSnapshotEvent(snapshot_id=_MISSING_SNAPSHOT_ID),
        InstrumentMonitorSnapshotEvent(snapshot_id=good_id),
    )

    assert [r.value for r in discovery.get_current_state()] == [3.0]
    subscriber.stop()


@pytest.mark.usefixtures("snapshot_dir")
async def test_subscriber_ignores_deltas_after_a_full_update_that_failed(
    fake_juice: _FakeJuiceSubscriber,
) -> None:
    subscriber, discovery = await _run_until_all_handled(
        fake_juice, _full_update(_MISSING_SNAPSHOT_ID), _delta_update(9.0)
    )

    assert discovery.get_current_state() == []
    subscriber.stop()


async def test_subscriber_waits_before_retrying_when_get_keeps_failing(
    fake_juice: _FakeJuiceSubscriber, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_subscriber, "_ERROR_BACKOFF_S", 60.0)
    fake_juice.always_fail = True

    subscriber = InstrumentMonitorSubscriber(
        InstrumentDiscovery(), loop=asyncio.get_running_loop()
    )
    await asyncio.wait_for(fake_juice.asked_once.wait(), timeout=5)
    await asyncio.sleep(0.1)

    assert fake_juice.get_calls == 1
    subscriber.stop()


@pytest.mark.usefixtures("snapshot_dir")
async def test_subscriber_applies_deltas_only_after_a_full_update(
    fake_juice: _FakeJuiceSubscriber,
) -> None:
    (good_id,) = _saved_snapshot_ids(1.0)
    discovery = InstrumentDiscovery()
    subscriber = InstrumentMonitorSubscriber(discovery, loop=asyncio.get_running_loop())

    fake_juice.queue.put_nowait(_delta_update(9.0, parameter="too_early"))
    fake_juice.queue.put_nowait(_full_update(good_id))
    await asyncio.wait_for(fake_juice.idle.wait(), timeout=5)
    assert [r.value for r in discovery.get_current_state()] == [1.0]

    fake_juice.idle.clear()
    fake_juice.queue.put_nowait(_delta_update(5.0))
    await asyncio.wait_for(fake_juice.idle.wait(), timeout=5)
    assert [r.value for r in discovery.get_current_state()] == [5.0]
    subscriber.stop()


@pytest.mark.usefixtures("snapshot_dir")
async def test_subscriber_follows_only_the_first_source_identity(
    fake_juice: _FakeJuiceSubscriber,
) -> None:
    first_id, other_id = _saved_snapshot_ids(1.0, 2.0)

    subscriber, discovery = await _run_until_all_handled(
        fake_juice,
        _full_update(first_id, identity="user-a"),
        _full_update(other_id, identity="user-b"),
    )

    assert subscriber.source_identity == "user-a"
    assert [r.value for r in discovery.get_current_state()] == [1.0]
    subscriber.stop()


@pytest.mark.usefixtures("snapshot_dir")
async def test_subscriber_skips_an_event_whose_update_does_not_match_its_mode(
    fake_juice: _FakeJuiceSubscriber, caplog: pytest.LogCaptureFixture
) -> None:
    (good_id,) = _saved_snapshot_ids(1.0)
    mismatched = InstrumentMonitorUpdateEvent(
        mode="full", update=DeltaUpdate(readings=[_reading(9.0)])
    )

    subscriber, discovery = await _run_until_all_handled(
        fake_juice, mismatched, _full_update(good_id)
    )

    assert [r.value for r in discovery.get_current_state()] == [1.0]
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert "Expected FullUpdate" in str(errors[0].exc_info)
    subscriber.stop()
