# Juice

```{admonition} Note
:class: important
This documentation is only applicable to **OrangeQS Juice systems**. Ensure you are working on an OrangeQS Juice platform before proceeding.
```

This page explains what Juice is and how it can integrate Quantify.
```{figure} ../../images/juice_logo_landscape.svg
:alt: Juice logo
:width: 200px
:align: center
:target: https://orangeqs.com/products/orangeqs-juice/
```

Juice is a purpose-built open-source operating system designed to empower quantum laboratories with a seamless and intuitive environment for managing their test setups. It enables users to monitor and control their lab infrastructure in real time, while also offering a flexible framework and graphical user interface (GUI) for integrating custom code.

To learn more about Juice, check out the [documentation](https://docs.orangeqs.com/juice/core/) or connect with other users and developers in the [Juice community](https://community.orangeqs.com/)!

## Installation
To install Quantify within a Juice environment, follow the steps described in [Package Installation](https://docs.orangeqs.com/juice/core/dev/tutorials/getting-started/first-steps.html#installing-juice-extensions-and-python-packages). If you are developing on Quantify and would like to do an editable install of Quantify, follow the steps described in [Editable Install](https://docs.orangeqs.com/juice/core/dev/tutorials/basics/installing-editable-package.html).

There are three GUI elements specific to quantify that can be viewed on a Juice dashboard.

## Plotmon

[Plotmon](../plotmon/intro.md) is a live visualization tool introduced by quantify. To use Plotmon within a
Juice environment, follow the steps below.

First, ensure that your experiment uses MeasurementControl. Enable Plotmon with `meas_ctrl.attach_plotmon()` before running an experiment with `meas_ctrl.run(...)`. Try it out with the example code below, which simulates a measurement by generating a sine wave signal. Once the run starts, open the Plot Monitor dashboard page to see live updates.

```python
from pathlib import Path
import numpy as np
from qcodes import ManualParameter, Parameter

import quantify.data.handling as data_handling
from quantify.juice.measurement_control.measurement_control import Measurement_Control

data_handling.set_datadir(Path.home() / "shared" / "data" / "quantify")

meas_ctrl = MeasurementControl("my_ctrl")

# -------- Enable Plot Monitor --------
meas_ctrl.attach_plotmon()
# ----------------------------------

x_param = ManualParameter(name="x", label="X", unit="s")
signal = Parameter(
    name="signal", label="Signal", unit="V", get_cmd=lambda: np.sin(x_param())
)

meas_ctrl.settables([x_param])
meas_ctrl.setpoints(np.linspace(0, 1, 51))
meas_ctrl.gettables(signal)
meas_ctrl.run("monitor_demo")
```

Once the run starts, open the Plot Monitor dashboard page to see live updates.

## Insmon

[Insmon](../instrument-monitor/index.md) is a live visualization tool for QCoDeS instruments. To use Insmon within a
Juice environment, follow the steps below.


Run this in your Juice service or notebook:

```python
from quantify.juice.insmon import InstrumentMonitorPublisher

InstrumentMonitorPublisher().start()
```

After starting, open the Instrument Monitor dashboard page to view live instrument status updates.

## Experiment Browser

The experiment browser is a convenience tool that allows the user to obtain the overview of all datasets.
This is automatically set up on installation of quantify within a Juice environment. Currently, the path of the files where the datasets are stores is not configurable. This will be updated in the upcoming releases to be made configurable.

Given below is an example screenshot of how the dashboard components would look like within a Juice environment.

```{figure} ../../images/juice-dashboard.png
:align: center
:width: 800
```
This section also includes -

1. Explanation on technical implementation of Plotmon within a Juice environment
2. Adding custom data sources as input for Plotmon within a Juice environment

```{toctree}
:maxdepth: 1

juice-plotmon
custom-data-source
```
