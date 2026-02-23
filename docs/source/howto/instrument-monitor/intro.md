# What is Instrument Monitor?

Primary guide: {doc}`index`

Instrument Monitor is a live dashboard for QCoDeS instrument parameters.
It is intended for runtime observability and manual parameter control during
experiments.

## Core Capabilities

- Automatic instrument discovery from active QCoDeS objects.
- Live parameter updates after a short warmup snapshot phase.
- Two synchronized views:
  - current-state table
  - hierarchy explorer tree
- Inline parameter set operations with result logs.
- Non-blocking server launch via background thread.

## Typical Use Cases

- Verify instrument initialization and parameter values at runtime.
- Track changing parameters during calibration/debug sessions.
- Apply manual parameter updates with immediate feedback.
- Keep a lightweight audit trail of set attempts in the UI.

## Instrument Monitor vs Plotmon

| Aspect | Instrument Monitor | Plotmon |
|---|---|---|
| Focus | Instrument parameter state | Measurement/experiment data |
| Main view | Table + hierarchy tree | Plots |
| Best used for | Debugging, control, inspection | Analysis, trend visualization |

## Minimal Example

```python
from quantify.visualization.instrument_monitor import launch_instrument_monitor

handle = launch_instrument_monitor()
# ... run experiments ...
handle.stop()
```

## Notes

- Warmup uses snapshots; steady-state updates come from callback ingestion.
- UI redraws are gated during active typing/scrolling.

## Next Steps

- [Getting started](getting-started.md)
- [Configuration](configuration.md)
- [Streaming API](streaming.md)
