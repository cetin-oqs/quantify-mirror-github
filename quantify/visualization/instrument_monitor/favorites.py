# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Persistent store for user-marked favorite parameters.

Favorites are keyed by a parameter's display ``full_name`` (e.g.
``"qcm0.chan0.frequency"``) and persisted as a JSON list so they survive
across instrument monitor restarts.
"""

from __future__ import annotations

import json
from pathlib import Path
import threading

from quantify.visualization.instrument_monitor.logging_setup import get_logger

logger = get_logger(__name__)


def default_favorites_path() -> Path:
    """Return the default on-disk location for the favorites file."""
    return Path.home() / ".quantify" / "instrument_monitor" / "favorites.json"


class FavoritesStore:
    """Thread-safe, persisted set of favorite parameter full names.

    The store is intended to be created once and shared across browser
    sessions. Reads and toggles happen on the Bokeh document thread, but a
    lock guards persistence so concurrent sessions cannot corrupt the file.
    """

    def __init__(self, path: Path | None = None) -> None:
        """Initialize the store and load any previously saved favorites.

        Parameters
        ----------
        path
            Optional override for the favorites JSON file. Defaults to
            :func:`default_favorites_path`. The file is only created when a
            favorite is added, so constructing a store never touches disk.

        """
        self._path = Path(path) if path is not None else default_favorites_path()
        self._lock = threading.RLock()
        self._favorites: set[str] = self._load()

    def _load(self) -> set[str]:
        try:
            if not self._path.exists():
                return set()
            with self._path.open(encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                return {str(item) for item in data}
            logger.warning(
                "Ignoring favorites file with unexpected format",
                extra={"path": str(self._path)},
            )
        except (OSError, ValueError) as e:
            # Corrupt or unreadable file: start empty rather than crash the UI.
            logger.warning(
                "Failed to load favorites; starting empty",
                extra={"path": str(self._path), "error": str(e)},
            )
        return set()

    def _save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("w", encoding="utf-8") as fh:
                json.dump(sorted(self._favorites), fh, indent=2)
        except OSError as e:
            logger.warning(
                "Failed to persist favorites",
                extra={"path": str(self._path), "error": str(e)},
            )

    def is_favorite(self, *full_names: str | None) -> bool:
        """Return ``True`` if any of the given names is marked as a favorite."""
        with self._lock:
            return any(name in self._favorites for name in full_names if name)

    def toggle(self, full_name: str) -> bool:
        """Add or remove ``full_name`` and persist. Return the new state."""
        if not full_name:
            return False
        with self._lock:
            if full_name in self._favorites:
                self._favorites.discard(full_name)
                is_fav = False
            else:
                self._favorites.add(full_name)
                is_fav = True
            self._save()
        return is_fav

    def all(self) -> set[str]:
        """Return a copy of the current set of favorite full names."""
        with self._lock:
            return set(self._favorites)
