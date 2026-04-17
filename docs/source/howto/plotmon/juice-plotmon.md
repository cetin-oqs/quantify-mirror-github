(di-juice-plotmon)=
# Start Plot Monitor in Juice

```{admonition} Note
:class: important
This documentation is only applicable to **OrangeQS Juice systems**. Ensure you are working on an OrangeQS Juice platform before proceeding.
```

```{admonition} Prerequisite
:class: warning
The extension `orangeqs_juice_ext.device_and_instruments` **must be installed** to use these features.
```

If your experiment uses MeasurementControl, enable Plot Monitor with `meas_ctrl.attach_plotmon()` before running an experiment with `meas_ctrl.run(...)`. Try it out with the example code below, which simulates a measurement by generating a sine wave signal. Once the run starts, open the Plot Monitor dashboard page to see live updates.

```python
from pathlib import Path
import numpy as np
from qcodes import ManualParameter, Parameter

import quantify.data.handling as data_handling
from orangeqs.juice_ext.device_and_instruments.measurement_control.measurement_control import MeasurementControl

data_handling.set_datadir(Path.home() / "juice-data")

meas_ctrl = MeasurementControl("my_ctrl")

# -------- Enable Plot Monitor --------
meas_ctrl.attach_plotmon()
# ----------------------------------

x_param = ManualParameter(name="x", label="X", unit="s")
signal = Parameter(name="signal", label="Signal", unit="V", get_cmd=lambda: np.sin(x_param()))

meas_ctrl.settables([x_param])
meas_ctrl.setpoints(np.linspace(0, 1, 51))
meas_ctrl.gettables(signal)
meas_ctrl.run("monitor_demo")
```

Once the run starts, open the Plot Monitor dashboard page to see live updates.
