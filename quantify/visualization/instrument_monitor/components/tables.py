# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""UI table components for the instrument monitor."""

from __future__ import annotations

import hashlib
import json
import time
from typing import TYPE_CHECKING, Any, cast

from bokeh.events import DocumentReady
from bokeh.models.callbacks import CustomJS
from bokeh.models.sources import ColumnDataSource
from bokeh.models.widgets.inputs import TextInput
from bokeh.models.widgets.markups import Div
from bokeh.models.widgets.tables import (
    DataTable,
    DateFormatter,
    HTMLTemplateFormatter,
    TableColumn,
)

from quantify.visualization.instrument_monitor.components.theme import STYLES
from quantify.visualization.instrument_monitor.favorites import FavoritesStore
from quantify.visualization.instrument_monitor.logging_setup import get_logger
from quantify.visualization.instrument_monitor.utils import (
    safe_value_and_unit_format,
    safe_value_format,
)

if TYPE_CHECKING:
    from bokeh.document import Document

    from quantify.visualization.instrument_monitor.models import Reading

logger = get_logger(__name__)

# Name of the virtual group that pins favorited parameters to the top of the table.
FAVORITES_GROUP = "★ Favorites"

# Clickable star cell. The Underscore template has access to the whole row, so it
# can read ``full_name`` (for the click bridge) and ``is_favorite`` (for state).
# Group rows render nothing.
FAVORITE_STAR_TEMPLATE = (
    "<% if (is_group) { %><% } else { %>"
    '<span data-fav-toggle data-full-name="<%- full_name %>" '
    'style="cursor:pointer; font-size:15px; line-height:1; '
    'color:<% if (value) { %>#f5a623<% } else { %>#cbd5e1<% } %>;" '
    'title="<% if (value) { %>Remove from favorites'
    '<% } else { %>Add to favorites<% } %>">'
    "<% if (value) { %>&#9733;<% } else { %>&#9734;<% } %>"
    "</span><% } %>"
)


class BaseTable:
    """Base class for data tables with common functionality."""

    def __init__(
        self, columns: list[tuple[str, str, int]], selectable: bool = False
    ) -> None:
        """Initialize base table with column configuration."""
        fields: dict[str, list[object]] = {col[0]: [] for col in columns}
        self.source = ColumnDataSource(data=fields)

        table_columns = []
        for field, title, width in columns:
            if field == "ts":
                table_columns.append(
                    TableColumn(
                        field=field,
                        title=title,
                        width=width,
                        formatter=DateFormatter(format="%Y-%m-%d %H:%M:%S"),
                    )
                )
            elif field == "value":
                table_columns.append(
                    TableColumn(
                        field=field,
                        title=title,
                        width=width,
                        formatter=HTMLTemplateFormatter(
                            template=(
                                '<div style="white-space:nowrap; overflow:hidden; '
                                'text-overflow:ellipsis; max-width:100%;">'
                                "<%- value %></div>"
                            )
                        ),
                    )
                )
            elif field == "is_favorite":
                table_columns.append(
                    TableColumn(
                        field=field,
                        title=title,
                        width=width,
                        formatter=HTMLTemplateFormatter(
                            template=FAVORITE_STAR_TEMPLATE
                        ),
                    )
                )
            else:
                table_columns.append(TableColumn(field=field, title=title, width=width))

        self.table = DataTable(
            source=self.source,
            columns=table_columns,
            sizing_mode="stretch_both",
            selectable=selectable,
            index_position=None,
            reorderable=False,
            styles=STYLES["table"],
        )
        self._last_hash: str | None = None

    def update_data(self, data: dict[str, list[object]]) -> bool:
        """Table update with minimal overhead."""
        data_hash = self._compute_data_hash(data)
        if data_hash == self._last_hash:
            return False
        # ColumnDataSource.data expects DataDictLike; cast to Any for pyright
        self.source.data = cast("Any", data)
        self._last_hash = data_hash
        return True

    def _compute_data_hash(self, data: dict[str, list[object]]) -> str:
        """Hash computation with optimized serialization."""
        try:
            stable_repr = json.dumps(
                data, sort_keys=True, default=str, separators=(",", ":")
            )
            return hashlib.sha256(stable_repr.encode()).hexdigest()
        except Exception:
            return str(hash(str(data)))


