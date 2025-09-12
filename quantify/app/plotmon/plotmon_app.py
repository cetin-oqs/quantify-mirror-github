"""
plotmon_app module: Bokeh application handler for Plotmon, managing documents and data sources.
"""


import queue
from typing import Any, Sequence, Tuple
from bokeh.application.application import SessionContext
from bokeh.document import Document
from bokeh.models import ColumnDataSource
from bokeh.application.handlers.handler import Handler
from bokeh.core.types import ID

from quantify.app.plotmon.services.session_manager import SessionManager
from quantify.app.plotmon.services.plotmon_service import PlotmonConfig, PlotmonServices


class PlotmonApp(Handler):
    """
    Bokeh application handler for Plotmon.
    Manages multiple documents and their data sources, ensuring thread-safe updates.
    """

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
        self._tuids = set()  # Track all tuids
        self._active_tuids = set()  # Track finished tuids

    def modify_document(self, doc: Document) -> None:
        """Modify the given Bokeh document to set up the application layout and callbacks.
        Parameters
        ----------
        doc : Document
            The Bokeh document to modify.
        """
        doc, sources = self.session_manager.get_doc_and_sources(doc)
        # Set up the document with layout and callbacks using the sources for this session.
        self.serve(doc, sources)

    def enqueue_data(self, plot_name: str, data: dict[str, list]):
        """Enqueue new data for a specific plot to be processed in the Bokeh event loop."""
        self.data_queue.put((plot_name, data))

    def serve(self, doc: Document, sources: dict[str, ColumnDataSource]) -> None:
        """Set up the Bokeh document with the application layout and periodic callbacks.
        Parameters
        ----------
        
        doc : Document
            The Bokeh document to modify.
        sources : dict[str, ColumnDataSource]
            The data sources to be used in the document.
        """
        self.initialize_sources_from_cache(sources)
        layout = self.services.graph_builder.build_layout(
            self.config.graph_configs,
            sources,
            self._tuids,
            self._active_tuids
        )
        doc.add_periodic_callback(self.check_for_update, 100)

        doc.add_root(layout)
        doc.title = self.config.title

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
                for value in cached_data.values():
                    for k, v in value.items():
                        data.setdefault(k, []).append(v)

                source, source_name = self._get_source(sources, plot_name, tuid)
                if cached_data and source and source_name:
                    sources[source_name] = ColumnDataSource(data)

    def check_for_update(self) -> None:
        """
        Check the data queue for new data and update plots accordingly.
        This method is called periodically in the Bokeh event loop.
        """
        while not self.data_queue.empty():
            plot_name, data = self.data_queue.get()
            # Schedule plot updates for each document/session using Bokeh's
            # next_tick_callback for thread safety.
            for id, doc in self.session_manager.all_sessions():
                doc.add_next_tick_callback(
                    lambda pn=plot_name, d=data, i=id: self._update_plots(pn, d, i)
                )
    def start_experiment(self, tuid: str) -> None:
        """
        Start tracking a new experiment by its TUID and create associated data sources.
        """
        self._tuids.add(tuid)
        self._active_tuids.add(tuid)
        self.services.graph_builder.create_sources(self.config.graph_configs, tuid)

    def end_experiment(self, tuid: str) -> None:
        """
        Mark an experiment as finished by removing it from the active TUIDs set.
        """
        self._active_tuids.discard(tuid)

    def _update_plots(
        self, plot_name: str, data: dict[str, Sequence[Any]], identifier: int | ID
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
        source, _ = self._get_source_by_plot_name(
            self.session_manager.get_sources(identifier), plot_name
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

    def _get_source_name_from_config(self, plot_name: str) -> str | None:
        """
        Retrieve the source name associated with a given plot name from the graph configurations.
        Parameters
        ----------
        plot_name : str
            The name of the plot to look up.
        """
        for config in self.config.graph_configs:
            if config.get("plot_name") == plot_name:
                return config.get("source")
        return None

    def _get_plot_names(self) -> list[str]:
        """
        Retrieve all plot names from the graph configurations."""
        return [
            config.get("plot_name", "")
            for config in self.config.graph_configs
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
        source_name = self._get_source_name_from_config(plot_name)
        if not source_name:
            raise ValueError(
                f"Wanted to Update plot {plot_name}, but was not found in graph configs."
            )
        return sources.get(source_name), source_name

    def _make_cache_key(self, plot_name: str, tuid: str) -> str:
        """
        Helper to construct a cache key for a given plot name.
        """
        return f"{self.config.data_source_name}_{tuid}_{plot_name}"
