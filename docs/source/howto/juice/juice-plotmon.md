# Plotmon - Technical Implementation

```{admonition} Note
:class: important
This documentation is only applicable to **OrangeQS Juice systems**. Ensure you are working on an OrangeQS Juice platform before proceeding.
```

This page describes the inner workings of the Plot Monitor integration in Juice, along with the key design decisions behind it.


## Overview

The Plot Monitor in Juice extends the basic plot monitor implementation from `quantify` by adopting a new design philosophy: instead of running the frontend and backend in the same process, they now operate in separate processes. Communication between them is handled via a publisher-subscriber pattern, and both are initialized through a globally accessible state representation of recent experiments. This architecture keeps the frontend in sync with the backend, and the frontend is fully decoupled from the backend implementation. For more details, see [Custom Data Sources](custom-data-source.md).

```{admonition} Only one tab is live
:class: note
The Plot Monitor shows live data in one browser tab at a time. The live tab is the tab that you opened or reloaded last. The previous tab shows the message "This tab is no longer active. Please reload to view experiment data." Reload that tab to make it the live tab again.
```


The technical implementation is discussed in three parts: the backend, the frontend, and their communication.


## Backend Implementation

Below is a backend-agnostic description of the implementation, as currently realized in {class}`~.MeasurementControl`. This approach can be easily adapted to other backend systems if needed.


### 1. Caching the Data

Juice introduces a significant improvement in how data is transmitted to the frontend: caching previous experimental data. This ensures that when a new user subscribes to the Plot Monitor, they have access to the current and recent experiments, not just live updates. Without this, users would miss the full history of ongoing experiments.

The cache implementation works as follows:
* The backend registers new data availability from experiments, placing it into an asynchronous queue for further processing.
* The cache periodically retrieves new data, updates its experiment message history, and saves this to disk. This disk location is accessible by all service containers running the frontend.
* The cache sends a signal (Juice Event) to all subscribers, containing metadata about the snapshot—such as the timestamp and the location of the snapshot file within the shared volume.

The experiment message history is represented by the class {class}`~.PlotmonRepresentation`, which maintains a chronological list of recent experiments and their messages. The metadata is stored and transmitted using the class {class}`~.PlotmonRepresentationEvent`.


### 2. Communication

Backend and frontend communicate via Juice Events, using a publisher-subscriber pattern for seamless inter-process communication. The backend publishes events containing metadata about new snapshots, while the frontend subscribes to these events to update its state and fetch new data as needed.

The backend sends new data to the frontend as soon as it is available. However, metadata is sent only periodically—whenever a new representation is successfully created and saved to disk. This periodic metadata update also serves as a heartbeat, indicating to the frontend that the backend is active and running.


### 3. Data Subscription

When a user opens the Plot Monitor dashboard, they are subscribed to two types of events:
* **Small delta updates:** Sent by the backend whenever new data is available, containing only the new data since the last update.
* **Metadata updates:** Provide metadata for full synchronization between frontend and backend, sent whenever a new representation is available.

Initially, the frontend has no data and remains in standby mode until it receives the first metadata update. This update includes the location of the representation file. The frontend then fetches the data from this file, updates its state, and enables the reception of delta updates to stay current. After this initial synchronization, the system no longer processes further metadata updates.


### 4. Frontend Caching

Full synchronization between backend and frontend can be resource-intensive, as it involves fetching, decoding, and updating the state with all past delta updates. To optimize this, the frontend implements its own caching mechanism. It creates a singleton cache that persists across page refreshes, storing the current state of the Plot Monitor app. As a result, users can load the dashboard almost instantly with the latest experiment state, and the app will continue to update itself in the background as new data arrives.

The frontend adds new data to the plots point by point. If data arrives faster than the page can show it, the frontend discards the queued points. It then loads the plots again from its cache. The plots show all data, but they update in one step instead of point by point.

The frontend shows the data source that sent the last {class}`~.PlotmonConfig` message.