class CurrentStateTable(BaseTable):
    """Table showing current state of all parameters."""

    def __init__(self, favorites: FavoritesStore | None = None) -> None:
        """Initialize the current state table and interaction state.

        The table is grouped by instrument with expandable sections that reveal
        parameter rows. A short update interval throttles rebuilds to keep the UI
        responsive when typing in the filter.

        Parameters
        ----------
        favorites
            Shared store of favorited parameters. Defaults to a fresh
            :class:`FavoritesStore` (loading the on-disk favorites file).

        """
        columns = [
            ("is_favorite", "★", 36),
            ("display_full_name", "Name", 240),
            ("instrument", "Instrument", 120),
            ("parameter", "Parameter", 120),
            ("value", "Value", 100),
            ("unit", "Unit", 80),
            ("ts", "Timestamp", 150),
        ]
        super().__init__(columns, selectable=True)

        self.favorites = favorites or FavoritesStore()
        self._last_update = 0.0
        self._update_interval = 0.3
        self._last_readings_hash = 0
        self._readings_cache: list[Reading] = []
        # Pin the favorites group expanded by default.
        self._expanded: set[str] = {FAVORITES_GROUP}
        self._value_lookup: dict[str, str] = {}
        self._raw_value_lookup: dict[str, object] = {}
        self._show_favorites_only = False

        self._filter = ""
        self.source.selected.on_change("indices", self._on_row_selected)

        # Bridge for star-click events from JS to Python. A hidden TextInput is
        # used (rather than a standalone ColumnDataSource) because it is part of
        # the layout, so Bokeh syncs its value from the client back to the server.
        # JS writes "<seq>|<full_name>"; the leading sequence guarantees the value
        # changes even when the same parameter is toggled twice in a row.
        self.fav_signal = TextInput(value="", visible=False)

        self.empty_message: Div = Div(
            text=(
                "⏳ No data available right now.\n"
                "The table will update automatically when instrument data arrives."
            ),
            styles={
                **STYLES["empty_state"],
                "position": "absolute",
                "left": "50%",
                "top": "50%",
                "transform": "translate(-50%, -50%)",
                "pointer-events": "none",
                "z-index": "1",
                "width": "80%",
            },
            visible=True,
        )

    def get_full_value_for(self, full_name: str) -> str:
        """Return the formatted value for a parameter by its full name."""
        try:
            return str(self._value_lookup.get(full_name, ""))
        except Exception as e:
            logger.error(
                "get_full_value_for failed", extra={"error": str(e)}, exc_info=True
            )
            return ""

    def get_raw_value_for(self, full_name: str) -> object:
        """Return the raw value for a parameter by its full name."""
        return self._raw_value_lookup.get(full_name)

    def _on_row_selected(self, _attr: str, _old: object, new: list[int]) -> None:
        try:
            if not new:
                return
            data = cast("dict[str, list[object]]", self.source.data)
            idx = new[0]
            instrument_list = cast("list[object]", data.get("instrument", []))
            is_group_list = cast(
                "list[object]", data.get("is_group", [False] * len(instrument_list))
            )
            if idx < len(is_group_list) and bool(is_group_list[idx]):
                instrument_name = (
                    str(instrument_list[idx]) if idx < len(instrument_list) else ""
                )
                if instrument_name in self._expanded:
                    self._expanded.discard(instrument_name)
                else:
                    self._expanded.add(instrument_name)
                self.source.selected.indices = []
                self._last_readings_hash = 0
        except Exception as e:
            logger.warning(f"Group toggle error: {e}")

    def _is_favorite(self, reading: Reading) -> bool:
        return self.favorites.is_favorite(reading.full_name, reading.qcodes_full_name)

    def _group_row(
        self, name: str, readings: list[Reading], *, expanded: bool
    ) -> dict[str, object]:
        latest_ts = max((r.ts for r in readings if r.ts), default=None)
        arrow = "▼" if expanded else "▶"
        return {
            "display_full_name": f"{arrow} {name}",
            "full_name": name,
            "qcodes_full_name": "",
            "instrument": name,
            "parameter": "",
            "value": f"{len(readings)} parameters",
            "unit": "",
            "ts": latest_ts,
            "is_group": True,
            "is_favorite": False,
        }

    def _param_rows(self, readings: list[Reading]) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        for reading in sorted(readings, key=lambda r: r.parameter or ""):
            value_text, unit_text = safe_value_and_unit_format(
                reading.value, reading.unit
            )
            rows.append(
                {
                    "display_full_name": f"  {reading.parameter or 'unknown'}",
                    "full_name": reading.full_name,
                    "qcodes_full_name": reading.qcodes_full_name or "",
                    "instrument": reading.instrument,
                    "parameter": reading.parameter,
                    "value": value_text,
                    "unit": unit_text,
                    "ts": reading.ts,
                    "is_group": False,
                    "is_favorite": self._is_favorite(reading),
                }
            )
        return rows

    def _build_tree(self, readings: list[Reading]) -> list[dict[str, object]]:
        if not readings:
            return []

        filter_text = (self._filter or "").strip().lower()

        def matches_filter(reading: Reading) -> bool:
            if not filter_text:
                return True
            return any(
                filter_text in str(getattr(reading, field, "")).lower()
                for field in ("full_name", "instrument", "parameter", "value")
            )

        if self._show_favorites_only:
            readings = [r for r in readings if self._is_favorite(r)]
            if not readings:
                return []

        rows: list[dict[str, object]] = []

        # Pinned "★ Favorites" group at the top. Skipped in favorites-only mode,
        # where every instrument group already contains only favorites.
        if not self._show_favorites_only:
            fav_readings = [
                r for r in readings if self._is_favorite(r) and matches_filter(r)
            ]
            if fav_readings:
                fav_expanded = (FAVORITES_GROUP in self._expanded) or bool(filter_text)
                rows.append(
                    self._group_row(
                        FAVORITES_GROUP, fav_readings, expanded=fav_expanded
                    )
                )
                if fav_expanded:
                    rows.extend(self._param_rows(fav_readings))

        by_instrument: dict[str, list[Reading]] = {}
        for r in readings:
            by_instrument.setdefault(r.instrument or "unknown", []).append(r)

        for instrument_name in sorted(by_instrument.keys()):
            instrument_readings = by_instrument[instrument_name]
            if filter_text:
                instrument_readings = [
                    r for r in instrument_readings if matches_filter(r)
                ]
                if not instrument_readings:
                    continue

            is_expanded = (
                (instrument_name in self._expanded)
                or bool(filter_text)
                or self._show_favorites_only
            )
            rows.append(
                self._group_row(
                    instrument_name, instrument_readings, expanded=is_expanded
                )
            )
            if is_expanded:
                rows.extend(self._param_rows(instrument_readings))
        return rows

    def _format_value(self, value: object) -> str:
        return safe_value_format(value)

    def set_filter(self, value: str) -> None:
        """Set the current filter text and force a view refresh."""
        self._filter = value or ""
        self._last_readings_hash = 0
        try:
            self._rebuild_view_from_readings(self._readings_cache)
        except Exception as e:
            logger.error(
                "Error applying filter", extra={"error": str(e)}, exc_info=True
            )

    def set_show_favorites_only(self, value: bool) -> None:
        """Toggle showing only favorited parameters and force a view refresh."""
        self._show_favorites_only = bool(value)
        self._last_readings_hash = 0
        try:
            self._rebuild_view_from_readings(self._readings_cache)
        except Exception as e:
            logger.error(
                "Error toggling favorites-only view",
                extra={"error": str(e)},
                exc_info=True,
            )

    def bind_js(self, doc: Document) -> None:
        """Attach a client-side delegated handler for star-cell clicks.

        Clicking a star writes ``"<seq>|<full_name>"`` into the hidden
        ``fav_signal`` TextInput, which the Python handler observes to toggle the
        favorites store.
        """
        fav_toggle_js = CustomJS(
            args=dict(fav_signal=self.fav_signal),
            code="""
            if (window.__insmonFavToggleBound) { return; }
            window.__insmonFavToggleBound = true;

            const emit = function(fullName) {
              const name = String(fullName || '');
              if (!name) return;
              // Prefix with an incrementing sequence so toggling the same
              // parameter twice still registers as a value change.
              window.__insmonFavSeq = (window.__insmonFavSeq || 0) + 1;
              fav_signal.value = window.__insmonFavSeq + '|' + name;
            };

            // The DataTable renders inside a shadow root, so the click event is
            // retargeted when observed from document. Walk the composed path
            // (which includes shadow-DOM nodes) to find the clicked star.
            const findStar = (event) => {
              if (typeof event.composedPath === 'function') {
                for (const entry of event.composedPath()) {
                  if (!entry || typeof entry.getAttribute !== 'function') continue;
                  if (!entry.hasAttribute('data-fav-toggle')) continue;
                  const fullName = entry.getAttribute('data-full-name');
                  if (fullName) return entry;
                }
              }
              const target = event.target;
              if (target && typeof target.closest === 'function') {
                return target.closest('[data-fav-toggle][data-full-name]');
              }
              return null;
            };

            document.addEventListener('click', (event) => {
              const star = findStar(event);
              if (!star) return;
              emit(star.getAttribute('data-full-name'));
              // Prevent the click from also changing the table row selection.
              event.stopPropagation();
            }, true);
            """,
        )
        try:
            doc.js_on_event(DocumentReady, fav_toggle_js)
        except Exception:
            logger.warning("Failed to bind favorite toggle JS", exc_info=True)

    def bind_python_toggle_handler(self) -> None:
        """Attach the Python-side handler for JS-originated star clicks."""
        try:
            self.fav_signal.on_change("value", self._on_fav_event)
        except Exception:
            logger.warning("Failed to attach favorite toggle handler", exc_info=True)

    def _on_fav_event(self, _attr: str, _old: object, new: object) -> None:
        try:
            # Payload is "<seq>|<full_name>"; split once so names may contain "|".
            _, sep, full_name = str(new or "").partition("|")
            if not sep or not full_name:
                return
            self.favorites.toggle(full_name)
            # Force a rebuild so the star and the pinned group reflect the change.
            self._last_readings_hash = 0
            self._rebuild_view_from_readings(self._readings_cache)
        except Exception as e:
            logger.warning("Favorite toggle handler failed: %s", str(e), exc_info=True)

    def _hash_readings(self, readings: list[Reading]) -> int:
        try:
            if not readings:
                return 0
            values_hash = hash(
                tuple(
                    (r.full_name, str(r.value), r.ts.isoformat() if r.ts else None)
                    for r in sorted(readings, key=lambda x: x.full_name or "")
                )
            )
            return values_hash
        except Exception:
            return len(readings)

    def update_readings(self, readings: list[Reading]) -> None:
        """Update the table rows from a list of ``Reading`` instances.

        This method is throttled by a short interval to maintain UI
        responsiveness when the user is interacting with the page.
        """
        self._readings_cache = list(readings)
        now = time.time()
        if now - self._last_update < self._update_interval:
            return
        self._last_update = now
        try:
            self._rebuild_view_from_readings(readings)
        except Exception as e:
            logger.error(
                "Error updating readings", extra={"error": str(e)}, exc_info=True
            )

    def _rebuild_view_from_readings(self, readings: list[Reading]) -> None:
        current_hash = self._hash_readings(readings)
        if current_hash == self._last_readings_hash:
            return
        self._last_readings_hash = current_hash
        self._last_update = time.time()
        rows = self._build_tree(readings)
        data = self._rows_to_cds_data(rows)
        try:
            value_lookup: dict[str, str] = {}
            raw_lookup: dict[str, object] = {}
            for reading in readings:
                for key in self._reading_keys(reading):
                    value_lookup[key] = self._format_value(reading.value)
                    raw_lookup[key] = reading.value
            self._value_lookup = value_lookup
            self._raw_value_lookup = raw_lookup
        except Exception:
            self._value_lookup = {}
            self._raw_value_lookup = {}
        try:
            filter_text = (self._filter or "").strip()
            if not readings:
                self.empty_message.text = (
                    "⏳ No data available right now.\n"
                    "The table will update automatically when instrument data arrives."
                )
                self.empty_message.visible = True
            elif not rows and filter_text:
                self.empty_message.text = (
                    "🔎 No results match your filter.\n"
                    "Clear or adjust the filter to see parameters."
                )
                self.empty_message.visible = True
            else:
                self.empty_message.visible = False
        except Exception as e:
            logger.debug(
                "Failed to update empty-state message",
                extra={"error": str(e)},
            )
        self.update_data(data)

    def _rows_to_cds_data(
        self, rows: list[dict[str, object]]
    ) -> dict[str, list[object]]:
        """Convert row dicts to ``ColumnDataSource`` compatible dict of lists."""
        fields = (
            "is_favorite",
            "display_full_name",
            "full_name",
            "qcodes_full_name",
            "instrument",
            "parameter",
            "value",
            "unit",
            "ts",
            "is_group",
        )
        defaults: dict[str, object] = {
            "ts": None,
            "is_favorite": False,
            "is_group": False,
        }
        return {
            field: [row.get(field, defaults.get(field, "")) for row in rows]
            for field in fields
        }

    @staticmethod
    def _reading_keys(reading: Reading) -> tuple[str, ...]:
        keys: list[str] = []
        if reading.full_name:
            keys.append(reading.full_name)
        if reading.qcodes_full_name and reading.qcodes_full_name not in keys:
            keys.append(reading.qcodes_full_name)
        return tuple(keys)
