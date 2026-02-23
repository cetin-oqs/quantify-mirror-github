# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for StateStore change tracking behavior."""

from __future__ import annotations

from datetime import datetime, timezone

from quantify.visualization.instrument_monitor.models import Reading
from quantify.visualization.instrument_monitor.state_store import StateStore


def _reading(name: str, value: object) -> Reading:
    return Reading(
        full_name=f"inst0.{name}",
        qcodes_full_name=f"inst0_{name}",
        instrument="inst0",
        parameter=name,
        value=value,
        unit="V",
        ts=datetime.now(timezone.utc),
    )


def test_update_readings_emits_only_on_change() -> None:
    store = StateStore(max_events=10)

    first = _reading("freq", 1.0)
    second_same = _reading("freq", 1.0)
    third_changed = _reading("freq", 2.0)

    first_events = store.update_readings([first])
    assert len(first_events) == 1
    assert first_events[0].changed_fields == {"value", "unit"}

    same_events = store.update_readings([second_same])
    assert same_events == []

    changed_events = store.update_readings([third_changed])
    assert len(changed_events) == 1
    assert changed_events[0].changed_fields == {"value"}

    recent = store.get_recent_changes(limit=2)
    assert len(recent) == 2
    assert recent[0].reading.value == 2.0
    assert recent[1].reading.value == 1.0


def test_direct_update_readings_always_emits_and_respects_max_events() -> None:
    store = StateStore(max_events=2)

    ev1 = store.direct_update_readings([_reading("gain", 10)])
    ev2 = store.direct_update_readings([_reading("gain", 10)])
    ev3 = store.direct_update_readings([_reading("gain", 11)])

    assert len(ev1) == 1
    assert len(ev2) == 1
    assert len(ev3) == 1
    assert ev1[0].changed_fields == {"value"}

    # Ring buffer keeps newest entries only.
    recent = store.get_recent_changes(limit=10)
    assert len(recent) == 2
    assert [event.reading.value for event in recent] == [11, 10]
