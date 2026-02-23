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

## Lifecycle Best Practices

- Use context manager for automatic cleanup when practical.
- Stop monitor explicitly in long-lived sessions.
- Keep monitor and stream count conservative in one Python process.

## Next Steps

- [Configuration](configuration.md)
- [Streaming](streaming.md)
- [Technical architecture](technical-architecture.md)
