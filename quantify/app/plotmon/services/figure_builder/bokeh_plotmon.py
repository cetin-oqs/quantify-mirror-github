# Repository https://code.orangeqs.com/products/scqt
# Proprietary and confidential
# Licensed according to the LICENSE file on the main branch
"""Provides the classes for Plotmon."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import copy
import functools
import logging
import socket
from collections import deque
from typing import TYPE_CHECKING

import numpy as np
from bokeh.application import Application
from bokeh.application.handlers.handler import Handler
from bokeh.core.properties import value
from bokeh.core.validation import silence
from bokeh.core.validation.warnings import EMPTY_LAYOUT
from bokeh.layouts import column, layout
from bokeh.models import (
    ColumnDataSource,
    CustomJS,
    DataTable,
    HoverTool,
    Legend,
    LegendItem,
    LinearColorMapper,
    PreText,
    TableColumn,
)
from bokeh.plotting import figure
from bokeh.server.server import Server
from superconducting_qubit_tools.utilities.bokeh_plotmon.messaging import (
    Listener,
    Message,
    NewData,
    StartExperiment,
    StopExperiment,
)
from tornado.ioloop import IOLoop

from quantify.visualization.plot_interpolation import interpolate_heatmap

if TYPE_CHECKING:
    from bokeh.application.application import ServerContext, SessionContext
    from bokeh.document.document import Document
    from bokeh.models.layouts import Column
    from bokeh.server.session import ServerSession

logger = logging.getLogger(__name__)


class Plotmon:
    """
    Plotmon class used for live visualization of experiments.

    This class is used to create a Bokeh server that can be used to visualize
    experiments live.
    """

    def __init__(self) -> None:
        """Initialize the Plotmon."""
        self.apps: dict[str, PlotmonApp] = {}
        self._app_paths: dict[str, Application] = {}

        self.started = False

    def _init_server(self, show: bool = False, **kwargs) -> None:
        if "io_loop" in kwargs:
            self._io_loop = kwargs.pop("io_loop")
        else:
            self._io_loop = IOLoop.current()

        # FIXME need to add orange or scqt logo
        # icon_path = os.path.join(
        #     os.path.dirname(__file__), "icons", "QUANTIFY-FAVICON_16.ico"
        # )

        try:
            self.server = Server(self._app_paths, io_loop=self._io_loop, **kwargs)
        except OSError as e:
            if e.errno == 48:
                logger.warning(
                    f"Port {kwargs['port']} already in use. "
                    "Please stop the process using this port or "
                    "specify a different port."
                )
                raise ValueError("Port already in use.")
            else:
                raise e

        if show:
            show_kwargs = {"app_path": "/", "new": "window"}
            self._io_loop.add_callback(self.server.show, **show_kwargs)

    def get_free_port(self) -> int:
        """Return free port to open the Plotmon."""
        s = socket.socket()
        s.bind(("", 0))
        return s.getsockname()[1]

    def start(self, show: bool = False, **kwargs) -> None:
        """
        Start the plotmon.

        Parameters
        ----------
        show : bool, optional
            Whether to show the apps in a browser, by default False
        kwargs : Any
            Additional keyword arguments to pass to the Bokeh server

        """
        self._init_server(show=show, **kwargs)
        self.server.start()
        self.started = True

        # catching for when io loop is already started
        with contextlib.suppress(RuntimeError):
            self._io_loop.start()

    def stop(self) -> None:
        """
        Stop the Plotmon.

        The Plotmon will be unuable after this.
        """
        self.server.stop(wait=False)
        self.server.unlisten()
        self._io_loop.stop()
        self.started = False
        logger.info("Plotmon stopped")

    def get_sessions(self) -> list[ServerSession]:
        """
        Get the active sessions for all apps.

        Returns
        -------
        sessions : list[ServerSession]
            List of active sessions for all apps

        """
        return list(self.server.get_sessions())

    def add_app(self, app_name: str, **kwargs) -> None:
        """
        Create a Bokeh app with the given name and add it to the Plotmon.

        Parameters
        ----------
        app_name : str
            Name of the app
        kwargs : Any
            Additional keyword arguments to pass to the app

        """
        assert app_name not in self.apps, f"App {app_name} already exists"
        handler = PlotmonApp(name=app_name, **kwargs)
        self.apps[app_name] = handler
        url_name = f"/{app_name.replace(' ', '_')}"
        self._app_paths[url_name] = Application(handler)
        logger.info(f"Added app: {app_name}")

    def get_app(self, app_name: str) -> PlotmonApp:
        """
        Retrieve the PlotmonApp with the given name.

        Parameters
        ----------
        app_name : str
            Name of the app to get the handler for

        """
        assert app_name in self.apps, f"App {app_name} not found"
        return self.apps[app_name]

    def run_plotmon(self, shared_port):
        """Run plotmon loop for threading."""
        event_loop = IOLoop(make_current=True)
        self.add_app("Plotmon", io_loop=event_loop)
        self.start(show=True, io_loop=event_loop, port=shared_port)

    def publish(self, message: Message, *app_names: str) -> None:
        """
        Give a message to an app.

        This method will put a mesage directly in the message queue
        of an app.

        Parameters
        ----------
        message : Message
            Message to pass to the app
        app_names : str
            Name of the app to pass the message to

        """
        assert isinstance(message, Message), "Message must be a Message object"
        assert message.event.event_type in [
            "start experiment",
            "new data",
            "stop experiment",
        ], "Message must be a StartExperiment, NewData, or StopExperiment message"
        assert self._io_loop, "Event loop must be initialized before publishing"

        for name in app_names:
            app = self.get_app(name)
            self._io_loop.add_callback(app.put_message, message)

    def reset(self, *app_names: str) -> None:
        """
        Clear the the entire app.

        Irreverseably clears the entire app, including the plot layout and
        sources. New experiments must be started using StartExperiment message.

        Parameters
        ----------
        app_names : str
            Name of the app to clear

        """
        for name in app_names:
            app = self.get_app(name)
            self._io_loop.add_callback(app.reset)

    def reset_all(self) -> None:
        """Clear all apps."""
        for app in self.apps.values():
            self._io_loop.add_callback(app.reset)


class PlotmonApp(Handler):
    """The handler for Plotmon apps."""

    def __init__(
        self,
        name: str = "Untitled Experiment",
        tuids_max_num: int = 3,
        io_loop: IOLoop = IOLoop.current(),
        listening_port: int = 5008,
        buffer: float = 2,
        theme: str | None = None,
    ) -> None:
        """Initialize the primary plotmon."""
        super().__init__()

        ### Public attributes ###
        self.name: str = name
        self.buffer = buffer
        self.listening_port = listening_port
        self.set_theme(theme)

        ### Private attributes ###
        self._io_loop = io_loop
        self._listener = Listener(id=name, ports=[listening_port], io_loop=io_loop)
        self._event_handlers = {
            "start experiment": self.on_start_experiment,
            "new data": self.on_new_data,
            "stop experiment": self.on_stop_experiment,
        }

        ### dynamic plotting attributes ###
        self._docs: dict[str, Document] = {}
        self._plot_grid: list[list[dict]] = []

        # active experiment attributes
        self.ready_to_send: bool = True
        self._active_tuid: str = ""
        self._active_exp_name: str = ""
        self._active_1d_source = {}
        self._active_2d_source = {}

        # static prior experiment attributes
        self._tuids_max_num: int = tuids_max_num
        self._tuids = deque(maxlen=tuids_max_num)
        self._static_1d_sources = {}
        self._static_2d_sources = {}

    def _data_decoder_1d(
        self, message: list[str], data_type: type, num_x: int, num_y: int
    ):
        """Decode message with data to a dictionary usable by ColumnDataSource."""
        x_message = message[:num_x]
        y_message = message[num_x:]
        x_decoded = {}
        y_decoded = {}
        for coor_idx in range(num_x):
            settable = self._active_settables[coor_idx]
            xi_name = settable.name
            x_decoded[xi_name] = np.frombuffer(
                base64.b64decode(x_message[coor_idx]), dtype=settable.dtype
            )
        for val_idx in range(num_y):
            gettable = self._active_gettables[val_idx]
            yi_name = gettable.name
            y_decoded[yi_name] = np.frombuffer(
                base64.b64decode(y_message[val_idx]), dtype=gettable.dtype
            )
        return (x_decoded, y_decoded)

    ##############################
    # Public API
    ##############################

    async def put_message(self, message: Message) -> None:
        """
        Put a message directly in the listener queue.

        Parameters
        ----------
        message : Message
            Message to put in the queue

        """
        await self._listener.queue.put([message])
        logger.debug(f"Message put in app queue: {message}")

    async def reset(self) -> None:
        """Reset the dynamic attributes of the app."""
        await self.clear_sources()
        self._plot_grid.clear()
        self._tuids.clear()
        self._active_tuid = ""
        self._active_exp_name = ""

        await self.refresh_page()

        logger.debug("Cleared app")

    async def clear_sources(self) -> None:
        """
        Clear all sources of the app.

        Clears the active and static sources of the app.
        Used when starting a new experiment type.
        """
        await asyncio.gather(self._clear_active_sources(), self._clear_static_sources())
        logger.debug("Cleared all sources")

    async def refresh_page(self) -> None:
        """
        Refresh the session browser page.

        Triggers a browser refresh for all sessions.
        """
        coroutines = [self._refresh_doc(doc) for doc in self._docs.values()]
        await asyncio.gather(*coroutines)

    def set_theme(self, theme: str | None) -> None:
        """
        Set the theme of the Bokeh document.

        Parameters
        ----------
        theme : str
            Name of the theme to set

        """
        themes = [
            None,
            "light_minimal",
            "dark_minimal",
            "caliber",
            "night_sky",
            "contrast",
        ]
        assert theme in themes, f"Theme must be one of {themes}"
        self._theme = theme

    ####################################
    # Bokeh Application Lifecycle Hooks
    ####################################

    async def _check_listener(self) -> list:
        """
        Check the listener queue for messages.

        When a message is received, it is passed to the message handler.
        """
        while True:
            messages: list[Message] = await self._listener.queue.get()
            logger.debug(f"Received {len(messages)} messages")
            coroutines = [self._on_message(message) for message in messages]
            await asyncio.gather(*coroutines)
            self._listener.queue.task_done()

    async def _on_message(self, message: Message) -> None:
        """
        Message handler.

        Triggers an event handler based on the event type.
        """
        assert isinstance(message, Message)

        event = message.event
        name = event.event_type

        assert name in self._event_handlers, f"Unknown event type: {name}"

        await self._event_handlers[name](event)
        logger.debug(f"Message handled: {message}")

    def on_server_loaded(self, server_context: ServerContext) -> None:  # noqa: ARG002
        """
        Execute code when the server is loaded.

        This is called when the server first starts, and is executed only once.
        """
        silence(EMPTY_LAYOUT, True)
        coroutines = [
            self._listener.listen(),
            self._check_listener(),
        ]
        self._io_loop.add_callback(asyncio.gather, *coroutines)

        logger.info("Server loaded")

    async def on_session_created(self, session_context: SessionContext) -> None:
        """
        Execute code when a new session is created.

        This is called when a new session is created (e.g. a new browser tab is opened)
        """
        logger.info(f"New session: {session_context.id}")

    async def on_session_destroyed(self, session_context: SessionContext) -> None:
        """
        Execute code when a session is destroyed.

        This is called eventually after a client has disconnected
        (e.g. closed a browser tab)
        """
        # wait for the queue to finish tasks
        self._docs.pop(session_context.id, None)
        logger.info(f"Stopped session: {session_context.id}")

    ##############################
    # App event handlers
    ##############################

    async def on_start_experiment(self, event: StartExperiment) -> None:
        """Execute code when an experiment is started."""
        assert (
            self._active_tuid == ""
        ), "Must stop active experiment before starting a new one."
        exp_name = event.name
        # New experiment type
        if exp_name != self._active_exp_name:
            # Clear the app sources and layout
            # (must come before setting attributes)
            await self.reset()
            # Initialize sources and plot grid
            await asyncio.gather(
                *[
                    self._init_sources(event.settables, event.gettables, event.grid_2d),
                    self._init_plot_grid(
                        event.settables, event.gettables, event.grid_2d
                    ),
                ]
            )
            # refresh page to update the layout
            await self.refresh_page()

        # Set the active experiment parameters
        self._active_exp_name = event.name
        self._active_tuid = event.tuid
        self._active_is_2d = event.grid_2d
        self._active_2d_uniform = event.grid_2d_uniformly_spaced
        self._active_settables_uniform = event.settables_uniformly_spaced
        self._active_num_coords = len(event.settables)
        self._active_num_vars = len(event.gettables)
        self._active_xlen = event.xlen
        self._active_ylen = event.ylen
        self._active_settables = event.settables
        self._active_gettables = event.gettables

        coroutines = [
            self._init_legend(doc, plot["name"], plot["shape"])
            for row in self._plot_grid
            for plot in row
            for doc in self._docs.values()
        ]

        await asyncio.gather(*coroutines)
        logger.info(f"Started experiment: {self._active_tuid}")

    async def on_new_data(self, event: NewData) -> None:
        """Execute code when new data is received."""
        dataset = event.dataset

        await self._update_active_sources(dataset)

        # This is the major bottlneck in the code
        # Below is a leaky bucket-type algorithm to limit the number of
        # messages sent to the browser
        if self.ready_to_send:
            self.ready_to_send = False
            coroutines = [
                self._sync_active_sources(doc, plot["name"], plot["shape"])
                for row in self._plot_grid
                for plot in row
                for doc in self._docs.values()
            ]
            await asyncio.gather(*coroutines)
            # not ready to update document until after the buffer time
            self._io_loop.call_later(self.buffer, self._mark_as_ready)
        logger.debug(f"New data processed: {len(dataset)}")

    async def on_stop_experiment(self, event: StopExperiment) -> None:  # noqa: ARG002
        """Execute code when an experiment is stopped."""
        assert self._active_tuid != "", "No active experiment"

        await self._transfer_active_to_static()
        await self._empty_active_sources()

        self._tuids.append(self._active_tuid)
        self._active_tuid = ""
        self._active_is_2d = False

        coroutines = [
            self._sync_active_sources(doc, plot["name"], plot["shape"])
            for row in self._plot_grid
            for plot in row
            for doc in self._docs.values()
        ]
        coroutines.extend(
            [
                self._sync_static_sources(doc, plot["name"], plot["shape"])
                for row in self._plot_grid
                for plot in row
                for doc in self._docs.values()
            ]
        )
        coroutines.extend(
            [
                self._hide_legend(doc, plot["name"], plot["shape"])
                for row in self._plot_grid
                for plot in row
                for doc in self._docs.values()
            ]
        )

        await asyncio.gather(*coroutines)
        logger.info("Stopped experiment")

    ######################
    # Data management
    ######################

    async def _mark_as_ready(self) -> None:
        """Mark as ready to update frontend document."""
        self.ready_to_send = True

    async def _empty_active_sources(self) -> None:
        """Empty the active sources of the app."""
        self._active_1d_source = {key: [] for key in self._active_1d_source}
        self._active_2d_source = {key: [] for key in self._active_2d_source}

    async def _empty_static_sources(self) -> None:
        """Empty the static sources of the app."""
        self._static_1d_sources = {key: [] for key in self._static_1d_sources}
        self._static_2d_sources = {key: [] for key in self._static_2d_sources}

    async def _clear_active_sources(self) -> None:
        """Clear the active sources of the app."""
        self._active_1d_source.clear()
        self._active_2d_source.clear()

    async def _clear_static_sources(self) -> None:
        """Clear the static sources of the app."""
        self._static_1d_sources.clear()
        self._static_2d_sources.clear()

    async def _init_sources(
        self, settables: list, gettables: list, is_2d: bool
    ) -> None:
        """
        Initialize the sources for the renderers from the given dataset.

        Sets the sources for active and static renderers with keys obtained from
        the dataset and values set to empty lists.
        """
        # Instantiate the 1D plotmon sources
        source_coords = {}
        for settable in settables:
            coor = settable.name
            source_coords[coor] = []
        source_vars = {}
        for gettable in gettables:
            var = gettable.name
            source_vars[var] = []
        source_coords.update(source_vars)

        self._active_1d_source = copy.deepcopy(source_coords)
        self._static_1d_sources = copy.deepcopy(source_coords)
        self._static_1d_sources["tuid"] = []

        # Instantiate the 2D (heatmap) plotmon sources
        if is_2d and len(settables) == 2:
            self._active_2d_source = {
                "tuid": [],
                f"dw_{settables[0].name}_{settables[1].name}": [],
                f"dh_{settables[0].name}_{settables[1].name}": [],
                f"pin_{settables[0].name}_{settables[1].name}_x": [],
                f"pin_{settables[0].name}_{settables[1].name}_y": [],
            }
            self._static_2d_sources = {
                "tuid": [],
                f"dw_{settables[0].name}_{settables[1].name}": [],
                f"dh_{settables[0].name}_{settables[1].name}": [],
                f"pin_{settables[0].name}_{settables[1].name}_x": [],
                f"pin_{settables[0].name}_{settables[1].name}_y": [],
            }

            self._active_2d_source.update(
                {f"image_{gettable.name}": [] for gettable in gettables}
            )
            self._static_2d_sources.update(
                {f"image_{gettable.name}": [] for gettable in gettables}
            )

    async def _update_active_sources(self, dataset: list) -> None:
        """
        Update the renderer sources with data from the given dataset.

        Decodes and converts a new data list to a dictionary usable by ColumnDataSource.
        The dictionary is used to update the sources of the plot renderers.
        """
        data_type = np.float64
        num_x = self._active_num_coords
        num_y = self._active_num_vars

        coords, data_vars = self._data_decoder_1d(dataset, data_type, num_x, num_y)

        ### 1d sources new ###
        coroutines = [
            self._extend_active_1d_source(coor, coords[coor].tolist())
            for coor in coords
        ]
        coroutines.extend(
            [
                self._extend_active_1d_source(var, data_vars[var].tolist())
                for var in data_vars
            ]
        )

        await asyncio.gather(*coroutines)

        ### 2d sources ###
        coord_names = list(settable.name for settable in self._active_settables)
        if is_2d := (self._active_is_2d and len(coords) == 2):
            x_vals = self._active_1d_source[coord_names[0]]
            y_vals = self._active_1d_source[coord_names[1]]

            source_2d = {
                "tuid": [self._active_tuid],
                f"dw_{coord_names[0]}_{coord_names[1]}": [max(x_vals) - min(x_vals)],
                f"dh_{coord_names[0]}_{coord_names[1]}": [max(y_vals) - min(y_vals)],
                f"pin_{coord_names[0]}_{coord_names[1]}_x": [min(x_vals)],
                f"pin_{coord_names[0]}_{coord_names[1]}_y": [min(y_vals)],
            }

        if is_2d and self._active_2d_uniform:

            async def compute_image(gettable):  # noqa: ANN202, ANN001
                length = self._active_xlen * self._active_ylen
                z = self._active_1d_source[gettable.name]
                z_vals = np.full((length,), np.nan)
                z_vals[: len(z)] = z
                source_2d[f"image_{gettable.name}"] = [
                    np.reshape(
                        z_vals,
                        (self._active_xlen, self._active_ylen),
                        order="F",
                    ).T
                ]

            # concurrently compute z_grid for all variables
            await asyncio.gather(*[compute_image(g) for g in self._active_gettables])
            self._active_2d_source = source_2d  # type: ignore

        # if data has two uniformly spaced settables in 1D, do not interpolate
        # and just put the values on the diagonal
        elif is_2d and self._active_settables_uniform:

            async def compute_image(gettable):  # noqa: ANN202, ANN001
                shape = (len(x_vals), len(y_vals))
                z_matrix = np.full(shape, np.nan)
                np.fill_diagonal(z_matrix, self._active_1d_source[gettable.name])
                z_matrix = np.reshape(z_matrix, shape, order="F").T
                source_2d[f"image_{gettable.name}"] = [z_matrix]

            # concurrently compute z_grid for all variables
            await asyncio.gather(*[compute_image(g) for g in self._active_gettables])
            self._active_2d_source = source_2d  # type: ignore

        # if data is not on a grid but is 2D it makes sense to interpolate
        elif (
            is_2d and not self._active_2d_uniform and not self._active_settables_uniform
        ):
            # `interpolate_heatmap` cannot handle NaNs
            assert ~np.any(np.isnan(x_vals)), f"{coord_names[0]} values contain NaNs"
            assert ~np.any(np.isnan(y_vals)), f"{coord_names[1]} values contain NaNs"

            all_x_equal = all(x == x_vals[0] for x in x_vals)
            all_y_equal = all(y == y_vals[0] for y in y_vals)
            # interpolation needs to be meaningful
            too_short = len(x_vals) < 8 or len(y_vals) < 8

            if not (
                all_x_equal or all_y_equal or too_short
            ):  # If data is one-dimensional, skip, `interpolate_heatmap` fails

                async def compute_image(gettable):  # noqa: ANN202, ANN001
                    z_vals = self._active_1d_source[gettable.name]

                    assert ~np.any(
                        np.isnan(z_vals)
                    ), f"{gettable.name} values contain NaNs"

                    # FIXME: This is likely the bottelneck in the code
                    x_grid, y_grid, z_grid = interpolate_heatmap(
                        x=x_vals, y=y_vals, z=z_vals, interp_method="linear"
                    )

                    source_2d[f"image_{gettable.name}"] = [z_grid]
                    source_2d[f"dw_{coord_names[0]}_{coord_names[1]}"] = [
                        max(x_grid) - min(x_grid)
                    ]
                    source_2d[f"dh_{coord_names[0]}_{coord_names[1]}"] = [
                        max(y_grid) - min(y_grid)
                    ]
                    source_2d[f"pin_{coord_names[0]}_{coord_names[1]}_x"] = [
                        min(x_grid)
                    ]
                    source_2d[f"pin_{coord_names[0]}_{coord_names[1]}_y"] = [
                        min(y_grid)
                    ]

                # concurrently compute z_grid for all variables
                await asyncio.gather(
                    *[compute_image(g) for g in self._active_gettables]
                )
                self._active_2d_source = source_2d  # type: ignore

    async def _extend_active_1d_source(self, key: str, data: list) -> None:
        """
        Extend active 1d source with new data.

        Extends the active 1d source with new data from the
        given dataset. Added for performance, can use concurrently
        when updating data.

        Parameters
        ----------
        key : str
            Name of the variable to be updated.
        data : list
            List of new data to be added.

        """
        if key in self._active_1d_source:
            self._active_1d_source[key].extend(data)
        else:
            self._active_1d_source[key] = data

    async def _transfer_active_to_static(self) -> None:
        """
        Transfer active data to static data.

        Appends the active data set to the static data
        set and clears the active data sources.
        """
        # remove oldest tuid and corresponding static data
        if len(self._tuids) >= self._tuids_max_num:
            for _, val in self._static_1d_sources.items():
                val.pop(0)
            for _, val in self._static_2d_sources.items():
                val.pop(0)

        # manually set, because it is not in the active 1d source
        self._static_1d_sources["tuid"].append([self._active_tuid])

        # transfer active data sources to static data sources
        for key, val in self._active_1d_source.items():
            self._static_1d_sources[key].append(val)
        for key, val in self._active_2d_source.items():
            self._static_2d_sources[key].append(val)

    #####################
    # Plot management
    #####################

    async def _init_plot_grid(
        self, settables: list, gettables: list, is_2d: bool
    ) -> None:
        """
        Set the plot grid from an xArray dataset.

        The plot grid is a list of dictionaries, each of which contains the
        parameters for `get_1d_plot` or `get_2d_plot`.
        """
        plot_grid = [
            [
                {
                    "shape": "1D",
                    "name": f"Plot_{settable.name}{gettable.name}",
                    "x_ax_units": settable.units,
                    "y_ax_units": gettable.units,
                    "x_ax_label": settable.name_long,
                    "y_ax_label": gettable.name_long,
                    "x_ax_name": settable.name,
                    "y_ax_name": gettable.name,
                }
                for settable in settables
            ]
            for gettable in gettables
        ]

        if is_2d and len(settables) == 2:
            plot_grid.append(
                [
                    {
                        "shape": "2D",
                        "name": f"Plot_{settables[0].name}{settables[1].name}_{g.name}",
                        "x_ax_units": settables[0].units,
                        "y_ax_units": settables[1].units,
                        "z_ax_units": g.units,
                        "x_ax_label": settables[0].name_long,
                        "y_ax_label": settables[1].name_long,
                        "z_ax_label": g.name_long,
                        "x_ax_name": settables[0].name,
                        "y_ax_name": settables[1].name,
                        "z_ax_name": g.name,
                    }
                    for g in gettables
                ]
            )

        self._plot_grid = plot_grid

    def _map_to_layout(self, plot_grid: list[list[dict]]) -> Column:
        """
        Map the plot grid to a layout.

        Passes the plot grid to `get_1d_plot` or `get_2d_plot` to generate
        the plots, then maps the plots to a grid layout for Bokeh.
        """
        mapping = []
        for row in plot_grid:
            mapped_row = []
            for col in row:
                params = {
                    el_name: value
                    for el_name, value in col.items()
                    if el_name != "shape"
                }
                if col["shape"] == "1D":
                    plot = self.get_1d_plot(**params)
                else:
                    plot = self.get_2d_plot(**params)
                mapped_row.append(plot)
            mapping.append(mapped_row)

        return layout(children=mapping)  # type: ignore

    ####################################
    #  Bokeh Session Lifecycle Hooks
    ####################################

    def modify_document(self, doc: Document) -> None:
        """
        Modify the document for a new session.

        Overrides the default Bokeh modify document handler.
        This function is called once upon a new session to build the client's
        document.
        """
        self._docs[doc.session_context.id] = doc  # type: ignore
        doc.title = self.name
        doc.theme = self._theme

        # plot grid
        layout_grid = self._map_to_layout(self._plot_grid)
        layout_grid.name = "layout_grid"
        # layout_grid.sizing_mode = "scale_both"

        # This is a hack to force the document to reload when there is a
        # new experiment requiring a new plot layout. Executes JS code
        # to reload the page. The Model is hidden from view.
        reload_holder = PreText(text=" ", css_classes=["hidden"], name="reload_holder")
        # make as small as possible
        reload_holder.width = 0
        reload_holder.height = 0
        # reload_holder.sizing_mode = "fixed"
        # add callback to reload page
        callback = CustomJS(code="location.reload();")
        reload_holder.js_on_change("text", callback)

        # add roots to document
        doc.add_root(reload_holder)
        doc.add_root(layout_grid)

    ########################################
    #  Event Handler Helpers
    ########################################

    async def _refresh_doc(self, doc: Document) -> None:
        """
        Refresh the document layout.

        This function is used to trigger js code to refresh the browser tab to
        update plot layout. It is called when a new experiment type has begun.
        """
        reload_holder = doc.get_model_by_name("reload_holder")

        if reload_holder is None:
            logger.debug("Reload holder not found")

        elif reload_holder is not None:
            doc.add_next_tick_callback(
                functools.partial(reload_holder.update, **{"text": "Refresh Me"})
            )
            logger.debug("Refresh successful")

    async def _init_legend(
        self, doc: Document, plot_name: str, plot_shape: str
    ) -> None:
        if plot_shape == "1D":
            legend = doc.get_model_by_name(f"{plot_name}_legend")
            legend_item = doc.get_model_by_name(f"{plot_name}_legend_item")

            if legend is None:
                logger.debug("Legend not found")

            elif legend is not None:
                doc.add_next_tick_callback(
                    functools.partial(legend.update, **{"visible": True})
                )

            if legend_item is None:
                logger.debug("Legend item not found")

            elif legend_item is not None:
                # reset the label
                hh_mm_ss = self._active_tuid.split("-")[1]
                legend_label = (
                    ":".join([hh_mm_ss[:2], hh_mm_ss[2:4], hh_mm_ss[4:]])
                    + " "
                    + self._active_exp_name
                )
                # data validation in Bokeh requires string wrapped in value()
                doc.add_next_tick_callback(
                    functools.partial(
                        legend_item.update, **{"label": value(legend_label)}
                    )
                )

    async def _sync_active_sources(
        self, doc: Document, plot_name: str, plot_shape: str
    ) -> None:
        if plot_shape == "1D":
            try:
                active_source = doc.get_model_by_name(f"{plot_name}_active_source")
            except AttributeError as e:
                logger.warning(e)
                active_source = None

            if active_source is None:
                logger.debug("Active source not found")

            elif active_source is not None:
                doc.add_next_tick_callback(
                    functools.partial(
                        active_source.update, **{"data": self._active_1d_source}
                    )
                )
        elif plot_shape == "2D":
            try:
                image_source = doc.get_model_by_name(f"{plot_name}_active_image_source")
            except AttributeError as e:
                logger.warning(e)
                image_source = None

            if image_source is None:
                logger.debug("Active image source not found")

            elif image_source is not None:
                doc.add_next_tick_callback(
                    functools.partial(
                        image_source.update, **{"data": self._active_2d_source}
                    )
                )

    async def _sync_static_sources(
        self, doc: Document, plot_name: str, plot_shape: str
    ) -> None:
        if plot_shape == "1D":
            try:
                scatter_source = doc.get_model_by_name(f"{plot_name}_scatter_source")
                multiline_source = doc.get_model_by_name(
                    f"{plot_name}_multiline_source"
                )
            except AttributeError as e:
                logger.warning(e)
                scatter_source = None
                multiline_source = None

            if scatter_source is None:
                logger.debug("Scatter source not found")

            elif scatter_source is not None:
                # Flatten the lists in the scatter source dictionary
                new_scatter_data = {
                    key: [item for sublist in value for item in sublist]
                    for key, value in self._static_1d_sources.items()
                    if key != "tuid"
                }
                doc.add_next_tick_callback(
                    functools.partial(
                        scatter_source.update, **{"data": new_scatter_data}
                    )
                )

            if multiline_source is None:
                logger.debug("Multiline source not found")

            elif multiline_source is not None:
                doc.add_next_tick_callback(
                    functools.partial(
                        multiline_source.update,
                        **{"data": self._static_1d_sources},
                    )
                )
        elif plot_shape == "2D":
            try:
                static_image_source = doc.get_model_by_name(
                    f"{plot_name}_static_image_source"
                )
            except AttributeError as e:
                logger.warning(e)
                static_image_source = None

            if static_image_source is None:
                logger.debug("Static image source not found")

            elif static_image_source is not None:
                doc.add_next_tick_callback(
                    functools.partial(
                        static_image_source.update,
                        **{"data": self._static_2d_sources},
                    )
                )

    async def _hide_legend(
        self, doc: Document, plot_name: str, plot_shape: str
    ) -> None:
        if plot_shape == "1D":
            try:
                legend = doc.get_model_by_name(f"{plot_name}_legend")
            except AttributeError as e:
                logger.warning(e)
                legend = None

            if legend is None:
                logger.debug("Legend not found")

            elif legend is not None:
                doc.add_next_tick_callback(
                    functools.partial(legend.update, **{"visible": False})
                )
        elif plot_shape == "2D":
            pass

    #####################
    # Plot layouts
    #####################

    def get_1d_plot(
        self,
        name: str,
        x_ax_label: str = "x",
        y_ax_label: str = "y",
        x_ax_name: str = "x",
        y_ax_name: str = "y",
        x_ax_units: str | None = None,
        y_ax_units: str | None = None,
        **kwargs,  # noqa: ANN003, ARG002
    ) -> Column:
        """
        Create a 1d plot.

        Parameters
        ----------
        name : str
            Name of the plot
        x_ax_label : str, optional
            Label for the x axis, by default "x"
        y_ax_label : str, optional
            Label for the y axis, by default "y"
        x_ax_name : str, optional
            Name of the x axis, by default "x"
        y_ax_name : str, optional
            Name of the y axis, by default "y"
        x_ax_units : str, optional
            Units for the x axis, by default None
        y_ax_units : str, optional
            Units for the y axis, by default None
        kwargs : dict
            Additional keyword arguments to pass to the plot

        """
        tools = "tap,pan,wheel_zoom,box_zoom,reset,save"
        fig = figure(name=f"{name}_fig", tools=tools)
        # TODO: add a way to set the plot size automatically
        if self._active_num_vars > 1:
            fig.width = 700
            fig.height = 300
        else:
            fig.width = 700
            fig.height = 600
        # use hardware acceleration from GPU
        fig.output_backend = "webgl"  # type:ignore

        fig.xaxis.axis_label = f"{x_ax_label} ({x_ax_units})"
        fig.yaxis.axis_label = f"{y_ax_label} ({y_ax_units})"
        fig.axis.axis_label_text_font_style = "normal"
        fig.axis.axis_label_text_font_size = "15px"

        #### persistence plotting ####
        # deep copy so that the source is not modified by each session
        multiline_source = ColumnDataSource(
            data=copy.deepcopy(self._static_1d_sources), name=f"{name}_multiline_source"
        )

        # flatten the multiline source, necessary for scatter glyph
        scatter_source = ColumnDataSource(
            data={
                key: [item for sublist in value for item in sublist]
                for key, value in multiline_source.data.items()
                if key != "tuid"
            },
            name=f"{name}_scatter_source",
        )

        def callback(attr, old, new) -> None:  # noqa: ANN001, ANN002, ARG001
            """
            Trigger when multiline source is selected.

            Invoked via clicking the tuid on the table or by directly clicking
            the line. This action will update the selected indices of the
            `multiline_source` indicating which rows of the source (lines) to highlight.
            Since the sources on the muiltline and scatter are different by necessity,
            and we want them to mutually highlight, we need to link them via this
            callback.

            Parameters
            ----------
            attr : str
                Attribute that triggered the callback
            old : list
                Old indices of selected columns
            new : list
                New indices of selected columns

            """
            scatter_idxs = []
            for idx in new:
                starting_idx = sum(
                    [
                        len(multiline_source.data[x_ax_name][i])
                        for i in range(len(multiline_source.data[x_ax_name]))
                        if i < idx
                    ]
                )
                ending_idx = starting_idx + len(multiline_source.data[x_ax_name][idx])
                scatter_idxs.extend(list(range(starting_idx, ending_idx)))

            scatter_source.selected.indices = scatter_idxs  # type:ignore

        multiline_source.selected.on_change("indices", callback)  # type:ignore

        multiline_renderer = fig.multi_line(
            xs=x_ax_name,
            ys=y_ax_name,
            source=multiline_source,
            color="steelblue",
            name=f"{name}_multiline",
            line_alpha=0.3,
            selection_alpha=1.0,
            selection_color="royalblue",
            nonselection_alpha=0.08,
            nonselection_color="steelblue",
            hover_alpha=1.0,
            hover_color="royalblue",
        )
        fig.scatter(
            x=x_ax_name,
            y=y_ax_name,
            source=scatter_source,
            marker="circle",
            color="steelblue",
            name=f"{name}_scatter",
            size=4,
            fill_alpha=0.12,
            line_alpha=0.12,
            selection_alpha=1.0,
            selection_color="royalblue",
            nonselection_alpha=0.08,
            nonselection_color="steelblue",
            hover_alpha=1.0,
            hover_color="royalblue",
        )

        # hover tool for previous tuids
        # TODO: link the hover behavior of multiline and scatter
        hover = HoverTool(
            renderers=[multiline_renderer],
            tooltips=[("TUID", "@tuid")],
        )
        fig.add_tools(hover)

        # tuid table for previous tuids
        tuid_table = DataTable(
            source=multiline_source,
            height=100,
            columns=[
                TableColumn(field="tuid", title="Previous Experiments"),
            ],
            name=f"{name}_tuid_table",
        )

        ### active experiment plotting ###
        active_source = ColumnDataSource(
            data=copy.deepcopy(self._active_1d_source), name=f"{name}_active_source"
        )

        line_renderer = fig.line(
            x=x_ax_name,
            y=y_ax_name,
            color="royalblue",
            source=active_source,
            name=f"{name}_active_line",
            muted_alpha=0.12,
            muted_color="steelblue",
        )
        circle_renderer = fig.scatter(
            x=x_ax_name,
            y=y_ax_name,
            color="royalblue",
            marker="circle",
            size=6,  # works in 3.4+
            source=active_source,
            name=f"{name}_active_circle",
            muted_alpha=0.12,
            muted_color="steelblue",
        )

        # active tuid legend
        if self._active_tuid != "" and self._active_exp_name != "":
            hh_mm_ss = self._active_tuid.split("-")[1]
            legend_label = (
                ":".join([hh_mm_ss[:2], hh_mm_ss[2:4], hh_mm_ss[4:]])
                + " "
                + self._active_exp_name
            )
        else:
            legend_label = ""
        legend_item = LegendItem(
            label=legend_label,
            renderers=[line_renderer, circle_renderer],
            name=f"{name}_legend_item",
        )
        legend = Legend(
            items=[legend_item],
            name=f"{name}_legend",
        )
        fig.add_layout(legend)
        fig.legend.location = "top_left"
        fig.legend.click_policy = "mute"
        fig.legend.title = "Active Experiment"
        fig.legend.title_text_font_style = "bold"
        fig.legend.background_fill_alpha = 0.5
        fig.legend.visible = self._active_tuid != ""

        layout = column(fig, tuid_table, name=f"{name}")
        return layout

    def get_2d_plot(
        self,
        name: str,
        x_ax_label: str = "x",
        y_ax_label: str = "y",
        z_ax_label: str = "z",
        x_ax_name: str = "x",
        y_ax_name: str = "y",
        z_ax_name: str = "z",
        x_ax_units: str | None = None,
        y_ax_units: str | None = None,
        z_ax_units: str | None = None,
        **kwargs,  # noqa: ARG002, ANN003
    ) -> Column:
        """
        Create a 2d plot layout.

        Parameters
        ----------
        name : str
            Name of the plot
        x_ax_label : str, optional
            Label for the x axis, by default "x"
        y_ax_label : str, optional
            Label for the y axis, by default "y"
        z_ax_label : str, optional
            Label for the z axis, by default "z"
        x_ax_name : str, optional
            Name of the x axis, by default "x"
        y_ax_name : str, optional
            Name of the y axis, by default "y"
        z_ax_name : str, optional
            Name of the z axis, by default "z"
        x_ax_units : str, optional
            Units for the x axis, by default None
        y_ax_units : str, optional
            Units for the y axis, by default None
        z_ax_units : str, optional
            Units for the z axis, by default None
        kwargs : dict
            Additional keyword arguments to pass to the plot

        """
        fig = figure(name=f"f{name}_fig")
        fig.width = 750
        fig.height = 600
        # use hardware acceleration from GPU
        fig.output_backend = "webgl"  # type:ignore
        fig.grid.visible = False

        fig.xaxis.axis_label = f"{x_ax_label} ({x_ax_units})"
        fig.yaxis.axis_label = f"{y_ax_label} ({y_ax_units})"
        fig.axis.axis_label_text_font_style = "normal"
        fig.axis.axis_label_text_font_size = "15px"
        fig.x_range.range_padding = fig.y_range.range_padding = 0

        active_image_cds = ColumnDataSource(
            copy.deepcopy(self._active_2d_source), name=f"{name}_active_image_source"
        )
        static_image_cds = ColumnDataSource(
            copy.deepcopy(self._static_2d_sources),
            name=f"{name}_static_image_source",
        )

        def callback(attr, old, new):  # noqa: ANN001, ARG001, ANN202
            """
            Update the active image source from static source.

            This callback is triggered when the tuid from the data table is clicked.
            The active source will be updated from that tuid's data, only if there are
            no active experiments (prevent overwriting active experiments).

            Parameters
            ----------
            attr : str
                Attribute that triggered the callback
            old : list
                Old indices of selected columns
            new : list
                New indices of selected columns

            """
            if self._active_tuid == "":
                assert len(new) == 1, "Only one tuid should be selected"
                idx = new[0]
                active_image_cds.data = {
                    key: val[idx] for key, val in static_image_cds.data.items()
                }
            else:
                new = old  # prevent selection

        static_image_cds.selected.on_change("indices", callback)  # type:ignore

        # 2d renderer with color bar
        color_mapper = LinearColorMapper(palette="Viridis256")
        image_renderer = fig.image(
            image=f"image_{z_ax_name}",
            x=f"pin_{x_ax_name}_{y_ax_name}_x",
            y=f"pin_{x_ax_name}_{y_ax_name}_y",
            dw=f"dw_{x_ax_name}_{y_ax_name}",
            dh=f"dh_{x_ax_name}_{y_ax_name}",
            source=active_image_cds,
            color_mapper=color_mapper,
            name=f"{name}_image_renderer",
        )
        color_bar = image_renderer.construct_color_bar(padding=3)
        color_bar.title = f"{z_ax_label} ({z_ax_units})"  # type:ignore
        color_bar.title_text_font_style = "normal"  # type:ignore
        color_bar.title_standoff = 5  # type:ignore
        color_bar.title_text_font_size = "15px"  # type:ignore
        color_bar.title_text_baseline = "middle"
        color_bar.title_standoff = 5  # type:ignore

        fig.add_layout(color_bar, "right")

        # TODO (maybe): format tuid
        hover = HoverTool(
            renderers=[image_renderer],
            tooltips=[
                ("TUID", "@tuid"),
                (f"{x_ax_label} ({x_ax_units})", "$x"),
                (f"{y_ax_label} ({y_ax_units})", "$y"),
                (f"{z_ax_label} ({z_ax_units})", f"@image_{z_ax_name}"),
            ],
        )
        fig.add_tools(hover)

        # TODO (maybe): format tuid
        table = DataTable(
            source=static_image_cds,
            columns=[
                TableColumn(field="tuid", title="Previous Experiments"),
            ],
            name=f"{name}_table",
        )

        layout = column(fig, table, name=f"{name}")
        return layout
