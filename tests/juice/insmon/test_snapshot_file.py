# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for the snapshot file the publisher writes and the subscriber reads."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import Enum
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from quantify.juice.insmon import _publisher, _subscriber
from quantify.juice.insmon._publisher import InstrumentMonitorPublisher
from quantify.visualization.instrument_monitor.models import Reading
from quantify.visualization.instrument_monitor.serialization import to_jsonable


class _Color(Enum):
    RED = "red"


class _Custom:
    def __repr__(self) -> str:
        return "<Custom>"


_TS = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)

# One entry per kind of value a QCoDeS parameter can hand to the monitor.
_VALUES: dict[str, Any] = {
    "float": 1.5,
    "int": 7,
    "big int": 2**100,
    "str": "text",
    "none": None,
    "bool": True,
    "nan": math.nan,
    "inf": math.inf,
    "numpy float": np.float64(2.5),
    "numpy int": np.int64(3),
    "numpy bool": np.bool_(True),
    "numpy array with nan": np.array([1.0, 2.0, np.nan]),
    "numpy 2d array": np.arange(4).reshape(2, 2),
    "complex": 1 + 2j,
    "numpy complex array": np.array([1 + 2j, 3 + 4j]),
    "valid bytes": b"abc",
    "invalid utf8 bytes": b"ab\xff",
    "invalid utf8 bytes and nan": {"a": b"\xff", "b": math.nan},
    "set": {5},
    "tuple": (1, 2),
    "dict with int key": {1: "a"},
    "dict with tuple key": {(1, 2): "a"},
    "nested nan": {"a": [1, {"b": math.nan}]},
    "datetime": _TS,
    "timedelta": timedelta(seconds=3),
    "decimal": Decimal("1.50"),
    "enum": _Color.RED,
    "custom object": _Custom(),
    "non-ascii text": "µV Ω",
}


def _reading(value: Any = 1.0, *, unit: str | None = "V") -> Reading:
    return Reading(
        full_name="dummy.param",
        qcodes_full_name="dummy_param",
        instrument="dummy",
        parameter="param",
        value=value,
        unit=unit,
        ts=_TS,
    )


