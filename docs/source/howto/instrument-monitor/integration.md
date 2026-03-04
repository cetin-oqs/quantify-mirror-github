# Integration Examples

Primary guide: {doc}`index`

## QCoDeS Station Integration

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

## Jupyter Notebook Pattern

```python
from quantify.visualization.instrument_monitor import launch_instrument_monitor

monitor = launch_instrument_monitor(open_browser=False)
print(monitor.url)
# Use the URL in a browser tab
# ... notebook cells ...
monitor.stop()
```

Optional clickable link:

```python
from IPython.display import HTML, display

display(HTML(f'<a href="{monitor.url}" target="_blank">Open Instrument Monitor</a>'))
```

## Headless / Remote Host Pattern

```python
monitor = launch_instrument_monitor(
    host="0.0.0.0",
    port=5007,
    open_browser=False,
    websocket_origins=["192.168.1.100:5007"],
)
```

## Custom Write Routing

Use `set_value_handler` when the UI should not write directly to the local
QCoDeS parameter, for example when writes must go through a queue, RPC layer, or
additional permission checks.

```python
from quantify.visualization.instrument_monitor import launch_instrument_monitor


def request_remote_write(
    full_name: str, raw_value: str, current_value: object
) -> tuple[bool, str]:
    # Replace with your transport or validation layer.
    _ = (full_name, raw_value, current_value)
    return True, f"Submitted {full_name}."


monitor = launch_instrument_monitor(
    open_browser=False,
    set_value_handler=request_remote_write,
)
```

## Lifecycle Best Practices

- Use context manager for automatic cleanup when practical.
- Stop monitor explicitly in long-lived sessions.
- Keep monitor and stream count conservative in one Python process.

## Next Steps

- [Configuration](configuration.md)
- [Streaming](streaming.md)
- [Technical architecture](technical-architecture.md)
