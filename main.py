import threading
import time
from bokeh.server.server import Server
from bokeh.application import Application

import numpy as np

from quantify.visualization.plotmon.plotmon_app import PlotmonApp
from quantify.visualization.plotmon.caching.in_memory_cache import InMemoryCache
from quantify.visualization.plotmon.plotmon_server import process_message
from quantify.data.handling import set_datadir

from quantify.measurement.client import MeasurementClient
from docs.source.tutorials.qcodes_local_mocks import MockTransmon

def get_plotmon_handler_and_cache() -> tuple[PlotmonApp, InMemoryCache]:
    """Create and return a PlotmonApp handler and its associated cache."""
    plotmon_cache = InMemoryCache()
    plotmon_app = PlotmonApp(
        cache=plotmon_cache,
        data_source_name="default_source",
    )

    # Create Server and launch it on another thread
    PORT = 5006 
    application = Application(plotmon_app)
    server = Server({"/": application}, port=PORT)
    print(f"Starting Bokeh server on http://localhost:{PORT}")

    def _server_start() -> None:
        server.start()
        server.io_loop.start()

    thread = threading.Thread(target=_server_start, daemon=True)
    thread.start()

    return plotmon_app, plotmon_cache, thread

def main() -> None:
    app, cache, thread = get_plotmon_handler_and_cache()
    device = MockTransmon("dev")

    callback = lambda m, h=app, c=cache: process_message(m, h, c)
    set_datadir('./')
    client = MeasurementClient("default_source", callback=callback)
    time.sleep(1)

    client.settables([device.flux_bias, device.drive_amp])
    client.setpoints_grid([np.linspace(0, 2, 50), np.linspace(0, 1, 25)])
    client.gettables([device.T1, device.frequency])

    client.run("MockTransmon Test")
    time.sleep(2)
    client.run("MockTransmon Test")
    while thread.is_alive():
        time.sleep(1)

if __name__ == "__main__":
    main()