@pytest.fixture(autouse=True)
def snapshot_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Send snapshot files of both publisher and subscriber to a temp folder."""

    def snapshot_path_for_test(snapshot_id: int) -> Path:
        return tmp_path / f"snapshot_{snapshot_id}.json"

    monkeypatch.setattr(_publisher, "snapshot_path", snapshot_path_for_test)
    monkeypatch.setattr(_subscriber, "snapshot_path", snapshot_path_for_test)
    return tmp_path


def _save(readings: list[Reading]) -> int:
    return InstrumentMonitorPublisher()._save_snapshot_to_disk(readings)  # pyright: ignore[reportPrivateUsage]


def _written_json(snapshot_dir: Path, snapshot_id: int) -> Any:
    return json.loads((snapshot_dir / f"snapshot_{snapshot_id}.json").read_bytes())


@pytest.mark.parametrize("value", _VALUES.values(), ids=_VALUES.keys())
def test_snapshot_file_holds_the_same_json_as_to_jsonable(
    snapshot_dir: Path, value: Any
) -> None:
    readings = [_reading(value)]

    written = _written_json(snapshot_dir, _save(readings))

    expected = json.loads(json.dumps(to_jsonable(readings)))
    # Compare as text: NaN != NaN, and the Python fallback path can write NaN.
    assert json.dumps(written) == json.dumps(expected)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(math.nan, None, id="nan becomes null"),
        pytest.param(np.array([1.0, np.nan]), [1.0, None], id="numpy array"),
        pytest.param(np.int64(3), 3, id="numpy int"),
        pytest.param(
            np.array([1 + 2j, 3 + 4j]), ["(1+2j)", "(3+4j)"], id="numpy complex array"
        ),
        pytest.param(b"ab\xff", "ab�", id="invalid utf8 bytes are replaced"),
        pytest.param("µV Ω", "µV Ω", id="non-ascii text"),
    ],
)
def test_snapshot_file_value_encoding(
    snapshot_dir: Path, value: Any, expected: Any
) -> None:
    written = _written_json(snapshot_dir, _save([_reading(value)]))

    assert written[0]["value"] == expected


def test_snapshot_file_does_not_use_python_converter_for_plain_values(
    snapshot_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(_obj: object) -> Any:
        raise AssertionError("plain values must not go through the Python converter")

    monkeypatch.setattr(_publisher, "to_jsonable", forbidden)
    readings = [_reading(v) for v in (1.5, 7, "text", None, True)]

    written = _written_json(snapshot_dir, _save(readings))

    assert [r["value"] for r in written] == [1.5, 7, "text", None, True]


def test_failed_write_keeps_the_previous_snapshot_file(
    snapshot_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publisher = InstrumentMonitorPublisher()
    snapshot_id = publisher._save_snapshot_to_disk([_reading(1.5)])  # pyright: ignore[reportPrivateUsage]
    snapshot_file = snapshot_dir / f"snapshot_{snapshot_id}.json"
    previous = snapshot_file.read_bytes()
    publisher._snapshot_count = 0  # pyright: ignore[reportPrivateUsage]  # next save reuses the file name
    real_write_bytes = Path.write_bytes

    def write_half_then_fail(self: Path, data: bytes) -> int:
        real_write_bytes(self, data[: len(data) // 2])
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_bytes", write_half_then_fail)

    with pytest.raises(OSError, match="disk full"):
        publisher._save_snapshot_to_disk([_reading(2.5)])  # pyright: ignore[reportPrivateUsage]

    assert snapshot_file.read_bytes() == previous
    assert [p.name for p in snapshot_dir.iterdir()] == [snapshot_file.name]


def test_snapshot_file_converts_only_the_unserializable_reading_in_python(
    snapshot_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    converted: list[object] = []
    real_to_jsonable = _publisher.to_jsonable

    def spy(obj: object) -> Any:
        converted.append(obj)
        return real_to_jsonable(obj)

    monkeypatch.setattr(_publisher, "to_jsonable", spy)
    unserializable = _reading(b"ab\xff")
    readings = [_reading(1.5), unserializable, _reading("text")]

    written = _written_json(snapshot_dir, _save(readings))

    assert converted == [unserializable]
    assert [r["value"] for r in written] == [1.5, "ab\ufffd", "text"]


def test_snapshot_file_without_pydantic_fallback_support_still_written(
    snapshot_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def dump_json_without_fallback(*_args: Any, **kwargs: Any) -> bytes:
        # pydantic < 2.11 has no `fallback` argument and raises TypeError.
        raise TypeError(f"unexpected keyword argument {next(iter(kwargs))!r}")

    monkeypatch.setattr(
        _publisher,
        "_SNAPSHOT_ADAPTER",
        SimpleNamespace(dump_json=dump_json_without_fallback),
    )
    readings = [_reading(np.array([1.0, 2.0])), _reading(b"ab\xff")]

    written = _written_json(snapshot_dir, _save(readings))

    assert [r["value"] for r in written] == [[1.0, 2.0], "ab\ufffd"]


def test_subscriber_loads_what_publisher_wrote() -> None:
    readings = [
        _reading(1.5),
        _reading([1, 2, 3], unit=None),
        _reading("µV Ω", unit="Ω"),
    ]

    loaded = _subscriber._load_snapshot_from_disk(  # pyright: ignore[reportPrivateUsage]
        _save(readings)
    )

    assert loaded == readings


def test_subscriber_loads_snapshot_in_previous_ascii_format(
    snapshot_dir: Path,
) -> None:
    readings = [_reading(1.5), _reading("µV Ω", unit="Ω")]
    previous_format = json.dumps(to_jsonable(readings))
    assert previous_format.isascii()
    (snapshot_dir / "snapshot_3.json").write_text(previous_format)

    loaded = _subscriber._load_snapshot_from_disk(3)  # pyright: ignore[reportPrivateUsage]

    assert loaded == readings


_LOAD_IN_CHILD = """
import locale, sys
from pathlib import Path
from quantify.juice.insmon import _subscriber

folder = Path(sys.argv[1])
_subscriber.snapshot_path = lambda i: folder / f"snapshot_{i}.json"
reading = _subscriber._load_snapshot_from_disk(int(sys.argv[2]))[0]
print(locale.getencoding())
print(ascii((reading.value, reading.unit)))
"""


def test_subscriber_reads_snapshot_regardless_of_locale_encoding(
    snapshot_dir: Path,
) -> None:
    """Read in a child process whose default text encoding is not UTF-8.

    Text-mode reads such as ``open(path)`` or ``path.read_text()`` would decode
    the UTF-8 file with that encoding and fail or garble ``\u00b5`` and ``\u03a9``.
    """
    snapshot_id = _save([_reading("\u00b5V \u03a9", unit="\u03a9")])
    env = {
        **os.environ,
        "LC_ALL": "C",
        "PYTHONUTF8": "0",
        "PYTHONCOERCECLOCALE": "0",
    }

    result = subprocess.run(  # noqa: S603
        [sys.executable, "-W", "ignore", "-c", _LOAD_IN_CHILD]
        + [str(snapshot_dir), str(snapshot_id)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )

    assert result.returncode == 0, result.stderr
    child_encoding, loaded = result.stdout.splitlines()
    if child_encoding.lower().replace("-", "") == "utf8":
        pytest.skip("cannot make the default text encoding non-UTF-8 here")
    assert loaded == ascii(("\u00b5V \u03a9", "\u03a9"))
