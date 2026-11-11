"""Shared fixtures for tests of quantify.visualization.instrument_monitor."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from quantify.visualization.instrument_monitor import favorites

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def isolated_favorites_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep tests off the real ``~/.quantify/instrument_monitor/favorites.json``."""
    path = tmp_path / "favorites.json"
    monkeypatch.setattr(favorites, "default_favorites_path", lambda: path)
    return path
