# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
The module sets up and runs a Bokeh server for the Plotmon application,
 handling incoming messages via ZMQ.
"""

from datetime import datetime
import logging

from quantify.visualization.plotmon.caching.base_cache import BaseCache
from quantify.visualization.plotmon.caching.experiment_store import ExperimentStore
from quantify.visualization.plotmon.plotmon_app import PlotmonApp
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
    event_type = msg.event.event_type
    match event:
        case StartExperimentMessage():
            store = ExperimentStore(cache, event.data_source_name)
            now = handler.get_current_timestamp()
            store.log_experiment(now, event.tuid, ExperimentState.STARTED)
            handler.add_event_next_tick(event_type, event.tuid)
        case StopExperimentMessage():
            store = ExperimentStore(cache, event.data_source_name)
            now = handler.get_current_timestamp()
            store.log_experiment(now, event.tuid, ExperimentState.FINISHED)
            handler.add_event_next_tick(event_type, event.tuid)
        case UpdateDataMessage():
            store = ExperimentStore(cache, event.data_source_name)
            plot_name = event.plot_name
            data = event.data
            dump = data.model_dump(exclude={"sequence_ids"}).items()
            points = {
                seq_id: {key: value[i] for key, value in dump}
                for i, seq_id in enumerate(data.sequence_ids)
            }
            store.add_points(event.tuid, plot_name, points)
            store.set_last_updated(event.tuid, msg.timestamp)
            handler.enqueue_data(
                plot_name,
                event.tuid,
                {
                    **data.model_dump(exclude={"sequence_ids"}),
                    "timestamp": [datetime.fromisoformat(msg.timestamp)],
                },
            )
        case PlotmonConfig():
            store = ExperimentStore(cache, event.data_source_name)
            if handler.current_index != -1:
                cache.save(index=handler.current_index)
            index = cache.save()
            handler.current_index = index

            handler.titles[index] = event.title

            cache.clear()
            store.set_config(event)
            handler.add_event_next_tick(event_type, event)
        case _:
            logging.warning("Unknown message type: %s", type(event))
