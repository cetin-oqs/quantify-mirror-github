# Technical Architecture

Primary guide: {doc}`index`

This page summarizes implementation structure and runtime flow.

## Layering

Instrument Monitor is organized into three layers:

1. Ingestion: discovery, callback ingestion, warmup polling
2. State: thread-safe storage and change buffering
3. UI: Bokeh document, widgets, and redraw gating

## Runtime Flow

```text
QCoDeS Parameters
  -> global on-set callback
  -> SnapshotPoller event queue
  -> InstrumentDiscovery / StateStore
  -> InstrumentMonitorApp periodic update (~333 ms)
  -> Bokeh UI (table + tree + logs)
```

Warmup behavior:

- Poller performs snapshot passes to seed initial state.
- After warmup, updates are callback-driven deltas.

## Core Modules

- `server.py`: start/stop lifecycle, background thread, monitor handle
- `app.py`: Bokeh document construction and periodic gated updates
- `poller.py`: warmup snapshots + callback event draining
- `callbacks.py`: maps `ParameterBase` set events into `Reading`
- `discovery.py`: instrument discovery and state delegation
- `state_store.py`: thread-safe readings map + recent-change ring buffer
- `snapshot_parser.py`: snapshot-to-reading transformation
- `parameter_setter.py`: UI value-set resolution/coercion
- `ui.py`: high-level UI controller
- `ui_layout.py`: layout/widget builders
- `ui_js.py`: client-side listeners (focus/scroll/viewport fit)
- `components/`: table/tree/log/theme rendering helpers

## Discovery Model

`discover_instruments()` uses a three-part sequence each pass:

1. `Station.default.components`
2. `Instrument` subclass `instances()` aggregation
3. GC augmentation scan for additional live objects

## Threading Model

- Bokeh server runs in a dedicated background thread.
- Poller runs in a dedicated background thread.
- State access is synchronized in `StateStore`.
- UI updates run on Bokeh document callbacks.

## Update Gating

To avoid disruptive redraws during interaction, UI updates are skipped while:

- filter/value input is focused,
- table is being scrolled,
- short interaction lock window is active.

## Public Extension Points

- UI server: `launch_instrument_monitor(...)`
- Streaming consumers: `start_instrument_monitor_stream(handler, ...)`
- App composition: dependency injection via `create_bokeh_app(...)`

## Operational Notes

- For remote browser access, configure `host`, `port`, and `websocket_origins`.
- Keep one monitor/stream topology conservative per process when sharing the
  global callback path.

## Related Docs

- [Configuration](configuration.md)
- [Streaming](streaming.md)
- [Integration](integration.md)
