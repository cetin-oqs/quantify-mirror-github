# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Module to create and modify a Bokeh document to display the PlotmonApp."""

import asyncio
from importlib.resources import files
import logging
from typing import Any

from bokeh.application.application import SessionContext
from bokeh.document import Document
from bokeh.themes import Theme
from jinja2 import Environment, FileSystemLoader, select_autoescape
from orangeqs.juice.client.pubsub import (
    subscriber_async,
)
from orangeqs.juice.messaging.protocol import (
    Event,
    SubscriberAsync,
)

from quantify.juice.measurement_control.cache import (
    load_representation,
)
from quantify.juice.plotmon.schemas import (
    PlotmonMessageEvent,
    PlotmonRepresentationEvent,
)
from quantify.visualization.plotmon.caching.in_memory_cache import (
    InMemoryCache,
)
from quantify.visualization.plotmon.plotmon_app import (
    PlotmonApp,
)
from quantify.visualization.plotmon.plotmon_server import (
    process_message,
)
from quantify.visualization.plotmon.utils.commands import CommandType

BOKEH_THEME = Theme(
    filename=str(files("orangeqs.juice.dashboard").joinpath("theme.yaml"))
)
_logger = logging.getLogger(__name__)
_singleton: dict[str, Any] = {}

PROCESSING_INTERVAL = 0.001  # seconds


async def _update(
    subscriber: SubscriberAsync[Event], app: PlotmonApp, cache: InMemoryCache
) -> None:
    while True:
        try:
            event = await subscriber.get()
            _logger.debug(msg=f"Received event of type: {type(event)}")
            match event:
                case PlotmonMessageEvent():
                    if not _singleton["synced"]:
                        _logger.debug(msg="PlotmonMessageEvent received before sync.")
                        continue

                    if event.event.event_type == CommandType.GRAPH_CONFIG:
                        # TODO: Temporary fix for different data source names,
                        # will be replaced by a data source selector in the GUI.
                        app.data_source_name = event.event.data_source_name

                    process_message(event, app, cache)
                    await asyncio.sleep(PROCESSING_INTERVAL)
                case PlotmonRepresentationEvent():
                    if _singleton["synced"]:
                        _logger.debug(
                            msg="PlotmonRepresentationEvent received but already synced"
                        )
                        continue

                    _logger.debug(msg="Processing PlotmonRepresentationEvent for sync.")
                    experiments = load_representation(
                        representation_id=event.representation_id,
                        max_representations=event.max_representations,
                    )
                    _logger.debug(
                        msg="Loading PlotmonRepresentationEvent "
                        f"{event.representation_id} "
                        f"with {len(experiments.experiments)} experiments.",
                    )
                    _singleton["synced"] = True

                    for exp in experiments.experiments:
                        for msg in exp.messages:
                            if msg.event.event_type == CommandType.START:
                                await asyncio.sleep(PROCESSING_INTERVAL)

                            if msg.event.event_type == CommandType.GRAPH_CONFIG:
                                # TODO: Temporary fix for different data source
                                # names, will be replaced by a data source selector
                                # in the GUI.
                                app.data_source_name = msg.event.data_source_name

                            process_message(msg, app, cache)
                        await asyncio.sleep(PROCESSING_INTERVAL)
                case _:
                    _logger.warning(msg=f"Unknown event type received: {type(event)}")
        except Exception:
            _logger.exception("Plot monitor failed to handle an event; skipping it.")


def create_plotmon_doc(
    template_variables: dict[str, Any],
    doc: Document,
    data_source_name: str = "client",
) -> None:
    """
    Create a Bokeh document to display the PlotmonApp.

    Parameters
    ----------
    template_variables : dict[str, Any]
        A dictionary of variables to pass to the Jinja2 template.
    doc : Document
        The Bokeh document to be modified.
    data_source_name : str, optional
        The name of the data source to use (default is "default").
    """
    global _singleton  # noqa: PLW0603
    _logger.info("Modifying document for PlotmonApp")
    if "plotmon_app" not in _singleton:
        _cache = InMemoryCache()
        plotmon_app = PlotmonApp(
            cache=_cache,
            data_source_name=data_source_name,
        )
        subscriber = subscriber_async()
        subscriber.subscribe(PlotmonMessageEvent)
        subscriber.subscribe(PlotmonRepresentationEvent)
        update_task = asyncio.create_task(_update(subscriber, plotmon_app, _cache))
        _singleton = {
            "plotmon_app": plotmon_app,
            "subscriber": subscriber,
            "update_task": update_task,
            "cache": _cache,
            "synced": False,
        }
    # get_data_source_document(template_variables, doc)
    _singleton["plotmon_app"].modify_document(doc)
    doc.title = "Plot Monitor"
    base_dir = str(files("orangeqs.juice.dashboard"))
    env = Environment(
        loader=FileSystemLoader(base_dir), autoescape=select_autoescape("html")
    )
    template = env.get_template("base_juice.html")

    # Set template and variables for Bokeh document
    doc.template = template
    merged_template_variables = dict(template_variables)
    merged_template_variables["content"] = None
    merged_template_variables.setdefault("page_title", doc.title)
    doc.template_variables.update(merged_template_variables)
    doc.theme = BOKEH_THEME

    # Store background tasks to prevent them from being garbage collected
    _background_tasks = set()

    def _on_session_destroyed(sc: SessionContext) -> None:
        if "plotmon_app" in _singleton:
            task = asyncio.create_task(
                _singleton["plotmon_app"].on_session_destroyed(sc)
            )
            _background_tasks.add(task)
            task.add_done_callback(_background_tasks.discard)

    doc.on_session_destroyed(_on_session_destroyed)
