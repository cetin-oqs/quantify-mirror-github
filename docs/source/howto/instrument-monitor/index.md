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

For remote access (`host="0.0.0.0"`), pass browser-visible origins via
`websocket_origins=["<host-or-ip>:<port>", ...]`.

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
```
