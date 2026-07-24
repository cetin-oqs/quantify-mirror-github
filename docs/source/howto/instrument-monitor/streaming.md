# Streaming

Primary guide: {doc}`index`

Use `start_instrument_monitor_stream(...)` to consume instrument updates without
opening the UI.

## Basic Usage

```python
from quantify.visualization.instrument_monitor import start_instrument_monitor_stream


def handler(update):
    print(update.mode, len(update.readings), len(update.change_events))


stream = start_instrument_monitor_stream(handler, poll_interval=0.5)
# ... experiments ...
stream.stop()
```

## Update Contract

Each handler call receives `InstrumentMonitorUpdate` with:

- `mode`: `"snapshot"` during warmup, then `"delta"`
- `readings`: current batch of `Reading`
- `change_events`: current batch of `ChangeEvent`
- `current_state()`: callable returning latest full state

## Common Patterns

### Filtered Processing

```python
def handler(update):
    for event in update.change_events:
        if "qubit" in event.reading.instrument.lower():
            process(event)
```

### Logging

```python
import json


def handler(update):
    for event in update.change_events:
        print(
            json.dumps(
                {
                    "ts": event.ts.isoformat() if event.ts else None,
                    "name": event.reading.full_name,
                    "value": event.reading.value,
                    "unit": event.reading.unit,
                }
            )
        )
```

### Async Offload

```python
import queue
import threading

q = queue.Queue()


def handler(update):
    q.put(update)


def worker():
    while True:
        update = q.get()
        try:
            process(update)
        finally:
            q.task_done()


threading.Thread(target=worker, daemon=True).start()
```

## Performance Notes

- Keep handlers fast and non-blocking.
- Filter early when possible.
- Use queues/threads/processes for expensive work.

## Scope

- Streaming API is stable for external consumers.
- No built-in UI plugin/extension interface is defined.

## Next Steps

- [Integration examples](integration.md)
- [Architecture details](technical-architecture.md)
