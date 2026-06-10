# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for the favorites store."""

from __future__ import annotations

import json
from pathlib import Path

from quantify.visualization.instrument_monitor.favorites import FavoritesStore


def test_starts_empty_when_file_absent(tmp_path: Path) -> None:
    store = FavoritesStore(path=tmp_path / "favorites.json")
    assert store.all() == set()
    # Constructing a store must not create the file until something is saved.
    assert not (tmp_path / "favorites.json").exists()


def test_toggle_adds_then_removes_and_persists(tmp_path: Path) -> None:
    path = tmp_path / "favorites.json"
    store = FavoritesStore(path=path)

    assert store.toggle("qcm0.chan0.frequency") is True
    assert store.is_favorite("qcm0.chan0.frequency") is True
    assert path.exists()
    assert json.loads(path.read_text()) == ["qcm0.chan0.frequency"]

    assert store.toggle("qcm0.chan0.frequency") is False
    assert store.is_favorite("qcm0.chan0.frequency") is False
    assert json.loads(path.read_text()) == []


def test_favorites_persist_across_instances(tmp_path: Path) -> None:
    path = tmp_path / "favorites.json"
    FavoritesStore(path=path).toggle("dac.voltage")

    reloaded = FavoritesStore(path=path)
    assert reloaded.is_favorite("dac.voltage") is True


def test_is_favorite_matches_any_provided_name(tmp_path: Path) -> None:
    store = FavoritesStore(path=tmp_path / "favorites.json")
    store.toggle("qcm0_chan0_frequency")

    # Matches when either the UI or the qcodes name is favorited.
    assert store.is_favorite("qcm0.chan0.frequency", "qcm0_chan0_frequency") is True
    assert store.is_favorite("qcm0.chan0.frequency", None) is False
    assert store.is_favorite() is False


def test_corrupt_file_starts_empty(tmp_path: Path) -> None:
    path = tmp_path / "favorites.json"
    path.write_text("{ this is not valid json")

    store = FavoritesStore(path=path)
    assert store.all() == set()
    # The store should still be usable after recovering from a corrupt file.
    store.toggle("a.b")
    assert json.loads(path.read_text()) == ["a.b"]


def test_unexpected_json_shape_starts_empty(tmp_path: Path) -> None:
    path = tmp_path / "favorites.json"
    path.write_text(json.dumps({"not": "a list"}))

    store = FavoritesStore(path=path)
    assert store.all() == set()


def test_empty_full_name_toggle_is_noop(tmp_path: Path) -> None:
    store = FavoritesStore(path=tmp_path / "favorites.json")
    assert store.toggle("") is False
    assert store.all() == set()
