from datetime import datetime, timezone
from inspect import signature
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import numpy as np

from quantify.juice.insmon._publisher import (
    InstrumentMonitorPublisher,
)
from quantify.visualization.instrument_monitor.models import Reading
from quantify.visualization.instrument_monitor.serialization import to_jsonable

if TYPE_CHECKING:
    from collections.abc import Callable


def test_to_jsonable_serializes_numpy_array_from_pydantic_model():
    reading_kwargs: dict[str, Any] = {
        "full_name": "dummy.frequency_response",
        "instrument": "dummy",
        "parameter": "frequency_response",
        "value": np.array([1.0, 2.0, 3.0]),
        "unit": "V",
        "ts": datetime(2025, 1, 1, tzinfo=timezone.utc),
    }
    if "qcodes_full_name" in signature(Reading).parameters:
        reading_kwargs["qcodes_full_name"] = reading_kwargs["full_name"]
    reading = Reading(**reading_kwargs)

    serialized = cast("dict[str, Any]", to_jsonable(reading))

    assert serialized["value"] == [1.0, 2.0, 3.0]
    assert isinstance(serialized["ts"], str)


def test_to_jsonable_serializes_complex_numpy_array_values():
    reading_kwargs: dict[str, Any] = {
        "full_name": "dummy.trace_complex",
        "instrument": "dummy",
        "parameter": "trace_complex",
        "value": np.array([1 + 2j, 3 + 4j]),
        "unit": None,
        "ts": datetime(2025, 1, 1, tzinfo=timezone.utc),
    }
    if "qcodes_full_name" in signature(Reading).parameters:
        reading_kwargs["qcodes_full_name"] = reading_kwargs["full_name"]
    reading = Reading(**reading_kwargs)

    serialized = cast("dict[str, Any]", to_jsonable(reading))

    assert serialized["value"] == ["(1+2j)", "(3+4j)"]


def test_save_snapshot_to_disk_serializes_numpy_values(
    tmp_path: Path, monkeypatch: Any
) -> None:
    def snapshot_path_for_test(snapshot_id: int) -> Path:
        return tmp_path / f"snapshot_{snapshot_id}.json"

    monkeypatch.setattr(
        "orangeqs.juice_ext.device_and_instruments.instrument_monitor._publisher.snapshot_path",
        snapshot_path_for_test,
    )
    publisher = InstrumentMonitorPublisher()
    reading_kwargs: dict[str, Any] = {
        "full_name": "dummy.trace",
        "instrument": "dummy",
        "parameter": "trace",
        "value": np.array([10, 20, 30]),
        "unit": None,
        "ts": datetime(2025, 1, 1, tzinfo=timezone.utc),
    }
    if "qcodes_full_name" in signature(Reading).parameters:
        reading_kwargs["qcodes_full_name"] = reading_kwargs["full_name"]
    reading = Reading(**reading_kwargs)

    save_snapshot_to_disk = cast(
        "Callable[[list[Reading]], int]",
        publisher._save_snapshot_to_disk,
    )
    snapshot_id = save_snapshot_to_disk([reading])
    payload = cast(
        "list[dict[str, Any]]",
        json.loads((tmp_path / f"snapshot_{snapshot_id}.json").read_text()),
    )

    assert payload[0]["value"] == [10, 20, 30]
    assert isinstance(payload[0]["ts"], str)


def test_to_jsonable_serializes_numpy_scalar_values():
    reading_kwargs: dict[str, Any] = {
        "full_name": "dummy.int_value",
        "instrument": "dummy",
        "parameter": "int_value",
        "value": np.int64(42),
        "unit": "",
        "ts": datetime(2025, 1, 1, tzinfo=timezone.utc),
    }
    if "qcodes_full_name" in signature(Reading).parameters:
        reading_kwargs["qcodes_full_name"] = reading_kwargs["full_name"]
    reading = Reading(**reading_kwargs)

    serialized = cast("dict[str, Any]", to_jsonable(reading))

    assert serialized["value"] == 42
    assert isinstance(serialized["value"], int)
