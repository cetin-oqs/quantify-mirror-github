# Measurement Client


The **MeasurementClient** extends [MeasurementControl](measurement-control.ipynb) by providing a flexible layer that hooks into the experimental flow, enabling live data extraction for visualization and monitoring. Originally designed as the data source for [Plotmon](plotmon/intro.md), it implements the messaging format required for seamless integration. Communication with Plotmon is abstracted, making it straightforward to upgrade or switch to different protocols in the future. 

## Getting Started

The usage of **MeasurementClient** is identical to **MeasurementControl**. You can initialize, set up parameters, and run experiments in the same way, with the added benefit of live data communication for visualization.

```python
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import xarray as xr
from qcodes import ManualParameter, Parameter

import quantify.data.handling as dh
from quantify.measurement.client import MeasurementClient

dh.set_datadir(Path.home() / "quantify-data")
meas_client = MeasurementClient("meas_client")

par0 = ManualParameter(name="x0", label="X0", unit="s")
par1 = ManualParameter(name="x1", label="X1", unit="s")
par2 = ManualParameter(name="x2", label="X2", unit="s")
par3 = ManualParameter(name="x3", label="X3", unit="s")
sig = Parameter(name="sig", label="Signal", unit="V", get_cmd=lambda: np.exp(par0()))

meas_client.settables([par0, par1, par2])
meas_client.setpoints_grid([
	np.linspace(0, 1, 4),
	np.linspace(1, 2, 5),
	np.linspace(2, 3, 6),
])
meas_client.gettables(sig)
meas_client.run("demo")

```


After starting your experiment, the console will display the address where [Plotmon](plotmon/intro) is serving the visualization. Open the provided link in your browser to view live data. Note that the port number may vary:

```bash
~/quantify$ Plotmon server started at http://localhost:5006
```