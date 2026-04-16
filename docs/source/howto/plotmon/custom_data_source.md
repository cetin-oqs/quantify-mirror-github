# Custom Data Sources


```{admonition} Note
:class: important
This documentation is only applicable to **OrangeQS Juice systems**. Ensure you are working on an OrangeQS Juice platform before proceeding.
```

```{admonition} Prerequisite
:class: warning
The extension `orangeqs_juice_ext.device_and_instruments` **must be installed** to use these features.
```

You can create your own data source and stream data live to Plot Monitor using the Juice extension API.

## Overview

To connect your own data source (other than `MeasurementControl`) to Plot Monitor:

- Implement a publisher that sends messages in the Plot Monitor format.
- Use the Plot Monitor dashboard to visualize your data in real time.

## Message Types

Plot Monitor expects messages to follow specific schemas.
These are defined in {mod}`~quantify.visualization.plotmon.utils.communication` and include:

- {class}`~quantify.visualization.plotmon.utils.communication.PlotmonConfig`
- {class}`~quantify.visualization.plotmon.utils.communication.StartExperimentMessage`
- {class}`~quantify.visualization.plotmon.utils.communication.StopExperimentMessage`
- {class}`~quantify.visualization.plotmon.utils.communication.UpdateDataMessage`
- {class}`~quantify.visualization.plotmon.utils.communication.Message`

:::{admonition} Important
:class: important

You must send a {class}`~quantify.visualization.plotmon.utils.communication.PlotmonConfig` message **first** to configure the graph layout in Plot Monitor.
After that, use {class}`~quantify.visualization.plotmon.utils.communication.StartExperimentMessage` to start an experiment, {class}`~quantify.visualization.plotmon.utils.communication.UpdateDataMessage` to update a specific graph, and {class}`~quantify.visualization.plotmon.utils.communication.StopExperimentMessage` to end the experiment.
:::

:::{admonition} Note
:class: note

**Juice integration:**
When sending messages to Plot Monitor using Juice, you must wrap your message using the `orangeqs.juice_ext.device_and_instruments.plotmon.schemas.PlotmonMessageEvent` class before publishing.
This ensures your message is compatible with the Juice event system and routed correctly.
:::


## How the Example Works

The code block below demonstrates how to implement a custom data source that streams all supported message types to Plot Monitor. You can adapt this to any backend, simulation, or data pipeline.

With the addition of `PlotmonUI`, you can now directly connect your custom data source to the Plotmon user interface. The `PlotmonUI` class provides methods to register your data source and update the UI in real time, making it easier to visualize and interact with your experiment data.

---

## Example: Standalone Data Source Publisher

Below is an example of a minimal custom data source that streams all supported message types to Plot Monitor.
You can adapt this to any backend, simulation, or data pipeline.

```python
import asyncio
import time
from orangeqs.juice.client.pubsub import publisher_async
from orangeqs.juice_ext.device_and_instruments.plotmon.schemas import PlotmonMessageEvent
from quantify.visualization.plotmon.utils.communication import (
    PlotmonConfig, StartExperimentMessage, StopExperimentMessage,
    UpdateDataMessage, Data, Message, CommandType
)

from orangeqs.juice_ext.device_and_instruments.measurement_control.measurement_control import PlotmonUI

def stream_to_plotmon():
    # 1. Instatiate helper tool which sends data to Plot Monitor
    ui = PlotmonUI()
    ui.init("client")
    # 2. Send PlotmonConfig to configure the graph layout
    plotmon_config = PlotmonConfig(
        title="My experiment",
        data_source_name="client",
        graph_configs=[
            [{"plot_name": "my_plot", "type": "1d", "xlabel": "x", "ylabel": "y"}]
        ]
    )
    msg_config = Message(
        event=plotmon_config,
        timestamp=str(time.time()),
    )
    ui.callback(msg_config)

    # 3. Send StartExperimentMessage to start the experiment
    start_msg = StartExperimentMessage(
        data_source_name="client",
        tuid="unique-experiment-id"
    )
    msg_start = Message(
        event=start_msg,
        timestamp=str(time.time()),
    )
    ui.callback(msg_start)

    # 4. Send UpdateDataMessage to update a specific graph
    for i in range(10):
        update_msg = UpdateDataMessage(
            data_source_name="client",
            tuid="unique-experiment-id",
            plot_name="my_plot",
            data=Data(
                sequence_ids=[i],
                tuid=["unique-experiment-id"],
                x=[i],
                y=[i**2]

            ),
        )
        msg_update = Message(
            event=update_msg,
            timestamp=str(time.time()),
        )
        ui.callback(msg_update)
        time.sleep(1)
    # 5. Send StopExperimentMessage to end the experiment
    stop_msg = StopExperimentMessage(
        data_source_name="client",
        tuid="unique-experiment-id"
    )
    msg_stop = Message(
        event=stop_msg,
        timestamp=str(time.time()),
    )
    ui.callback(msg_stop)

stream_to_plotmon()
```

## How It Works

- Using `PlotmonUI` create a helper class that can send messages to Plot Monitor.
- `PlotmonUI` first has to be initialized with a data source name.
- Use `PlotmonUI.callback()` to send data over to Plot Monitor.
- You must first send a {class}`~quantify.visualization.plotmon.utils.communication.PlotmonConfig` message to define the graph layout.
- Use {class}`~quantify.visualization.plotmon.utils.communication.StartExperimentMessage` to signal the start of an experiment.
- Use {class}`~quantify.visualization.plotmon.utils.communication.UpdateDataMessage` to update a specific graph with new data.
- Use {class}`~quantify.visualization.plotmon.utils.communication.StopExperimentMessage` to signal the end of the experiment.
- **All messages must be wrapped in `orangeqs.juice_ext.device_and_instruments.plotmon.schemas.PlotmonMessageEvent` before publishing.**
- The Plot Monitor dashboard will display your data as it arrives.

Once again, see the full user guide of Plot Monitor on [Quantify](https://quantify-os.gitlab.io/quantify/dev/howto/plotmon/index.html).

Add your new data source to the Plot Monitor dashboard to see your data live!
