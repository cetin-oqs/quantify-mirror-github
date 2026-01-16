# Getting Started

Plotmon can be launched in two main ways, depending on your workflow and integration needs. This guide explains both approaches: launching Plotmon directly from Measurement Control, and running Plotmon as a standalone server.

---

## 1. Launching Plotmon via Measurement Control

If you are using the Quantify Measurement Control framework, you can start Plotmon directly by calling `.attach_plotmon()` to your instance of `MeasurementControl` object.

**Example:**

```python
from qunatify.app.measurnment_control import MeasurementControl

meas_ctrl = MeasurementControl("meas_ctrl")
meas_ctrl.attach_plotmon()
```

- This will give you a link that leads to the Plotmon browser page.
- The dashboard will update in real time as your experiment progresses.

---

## Next Steps

- For details on configuring plots and layouts, see [Customizing Graphs](graphs) and [Layouts](layouts).
- To learn about the command protocol, see [Commands](communication.md).

---
