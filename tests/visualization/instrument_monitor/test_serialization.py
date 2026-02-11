from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
from pydantic import BaseModel

from quantify.visualization.instrument_monitor.serialization import to_jsonable


class _ModelWithAny(BaseModel):
    value: Any
    ts: datetime


def test_to_jsonable_serializes_numpy_array_from_pydantic_model() -> None:
    payload = _ModelWithAny(
        value=np.array([1.0, 2.0, 3.0]),
        ts=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )

    serialized = to_jsonable(payload)

    assert serialized["value"] == [1.0, 2.0, 3.0]
    assert isinstance(serialized["ts"], str)


def test_to_jsonable_serializes_complex_array_values() -> None:
    serialized = to_jsonable(np.array([1 + 2j, 3 + 4j]))

    assert serialized == ["(1+2j)", "(3+4j)"]


def test_to_jsonable_falls_back_to_string_for_unknown_object() -> None:
    class _Unknown:
        pass

    serialized = to_jsonable(_Unknown())

    assert isinstance(serialized, str)
    assert "_Unknown" in serialized
