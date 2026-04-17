(instrument-monitor)=

# Instrument Monitor

Live dashboard for QCoDeS instruments and parameter values.

Instrument Monitor is designed to be low-overhead: it performs a short snapshot
warmup, then switches to callback-driven updates.

## Quick Start

```python
from quantify.visualization.instrument_monitor import launch_instrument_monitor

handle = launch_instrument_monitor(
    host="localhost",
    port=None,          # auto-select free port
    open_browser=True,
    log_level="INFO",
)

print(handle.url)
# ... run experiments ...
# Select a parameter row in the UI to edit its value inline.
handle.stop()
```

## UI Surface

- **Current State of Instruments**: filterable/expandable parameter table with inline value setting.
- **Hierarchy Explorer**: tree view of instrument, module, and parameter structure.
- **Parameter Edit Logs**: history of set attempts (old/new value, status, message).

## Launch API

`launch_instrument_monitor(...)` accepts:

- `host: str = "localhost"`
- `port: int | None = None`
- `open_browser: bool = True`
- `log_level: str = "INFO"`
- `websocket_origins: list[str] | None = None`
- `warmup_total_passes: int = 5`
- `warmup_interval_s: float = 1.0`
- `event_batch_limit: int = 10000`
- `set_value_handler: Callable[[str, str, object], tuple[bool, str]] | None = None`

For remote access (`host="0.0.0.0"`), pass browser-visible origins via
`websocket_origins=["<host-or-ip>:<port>", ...]`.

By default, inline edits use the local QCoDeS setter. Use
`set_value_handler` when UI writes should be validated, queued, or forwarded to
another control layer.

## Editing Parameter Values

Select a parameter row in **Current State of Instruments** to populate the value
editor, enter a new value, and click **Apply**.

- Quantify parses the text using the current parameter value as a type hint.
- Successful and failed writes are both recorded in **Parameter Edit Logs**.
- Custom handlers receive the dotted parameter path shown in the UI, for example
  `cluster.module.parameter`.

```python
from quantify.visualization.instrument_monitor import launch_instrument_monitor


def queue_write(full_name: str, raw_value: str, current_value: object) -> tuple[bool, str]:
    # Replace this with your RPC, queue, permission check, or scheduler hook.
    _ = (full_name, raw_value, current_value)
    return True, f"Queued write for {full_name}."


handle = launch_instrument_monitor(
    open_browser=False,
    set_value_handler=queue_write,
)
```

## Streaming API

Use `start_instrument_monitor_stream(handler, ...)` to consume updates without UI.

```python
from quantify.visualization.instrument_monitor import start_instrument_monitor_stream


def on_update(update):
    # update.mode: "snapshot" | "delta"
    # update.readings: list[Reading]
    # update.change_events: list[ChangeEvent]
    # update.current_state(): latest full state
    pass


stream = start_instrument_monitor_stream(on_update)
# ... run experiments ...
stream.stop()
```

## Notes

- UI redraws are gated during active typing/scrolling.
- Parameter identity is preserved as both:
  - display: `instrument.submodule.parameter`
  - canonical: `instrument_submodule_parameter`

## Further Reading

- {doc}`intro`
- {doc}`getting-started`
- {doc}`configuration`
- {doc}`streaming`
- {doc}`integration`
- {doc}`technical-architecture`

```{toctree}
:hidden:

intro
getting-started
configuration
streaming
integration
technical-architecture
juice-instrument-monitor
```
