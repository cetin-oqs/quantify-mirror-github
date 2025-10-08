"""
The module sets up and runs a Bokeh server for the Plotmon application,
 handling incoming messages via ZMQ.
"""

import logging

from bokeh.application import Application
from bokeh.server.server import Server

from quantify.visualization.plotmon.caching.base_cache import BaseCache
from quantify.visualization.plotmon.caching.in_memory_cache import InMemoryCache
from quantify.visualization.plotmon.plotmon_app import PlotmonApp
from quantify.visualization.plotmon.services.message_handler import ZMQMessageHandler
from quantify.visualization.plotmon.utils.commands import ExperimentState
from quantify.visualization.plotmon.utils.communication import (
    Message,
    PlotmonConfig,
    StartExperimentMessage,
    StopExperimentMessage,
    UpdateDataMessage,
)

def process_message(msg: Message, handler: PlotmonApp, cache: BaseCache) -> None:
    """
    Process a received message and update the handler and cache accordingly.
    Uses structural pattern matching on the event type.
    """
    event = msg.event
    event_type = msg.event_type
    match event:
        case StartExperimentMessage():
            experiments = cache.get(f"{event.data_source_name}_experiments") or {}
            now = handler.get_current_timestamp()
            cache.set(
                f"{event.data_source_name}_experiments",
                {**experiments, now: (event.tuid, ExperimentState.STARTED)},
            )
            handler.add_event_next_tick(event_type, event.tuid)
        case StopExperimentMessage():
            experiments = cache.get(f"{event.data_source_name}_experiments") or {}
            now = handler.get_current_timestamp()
            cache.set(
                f"{event.data_source_name}_experiments",
                {**experiments, now: (event.tuid, ExperimentState.FINISHED)},
            )
            handler.add_event_next_tick(event_type, event.tuid)
        case UpdateDataMessage():
            plot_name = event.plot_name
            data = event.data
            old_data = (
                cache.get(f"{event.data_source_name}_{event.tuid}_{plot_name}") or {}
            )
            dump = data.model_dump(exclude={"sequence_ids"}).items()
            for i, seq_id in enumerate(data.sequence_ids):
                data_point = {key: value[i] for key, value in dump}
                old_data[seq_id] = data_point
            cache.set(f"{event.data_source_name}_{event.tuid}_{plot_name}", old_data)
            handler.enqueue_data(
                plot_name, event.tuid, data.model_dump(exclude={"sequence_ids"})
            )
        case PlotmonConfig():
            cache.clear()
            cache.set(f"{event.data_source_name}_config", event.model_dump())
            handler.add_event_next_tick(event_type, event)
        case _:
            logging.warning("Unknown message type: %s", type(event))


if __name__ == "__main__":
    plotmon_cache = InMemoryCache()
    plotmon_app = PlotmonApp(
        cache=plotmon_cache,
        data_source_name="test_source",
    )

    PORT = 5006

    zmq_handler = ZMQMessageHandler()
    zmq_handler.listen(
        lambda m, h=plotmon_app, c=plotmon_cache: process_message(m, h, c)
    )

    application = Application(plotmon_app)
    server = Server({"/": application}, port=PORT)

    print(f"Starting Bokeh server on http://localhost:{PORT}")

    server.start()
    server.io_loop.start()
