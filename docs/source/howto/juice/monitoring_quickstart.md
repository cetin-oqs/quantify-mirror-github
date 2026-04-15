(di-monitoring-quickstart)=
# Instrument + Plot Monitor quickstart

```{admonition} Note
:class: important
This documentation is only applicable to **OrangeQS Juice systems**. Ensure you are working on an OrangeQS Juice platform before proceeding.
```

```{admonition} Prerequisite
:class: warning
The extension `orangeqs_juice_ext.device_and_instruments` **must be installed** to use these features.
```

## 1) Start Instrument Monitor

Run this in your Juice service or notebook:

```python
from orangeqs.juice_ext.device_and_instruments.instrument_monitor import InstrumentMonitorPublisher

InstrumentMonitorPublisher().start()
```

After starting, open the Instrument Monitor dashboard page to view live instrument status updates.

## 2) Start Plot Monitor with MeasurementControl

If your experiment uses MeasurementControl, enable Plot Monitor before `run(...)`:

```python
from pathlib import Path
import numpy as np
from qcodes import ManualParameter, Parameter

import quantify.data.handling as data_handling
from orangeqs.juice_ext.device_and_instruments.measurement_control.measurement_control import MeasurementControl

data_handling.set_datadir(Path.home() / "juice-data")

meas_ctrl = MeasurementControl("my_ctrl")
meas_ctrl.attach_plotmon()

x_param = ManualParameter(name="x", label="X", unit="s")
signal = Parameter(name="signal", label="Signal", unit="V", get_cmd=lambda: np.sin(x_param()))

meas_ctrl.settables([x_param])
meas_ctrl.setpoints(np.linspace(0, 1, 51))
meas_ctrl.gettables(signal)
meas_ctrl.run("monitor_demo")
```

Once the run starts, open the Plot Monitor dashboard page to see live updates.

## 3) Common workflow

Use this order in practice:
1. Start Instrument Monitor.
2. Start your measurement with `attach_plotmon()` enabled.
3. Keep Instrument Monitor open for device/instrument health.
4. Keep Plot Monitor open for live experimental data.

## See also

- {doc}`measurement_control/custom_data_source`
- {doc}`run_id_quickstart`
