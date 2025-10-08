import logging
import threading
import time
from bokeh.server.server import Server
from bokeh.application import Application

import numpy as np

from quantify.visualization.plotmon.plotmon_app import PlotmonApp
from quantify.visualization.plotmon.caching.in_memory_cache import InMemoryCache
from quantify.data.handling import set_datadir

from quantify.measurement.client import MeasurementClient
from quantify.measurement.services.ui_tool import QuantifyUI
from docs.source.tutorials.qcodes_local_mocks import MockTransmon
    
# Set logging to info
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

def main() -> None:
    device = MockTransmon("dev")

    set_datadir('./')
    ui = QuantifyUI()
    client = MeasurementClient("default_source", ui_tool=ui)
    time.sleep(10)

    client.settables([device.flux_bias, device.drive_amp])
    client.setpoints_grid([np.linspace(0, 2, 50), np.linspace(0, 1, 50)])
    client.gettables([device.T1, device.frequency])

    client.run("MockTransmon Test")
    time.sleep(2)
    client.run("MockTransmon Test")
    while True:
        time.sleep(5)

if __name__ == "__main__":
    main()