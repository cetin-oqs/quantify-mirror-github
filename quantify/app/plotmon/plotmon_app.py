"""
plotmon_app module: Bokeh application handler for Plotmon, managing documents and data sources.
"""


import queue
from collections.abc import Sequence
from functools import partial
from typing import Any, Tuple

from bokeh.application.application import SessionContext
from bokeh.application.handlers.handler import Handler
from bokeh.core.types import ID
from bokeh.document import Document
from bokeh.models import Column, ColumnDataSource

from quantify.app.plotmon.services.plotmon_service import PlotmonConfig, PlotmonServices
from quantify.app.plotmon.services.session_manager import SessionManager


class PlotmonApp(Handler):
    """
    Bokeh application handler for Plotmon.
    Manages multiple documents and their data sources, ensuring thread-safe updates.
    """

    UPDATE_RATE_MS: int = 1000//60 # Update image 60 times per second

    def __init__(
        self,
        config: PlotmonConfig,
        services: PlotmonServices,
    ):
        super().__init__()
        self.config = config
        self.services = services
        self.session_manager = SessionManager()
        self.data_queue = queue.Queue()
        self._tuids = set()
        self._active_tuids = set()
        self._selected_tuids: dict[ID|int, set[str]] = {}

        base_sources = self.services.graph_builder.create_sources(self.config.graph_configs)
        for name, source in base_sources.items():
            self.session_manager.add_base_source(name, source)

    def modify_document(self, doc: Document) -> None:
        """Modify the given Bokeh document to set up the application layout and callbacks.

        Parameters
        ----------
        doc : Document
            The Bokeh document to modify.

        """
        doc, sources, layout = self.session_manager.get_doc_and_sources(doc)
        # Set up the document with layout and callbacks using the sources for this session.
        self.serve(doc, sources, layout)

    def enqueue_data(self, plot_name: str, tuid:str, data: dict[str, list]):
        """Enqueue new data for a specific plot to be processed in the Bokeh event loop."""
        self.data_queue.put((plot_name, tuid, data))

    def serve(self, doc: Document, sources: dict[str, ColumnDataSource], layout: None|Column
              ) -> None:
        """Set up the Bokeh document with the application layout and periodic callbacks.

        Parameters
        ----------
        doc : Document
            The Bokeh document to modify.
        sources : dict[str, ColumnDataSource]
            The data sources to be used in the document.

        """
        self.initialize_sources_from_cache(sources)
        new_layout = self.services.graph_builder.build_layout(
            self.config.graph_configs,
            sources,
            self._tuids,
            self._active_tuids,
            self._selected_tuids.get(self.session_manager.get_current_session_id(doc), set()),
            partial(self._on_select, doc=doc)
        )

        if layout is None:
            self.session_manager.set_layout(doc, new_layout)
            doc.add_root(new_layout)
            doc.add_periodic_callback(self.check_for_update, PlotmonApp.UPDATE_RATE_MS)
            doc.title = self.config.title
        else:
            # Update children for seamless transition
            layout.children = new_layout.children

    def initialize_sources_from_cache(self, sources: dict[str, ColumnDataSource]):
        """
        Initialize data sources from cached data if available.
        """
        for plot_name in self._get_plot_names():
            for tuid in self._tuids:
                cache_key = self._make_cache_key(plot_name, tuid)
                cached_data = self.services.cache.get(cache_key) or {}

                # Flatten cached_data: assumes cached_data is {index: {k: v, ...}, ...}
                data = {}
                for value in reversed(cached_data.values()):
                    for k, v in value.items():
                        data.setdefault(k, []).append(v)

                source, source_name = self._get_source(sources, plot_name, tuid)
                if cached_data and source and source_name:
                    source.data = data

    def check_for_update(self) -> None:
        """
        Check the data queue for new data and update plots accordingly.
        This method is called periodically in the Bokeh event loop.
        """
        while not self.data_queue.empty():
            plot_name, tuid, data = self.data_queue.get()
            # Schedule plot updates for each document/session using Bokeh's
            # next_tick_callback for thread safety.
            for identifier, doc in self.session_manager.all_sessions():
                doc.add_next_tick_callback(
                    lambda pn=plot_name, d=data, i=identifier, t=tuid: self._update_plots(pn, d, i, t)
                )
    def start_experiment(self, tuid: str) -> None:
        """
        Start tracking a new experiment by its TUID and create associated data sources.
        """
        self._tuids.add(tuid)
        self._active_tuids.add(tuid)
        tuid_sources = self.services.graph_builder.create_sources(self.config.graph_configs, tuid)
        self.session_manager.update_sources(tuid_sources)
        self._re_render()

    def end_experiment(self, tuid: str) -> None:
        """
        Mark an experiment as finished by removing it from the active TUIDs set.
        """
        self._active_tuids.discard(tuid)
        self._re_render()

    def _re_render(self) -> None:
        for identifier, doc in self.session_manager.all_sessions():
            sources = self.session_manager.get_sources(identifier)
            layout = self.session_manager.get_layout(doc)
            doc.add_next_tick_callback(lambda d=doc, s=sources, l=layout: self.serve(d, s, l))


    def _update_plots(
        self, plot_name: str, data: dict[str, Sequence[Any]], identifier: int | ID, tuid: str
    ):
        """
        Update the plots with new data and save the updated data to cache.

        Parameters
        ----------
        plot_name : str
            The name of the plot to update.
        data : dict[str, list]
            The new data to append to the plot.
        id : int | ID
            The identifier for the document/session.

        """
        # get the plot source by name and append the new data, then save the data to cache
        source, _ = self._get_source(
            self.session_manager.get_sources(identifier), plot_name, tuid
        )
        # Use Bokeh's stream method to efficiently append new data to the plot's data source.
        if source:
            source.stream(data, rollover=None)
        else:
            raise ValueError(
                f"Wanted to Update plot {plot_name}, but was not found in sources."
            )

    async def on_session_destroyed(self, session_context: SessionContext) -> None:
        # Delete doc and sources associated with the destroyed session
        session_id = session_context.id if session_context else None
        self.session_manager.delete_session(session_id)

    #### PRIVATE METHODS ####

    def _get_plot_names(self) -> list[str]:
        """
        Retrieve all plot names from the graph configurations."""
        return [
            config.get("plot_name", "")
            for row_config in self.config.graph_configs
            for config in row_config
            if config.get("plot_name")
        ]

    def _get_source(
        self, sources: dict[str, ColumnDataSource], plot_name: str, tuid: str
    ) -> Tuple[ColumnDataSource | None, str | None]:
        """
        Retrieve the data source and its name associated with a given plot name.

        Parameters
        ----------
        sources : dict[str, ColumnDataSource]
            The dictionary of available data sources.
        plot_name : str
            The name of the plot to look up.

        Returns
        -------
        Tuple[ColumnDataSource | None, str | None]
            A tuple containing the data source and its name, or (None, None) if not found.

        """
        source_name = self._make_source_name(tuid, plot_name)
        if not source_name:
            raise ValueError(
                f"Wanted to Update plot {plot_name} in experiment {tuid}, but is not a valid source key."
            )
        return sources.get(source_name), source_name

    def _make_cache_key(self, plot_name: str, tuid: str) -> str:
        """
        Helper to construct a cache key for a given plot name.
        """
        return f"{self.config.data_source_name}_{tuid}_{plot_name}"

    def _make_source_name(self, tuid: str, plot_name: str) -> str:
        """
        Helper to construct a source name for a given TUID and plot name.
        """
        return f"{tuid}_{plot_name}"

    def _on_select(self, selected_tuids: set[str], doc: Document):
        """
        Callback for when TUIDs are selected in the DataTable.
        Only updates the plot for the current session/document.
        """
        session_id = self.session_manager.get_current_session_id(doc)
        prev_selected = self._selected_tuids.get(session_id, set())
        # Union minus intersection: select tuids that are in either set but not both
        new_selected = set(selected_tuids)
        toggled = (prev_selected | new_selected) - (prev_selected & new_selected)
        self._selected_tuids[session_id] = toggled
        sources = self.session_manager.get_sources(session_id)
        layout = self.session_manager.get_layout(doc)
        doc.add_next_tick_callback(lambda d=doc, s=sources, l=layout: self.serve(d, s, l))
