# Getting Started

Primary guide: {doc}`index`

## Prerequisites

Instrument Monitor is included with Quantify.

```bash
pip install quantify
```

## Quick Start

```python
from quantify.visualization.instrument_monitor import launch_instrument_monitor

handle = launch_instrument_monitor()
print(handle.url)
# Select a parameter row in the Current State table to edit it.
# ... run experiments ...
handle.stop()
```

## Recommended with `Station.default`

```python
from qcodes import Station
from quantify.visualization.instrument_monitor import launch_instrument_monitor

station = Station()
# station.add_component(...)
Station.default = station

monitor = launch_instrument_monitor()
# ... experiments ...
monitor.stop()
```

## Context Manager Pattern

```python
from quantify.visualization.instrument_monitor import launch_instrument_monitor

with launch_instrument_monitor() as monitor:
    print(monitor.url)
    # ... experiments ...
```

## Expected UI Sections

- Current State of Instruments (table)
- Hierarchy Explorer (tree)
- Parameter Edit Logs
- Inline value editor for the currently selected parameter row

## Quick Troubleshooting

- Monitor does not start:
  - Try a fixed port, e.g. `launch_instrument_monitor(port=5008)`.
- No instruments shown:
  - Ensure QCoDeS instruments are instantiated and reachable.
  - Prefer setting `Station.default`.
- Browser cannot connect remotely:
  - Set `host="0.0.0.0"` and pass `websocket_origins=["<host>:<port>"]`.

## Next Steps

- [Configuration](configuration.md)
- [Integration](integration.md)
- [Streaming](streaming.md)
