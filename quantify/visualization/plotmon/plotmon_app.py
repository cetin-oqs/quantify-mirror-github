# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
plotmon_app module: Bokeh application handler for Plotmon,
managing the served document and its data sources.
"""

from collections.abc import Callable, Sequence
import datetime
from functools import partial
import logging
from typing import TYPE_CHECKING, Any

from bokeh.application.application import SessionContext
from bokeh.application.handlers.handler import Handler
from bokeh.document import Document
from bokeh.events import MenuItemClick
from bokeh.models.callbacks import CustomJS
from bokeh.models.layouts import FlexBox
from bokeh.models.sources import ColumnDataSource
from bokeh.models.widgets.markups import Div, PreText
from bokeh.server.callbacks import (
    NextTickCallback,
    PeriodicCallback,
    SessionCallback,
    TimeoutCallback,
)
from typing_extensions import override

from quantify.visualization.plotmon.caching.base_cache import BaseCache
from quantify.visualization.plotmon.caching.experiment_store import ExperimentStore
from quantify.visualization.plotmon.services import graph_builder
from quantify.visualization.plotmon.services.plot_updater import PlotUpdater
from quantify.visualization.plotmon.utils.commands import CommandType, ExperimentState
from quantify.visualization.plotmon.utils.communication import PlotmonConfig
from quantify.visualization.plotmon.utils.tuid_data import TuidData

if TYPE_CHECKING:
    from bokeh.core.types import ID

_logger = logging.getLogger(__name__)


def _notice(message: str) -> Div:
    """Return a full-width Plot monitor notice that shows ``message``."""
    return Div(
        text=f"""
            <h1>Plot monitor</h1>
            <p>{message}</p>
            """,
        sizing_mode="stretch_width",
        styles={
            "text-align": "center",
            "margin-top": "20px",
            "background-color": "#f5f3e8",
            "padding": "20px",
            "border": "2px solid #d5d5d5",
            "border-radius": "12px",
            "box-shadow": "6px 6px 8px rgba(0, 0, 0, 0.1)",
        },
    )


class PlotmonApp(Handler):
    """
    Bokeh application handler for Plotmon.

    Serves one browser session at a time. The handler owns the data sources and
    the layout of the current document. When a new session opens (a new tab or a
    page reload), ``modify_document`` builds them again for the new document from
    the cache and clears the previous one, so opening a second tab takes the plots
    over from the first. Live data is queued on a ``PlotUpdater`` and applied in
    the Bokeh event loop by ``check_for_update``.
    """

    UPDATE_RATE_MS: int = 1000 // 4

    def __init__(
        self,
        cache: BaseCache,
        data_source_name: str = "default_source",
    ) -> None:
        """
        Initialize the PlotmonApp with a cache and data source name.

        Parameters.
        ----------
        cache : BaseCache
            The cache instance to use for storing experiment data.
        data_source_name : str
            The name of the data source (default is "default_source").

        """
        super().__init__()
        self.config: PlotmonConfig | None = None
        self.cache = cache
        self.store = ExperimentStore(cache, data_source_name)
        self._updater = PlotUpdater(self.store)
        self._tuid_data = TuidData(tuids=set(), active_tuid="", selected_tuid={-1: ""})
        self._update_callback = None
        self.titles: dict[int, str] = {}
        self.current_index: int = -1
        self._rerender_callback: SessionCallback | None = None
        self._sources: dict[str, ColumnDataSource] = {}
        self._layout: FlexBox | None = None
        self._session_id: ID | int | None = None
        self._doc: Document | None = None

    @property
    def data_source_name(self) -> str:
        return self.store.data_source_name

    @data_source_name.setter
    def data_source_name(self, value: str) -> None:
        self.store.data_source_name = value

    def modify_document(self, doc: Document) -> None:
        """
        Set up a newly opened Bokeh document.

        Called by Bokeh for every new session. If another document was served
        before, its callbacks are removed and it is cleared on its next tick, and
        the layout and sources are built again for ``doc``.

        Parameters
        ----------
        doc : Document
            The Bokeh document to modify.

        """
        if self._doc is not None:
            # Models belong to one document, and the old one may only change
            # under its own session lock: clear it on its next tick and build
            # new models for ``doc``.
            old = self._doc
            if old.session_context is not None:
                for cb in list(old.session_callbacks):
                    if isinstance(cb, PeriodicCallback):
                        old.remove_periodic_callback(cb)
                    elif isinstance(cb, NextTickCallback):
                        old.remove_next_tick_callback(cb)
                    elif isinstance(cb, TimeoutCallback):
                        old.remove_timeout_callback(cb)

                def show_moved_notice(doc: Document) -> None:
                    doc.clear()
                    doc.add_root(
                        _notice(
                            "This tab is no longer active."
                            " Please reload to view experiment data."
                        )
                    )

                old.add_next_tick_callback(partial(show_moved_notice, old))
            if self._session_id is not None:
                self._tuid_data.selected_tuid.pop(self._session_id, None)
            self._layout, self._sources, self._rerender_callback = None, {}, None
            # The new sources load the cache, which already holds the queued data.
            self._updater.clear_queue()
        context = doc.session_context
        # Bokeh's server always gives a context. Only tests pass a document without.
        self._doc, self._session_id = doc, context.id if context else id(doc)

        reload_holder = PreText(
            text=" ", css_classes=["hidden"], name="reload_holder", visible=False
        )
        reload_holder.width = 0
        reload_holder.height = 0
        callback = CustomJS(code="window.location.reload();")
        reload_holder.js_on_change("text", callback)
        self._doc.add_root(reload_holder)
        self._doc.add_periodic_callback(self.check_for_update, self.UPDATE_RATE_MS)
        if self.config is None:
            config = self.store.get_config()
            if config is None:
                logging.info(
                    "No configuration found for data source '%s'."
                    " Exiting document modification.",
                    self.data_source_name,
                )

                doc.add_root(
                    _notice(
                        "No experiment has been executed yet."
                        " Run an experiment to view live data."
                    )
                )
                return
            self.config = config
        self._check_for_sources()
        self._tuid_data.selected_tuid[self._session_id] = (
            self._tuid_data.selected_tuid.get(-1, "")
        )
        # Fill the sources from the cache, then build or attach the layout.
        self.initialize_sources_from_cache(self._sources)
        logging.info(
            "Document modified for session %s",
            self._session_id,
        )
        self.serve(doc, self._sources, self._layout)

    def enqueue_data(self, plot_name: str, tuid: str, data: dict[str, list]) -> None:
        """
        Enqueue new data for a specific plot to be processed in the Bokeh event loop.

        Parameters
        ----------
        plot_name : str
            The name of the plot to update.
        tuid : str
            The TUID associated with the plot.
        data : dict[str, list]
            The new data to append to the plot.

        """
        # Without a document nothing drains the queue. The next session loads
        # this data from the cache, which process_message wrote first.
        if self._doc is None:
            return
        self._updater.enqueue(plot_name, tuid, data)

    def serve(
        self,
        doc: Document,
        sources: dict[str, ColumnDataSource],
        layout: FlexBox | None,
        opts: dict[str, bool] | None = None,
    ) -> None:
        """Build the layout, or update the existing one, for the current document.

        Parameters
        ----------
        doc : Document
            The current document.
        sources : dict[str, ColumnDataSource]
            The data sources to be used in the document.
        layout : FlexBox | None
            The existing layout to update, or None to create a new one.
        opts : dict[str, bool] | None
            Which parts of the page to rebuild, passed to ``build_layout``.
        """
        if not self.config:
            logging.info(
                "No configuration found for data source '%s'."
                " Exiting document serving.",
                self.data_source_name,
            )
            return
        assert self._doc is not None
        assert self._session_id is not None
        self._tuid_data.session_id = self._session_id
        new_layout = graph_builder.build_layout(
            self.config,
            sources,
            self._tuid_data,
            self.store.all_meta(),
            self._on_select,
            self._on_history_select,
            self.titles,
            self._doc,
            layout,
            opts,
        )
        if layout is None:
            self._layout = new_layout
            doc.add_root(new_layout)
            doc.title = self.config.title

            logging.info("Document root replaced")
        else:
            logging.info("Document layout updated")

    def _reset_state(self) -> None:
        """Reset the internal state of the handler, clearing TUIDs and data sources."""
        self._tuid_data = TuidData(tuids=set(), active_tuid="", selected_tuid={-1: ""})
        self._sources = {}
        self._layout = None
        logging.info("PlotmonApp state has been reset.")

    def initialize_sources_from_cache(
        self, sources: dict[str, ColumnDataSource]
    ) -> None:
        """Initialize data sources from cached data if available."""
        self._updater.load_from_cache(self.config, sources, self._tuid_data.tuids)

    def check_for_update(self) -> None:
        """
        Check the data queue for new data and update plots accordingly.
        This method is called periodically in the Bokeh event loop.
        """
        doc = self._doc
        assert doc is not None
        assert self._session_id is not None
        sources = self._sources
        self._updater.drain(
            self.config,
            schedule=lambda fn: self._safe_callback(doc, fn),
            update=self._update_plots,
            reload=lambda s=sources: self.initialize_sources_from_cache(s),
        )

    def start_experiment(self, tuid: str, timestamp: str) -> None:
        """
        Start tracking a new experiment by its TUID and create associated data sources.

        Parameters
        ----------
        tuid : str
            The TUID of the experiment to start.
        timestamp : str
            The timestamp when the experiment started.

        """
        if not self.config:
            logging.info("No graph configurations available. Cannot start experiment.")
            return
        self._tuid_data.tuids.add(tuid)
        self._tuid_data.active_tuid = tuid
        self._tuid_data.selected_tuid = {}
        self._ensure_sources(tuid)

        self._updater.mark_started(tuid)
        self.store.record_start(tuid, timestamp)
        logging.info("New experiment started with TUID: %s", tuid)
        self._re_render()

    def end_experiment(self, tuid: str, timestamp: str) -> None:
        """Mark an experiment as finished and select it in the table."""

        self._tuid_data.selected_tuid[-1] = tuid
        self._tuid_data.active_tuid = ""

        self.store.set_end_date(tuid, timestamp)
        # Display the ended experiment as selected
        if self._session_id is None:
            return
        self._tuid_data.selected_tuid[self._session_id] = tuid
        # Don't re-render the plots for performance, only the table the selector
        self._re_render(opts={"rows": False})
        logging.info("Experiment ended with TUID: %s", tuid)

    #### PRIVATE METHODS ####

    def _change_graph_config(self, config: PlotmonConfig) -> None:
        """Change the graph configuration, reset internal state and reload the page."""
        self._reset_state()
        self.config = config
        self._check_for_sources()

        # A destroyed session has no context, and its document must not change.
        if self._doc is None or self._doc.session_context is None:
            return
        reload_holder = self._doc.select_one({"name": "reload_holder"})
        logging.info("Reloading the page due to graph config change.")
        if isinstance(reload_holder, PreText):
            self._doc.add_next_tick_callback(
                partial(reload_holder.update, text="Refresh Me")
            )

    def _re_render(self, opts: dict[str, bool] | None = None) -> None:
        """Schedule a layout update on the current document, unless one is pending."""
        doc, sources, layout = self._doc, self._sources, self._layout
        if doc is None or doc.session_context is None or layout is None:
            return
        # The handle leaves the document's callbacks when its tick starts. The tick
        # must not clear it: the data thread stores the handle after this call to
        # Bokeh returns, and the Bokeh loop may have run the tick by then.
        if self._rerender_callback in doc.session_callbacks:
            logging.info("Re-render already scheduled.")
            return
        logging.info("Re-rendering layout")
        self._rerender_callback = self._safe_callback(
            doc, lambda: self.serve(doc, sources, layout, opts)
        )

    def _update_plots(
        self,
        plot_name: str,
        data: dict[str, Sequence[Any]],
        tuid: str,
    ) -> None:
        """
        Append new data to the source of a plot in the current document.

        Parameters
        ----------
        plot_name : str
            The name of the plot to update.
        data : dict[str, list]
            The new data to append to the plot.
        tuid : str
            The TUID associated with the plot.

        """
        self._updater.apply(self.config, self._sources, plot_name, data, tuid)

    @override
    async def on_session_destroyed(self, session_context: SessionContext) -> None:
        """
        Callback when a session is destroyed.

        Forgets the document only if it is the one currently served. A previous
        session that was already handed over is destroyed later and is ignored.

        Parameters
        ----------
        session_context : SessionContext
            The session context that was destroyed.

        """
        await super().on_session_destroyed(session_context)
        logging.info("Session %s destroyed", session_context.id)
        if session_context.id == self._session_id:
            self._doc = None
            self._session_id = None
            self._layout = None
            self._sources = {}
            self._rerender_callback = None
            # Nothing drains the queue without a document; the next session loads
            # everything it holds from the cache.
            self._updater.clear_queue()

    def _on_select(self, selected_tuids: set[str]) -> None:
        """
        Callback for when TUIDs are selected in the DataTable.
        Schedules a layout update that shows the newly selected TUID.
        """
        assert self._doc is not None
        assert self._session_id is not None
        if (
            set(self._tuid_data.selected_tuid.get(self._session_id, ""))
            == selected_tuids
        ):
            return  # No change in selection
        for tuid in selected_tuids:
            if tuid != self._tuid_data.selected_tuid[self._session_id]:
                self._tuid_data.selected_tuid[self._session_id] = tuid
                break

        logging.info(
            "TUID selection changed to %s in session %s",
            self._tuid_data.selected_tuid[self._session_id],
            self._session_id,
        )
        self._re_render()

    def get_current_timestamp(self) -> str:
        """Get the current timestamp in ISO format."""
        now = datetime.datetime.now(datetime.UTC)
        # Format: YYYY-MM-DD_HH-MM-SS.mmm_UTC
        return now.strftime("%Y-%m-%d_%H-%M-%S") + f".{now.microsecond // 1000:03d}"

    def add_event_next_tick(
        self, event: CommandType, data: str | PlotmonConfig
    ) -> None:
        """Add an event to be processed in the next tick of the Bokeh event loop."""
        self._process_event(event, data)

    def _process_event(self, event: CommandType, data: str | PlotmonConfig) -> None:
        """
        Process an event. Currently supports 'start_experiment' and 'end_experiment'.

        Parameters
        ----------
        event : CommandType
            The type of event to process.
        data : Any
            The data associated with the event.

        """
        timestamp = self.get_current_timestamp()
        logging.info("Processing event %s at %s", event, timestamp)
        if event == CommandType.START and isinstance(data, str):
            self.start_experiment(data, timestamp)
        elif event == CommandType.STOP and isinstance(data, str):
            self.end_experiment(data, timestamp)
        elif event == CommandType.GRAPH_CONFIG:
            if isinstance(data, PlotmonConfig):
                self._change_graph_config(data)
            else:
                logging.info(
                    "Invalid type for GRAPH_CONFIG %s"
                    " given PlotmonConfig type expected",
                    type(data),
                )
        else:
            logging.info("Unknown event %s received.", event)

    def _check_for_sources(self) -> None:
        """Retrieve tuids from cache and ensure that they have sources created."""
        experiment_state = self.store.experiments()
        for now, (tuid, status) in experiment_state.items():
            logging.info("Processing TUID %s with status %s", tuid, status)
            if tuid not in self._tuid_data.tuids:
                logging.info(
                    "New TUID detected, that hasnt been initialized from cache: %s",
                    tuid,
                )
            self._tuid_data.tuids.add(tuid)
            if status == ExperimentState.STARTED:
                self._tuid_data.active_tuid = tuid
                self._tuid_data.selected_tuid[-1] = tuid
                self.store.set_start_date(tuid, now)

            if status == ExperimentState.FINISHED:
                self.store.set_end_date(tuid, now, overwrite=False)
                if self._tuid_data.active_tuid == tuid:
                    self._tuid_data.active_tuid = ""

            self._ensure_sources(tuid)

    def _ensure_sources(self, tuid: str) -> None:
        """Create the sources for ``tuid`` that do not exist yet.

        Existing sources are kept, so the ones on screen are never replaced.
        """
        if not self.config:
            return
        for name, src in graph_builder.create_sources(
            self.config.graph_configs, tuid
        ).items():
            self._sources.setdefault(name, src)

    def _safe_callback(self, doc: Document, fn: Callable) -> SessionCallback:
        """
        Schedule ``fn`` on the next tick of ``doc`` and return the callback handle.

        Parameters
        ----------
        doc : Document
            The Bokeh document to modify.
        fn : Callable
            The callback to run in the next tick, if ``doc`` is still served.

        """

        def run_if_served() -> None:
            """Bokeh still runs a removed tick that already waits for its lock."""
            if doc is self._doc:
                fn()

        return doc.add_next_tick_callback(run_if_served)

    def _on_history_select(self, event: MenuItemClick) -> None:
        """
        Callback for when a history item is selected from the dropdown menu.
        Loads that history entry from the cache, resets state and reloads the page.
        """
        if not event.item:
            return
        assert self._doc is not None
        index = int(event.item)
        self.cache.save(index=self.current_index)
        self.cache.load(index=index)
        self.current_index = index
        config = self.store.get_config()
        if config is None:
            raise ValueError(f"No configuration cached for history entry {index}.")
        self.config = config
        self._reset_state()
        reload_holder = self._doc.select_one({"name": "reload_holder"})
        logging.info("Reloading the page due to history selection.")
        if isinstance(reload_holder, PreText):
            self._doc.add_next_tick_callback(
                partial(reload_holder.update, text="Refresh Me")
            )
