# Configuration

Primary guide: {doc}`index`

This page covers runtime knobs for `launch_instrument_monitor(...)`.

## Launch Parameters

```python
from quantify.visualization.instrument_monitor import launch_instrument_monitor

handle = launch_instrument_monitor(
    host="localhost",
    port=None,
    open_browser=True,
    log_level="INFO",
    websocket_origins=None,
    set_value_handler=None,
)
```

### `host` (default: `"localhost"`)

Server bind address.

- `"localhost"`: local-only access.
- `"0.0.0.0"`: bind all interfaces (network-exposed).

### `port` (default: `None`)

Server port. `None` picks a free local port.

### `open_browser` (default: `True`)

Open the monitor URL in your default browser on startup.

### `log_level` (default: `"INFO"`)

Supported values: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`.

### `websocket_origins` (default: `None`)

Optional extra websocket origins (host/IP + port) to allow browser sessions
when they connect through names different from `host`.

Example:

```python
launch_instrument_monitor(
    host="0.0.0.0",
    port=5007,
    open_browser=False,
    websocket_origins=[
        "192.168.1.100:5007",
        "lab-pc.local:5007",
    ],
)
```

### `set_value_handler` (default: `None`)

Optional callable that overrides how inline UI edits are applied.

- Signature: `(full_name: str, raw_value: str, current_value: object) -> tuple[bool, str]`
- `full_name` uses the dotted path shown in the UI, for example `qrm.rf.out0.offset`.
- Return `(True, "...")` for success or `(False, "...")` to surface a user-facing error.

If omitted, Instrument Monitor writes directly to the local QCoDeS parameter.

## Ingestion Parameters

```python
handle = launch_instrument_monitor(
    warmup_total_passes=5,
    warmup_interval_s=1.0,
    event_batch_limit=10000,
)
```

A value outside the ranges below raises `pydantic.ValidationError` from
`launch_instrument_monitor`, and nothing is started.

### `warmup_total_passes` (default: `5`)

Number of snapshot passes before callback-only mode. Must be at least `1`.

- Increase when startup snapshots are incomplete.
- Decrease when startup latency matters more.

### `warmup_interval_s` (default: `1.0`)

Delay between warmup passes in seconds. Must not be negative.

- Increase for slower instruments.
- Decrease for faster startup convergence.

### `event_batch_limit` (default: `10000`)

Maximum readings handed to the monitor per poll tick. Must be at least `1`.
While waiting, each parameter keeps only its latest value, so the backlog never
grows beyond the number of parameters.

- Increase to catch up faster when more parameters than this change between two
  polls. Repeated sets of the same parameter do not need it: only the latest
  value of each is kept.
- Decrease for smaller batches per tick.

## Practical Profiles

```python
# Fast startup
launch_instrument_monitor(warmup_total_passes=2, warmup_interval_s=0.5)

# More than 10000 parameters change between two polls
launch_instrument_monitor(event_batch_limit=50000)

# Smaller batches per tick
launch_instrument_monitor(event_batch_limit=2000)
```

## Programmatic Control

```python
monitor = launch_instrument_monitor(open_browser=False)

print(monitor.url)
print(monitor.running)

# Optional blocking wait
# monitor.wait()

monitor.stop(timeout=5.0)
```

## Next Steps

- [Streaming integration](streaming.md)
- [Usage patterns](integration.md)
- [Architecture details](technical-architecture.md)
