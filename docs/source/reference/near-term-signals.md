(near-term-signals)=

# Near-term signals

Near-term signals are continuous-wave (CW) or DC signals configured directly
on an instrument, rather than executed as part of a timed pulse sequence.
Instead of a compiled waveform program, the instrument is simply set to a
fixed configuration, such as a sweep range or a bias level, that holds for
the duration of the experiment.

Because there is no sequence of timed pulses or gates, there is nothing for the
timed-schedule compiler to schedule, a single static configuration cannot be
expressed as a waveform program, so near-term signals given as `cw_kwargs`
bypass the timed-schedule compilation pipeline entirely. They are, however,
still coordinated through the same {class}`~.InstrumentCoordinator` and
{class}`.ScheduleGettable` interface as pulsed experiments. Device elements can
also ask the compiler for static settings with a {class}`.StaticSettings`
operation (see {ref}`static-settings-from-the-compiler`).

Typical use cases include:

- A vector network analyser (VNA) performing a frequency sweep.
- A DC source holding a bias voltage during an experiment.
- Any instrument whose configuration is a simple parameter dict rather than a
  compiled waveform sequence.

```{figure} /images/near_term_signals.svg
:align: center
:name: near_term_signals
:width: 900px

The {class}`.ScheduleGettable` pipeline. The compiler turns the `Schedule`, the
`Device config` and the `Hardware config` (left) into a `CompiledSchedule`, or an empty
`CompiledSchedule` is used when no `schedule_function` is given. Its
`compiled_instructions` field holds the compiled waveform program, and its
`compiled_settings` field (a {class}`.CompiledSettings`) holds the settings compiled
from {class}`.StaticSettings` operations. The evaluated `cw_kwargs` parameter dict, when
given, skips the compiler and is added to `compiled_settings` directly (either field is
empty when nothing fills it). The {class}`~.InstrumentCoordinator` dispatches each field
to the matching per-instrument component (`ICC`) and its `Driver`.
```

## Three execution modes

{class}`.ScheduleGettable` supports three modes depending on which arguments are
provided.

### Timed-only

```python
gettable = ScheduleGettable(
    quantum_device=quantum_device,
    schedule_function=my_schedule_function,
    schedule_kwargs={"port": "q0:res", ...},
)
```

This is the `ScheduleGettable`'s standard behaviour. The schedule is
compiled through the hardware backend and executed by the
{class}`~.InstrumentCoordinator`.

### CW-only

```python
gettable = ScheduleGettable(
    quantum_device=quantum_device,
    cw_kwargs={"q0:res": {"span": 500e6, "center": 2e9, "power": 20}},
    batched=True,
)
```

No schedule is compiled through the hardware backend. An empty
`CompiledSchedule` is still returned, carrying the evaluated `cw_kwargs` under
its `compiled_settings` field. The `cw_kwargs` dict maps **ports** to parameter
dicts, the same way `schedule_kwargs` does. A port is resolved to its physical
instrument through the hardware config's `connectivity` graph, the same
mechanism used to route a pulsed schedule's ports to instrument output
channels, so experiment code never has to name a physical instrument
directly. The resolved instrument name is then matched to its
{class}`InstrumentCoordinatorComponent <.InstrumentCoordinatorComponentBase>`
on the {class}`~.InstrumentCoordinator` (following the `ic_{name}` naming
convention of {func}`.instrument_to_component_name`).

```{note}
This keeps `ScheduleGettable` hardware-agnostic in the same way as
`schedule_kwargs`: user code refers to ports/qubits, and only the hardware
config binds those to a specific physical instrument.

**Status:** for `cw_kwargs`, port-based resolution is the target design; it is
not yet implemented, and `cw_kwargs` is keyed directly by instrument name.
Settings produced by the compiler from {class}`.StaticSettings` operations are
resolved by port (see {ref}`static-settings-from-the-compiler`).
```

### Mixed

```python
gettable = ScheduleGettable(
    quantum_device=quantum_device,
    schedule_function=my_schedule_function,
    schedule_kwargs={"port": "q0:res", "acq_channel": 1, ...},
    cw_kwargs={"q0:res": {"param_a": 1.0}},
)
```

Both a timed schedule and CW settings are provided. Both components are
prepared, started, and their acquisitions merged into the same output dataset.

```{note}
In mixed mode the `acq_channel` values used by the timed schedule and the CW
component **must not overlap**. Assign distinct acquisition channels to each
source to avoid a {exc}`RuntimeError` from
{func}`.check_already_existing_acquisition`.
```

(static-settings-from-the-compiler)=

## Static settings from the compiler

A device element can also ask for static settings itself, so that the decision
is taken during compilation rather than when the {class}`.ScheduleGettable` is
created. Its operation factory returns a {class}`.StaticSettings` operation,
which takes no time and names a port of the device element:

```python
from quantify.operations import StaticSettings

StaticSettings("L1:I", {"integration_time": 20e-3, "acq_channel": 0})
```

During device compilation, the port is resolved through the `connectivity`
graph of the hardware configuration. With the edge
`["current_meter.ch1", "L1:I"]`, the settings end up in the compiled schedule as

```python
compiled_schedule["compiled_settings"]
# {"current_meter": {"ch1": {"integration_time": 0.02, "acq_channel": 0}}}
```

and are passed unchanged to the `prepare()` method of the `ic_current_meter`
component. It receives `{"ch1": {"integration_time": 0.02, "acq_channel": 0}}`,
keyed by instrument port so that one instrument can serve several ports. The
operation stays in the schedule, but its pulse entry is the idle entry of
`IdlePulse(0)`, so it takes no time and no backend plays it.

```{note}
`prepare()` gets its settings in one of two shapes. Settings from
`StaticSettings` arrive keyed by instrument port, as above. Settings from
`cw_kwargs` arrive as the inner dict only, without a port level (see the
`cw_kwargs` format below). Both are plain dicts and the component is not told
which one it got, so write each component for one of the two.
```

A few rules apply. Breaking one raises an error, but not always at the same
step:

- An instrument port can be set by one `StaticSettings` per schedule, and not
  inside a control flow operation, because it is configured once per run and
  gives one value per run. Checked when the schedule is compiled.
- The port must be connected to exactly one instrument port in the
  `connectivity` graph; the legacy dictionary format of `connectivity` is not
  supported. Checked when the schedule is compiled.
- An instrument cannot get settings from both the compiler and `cw_kwargs`.
  Checked by {meth}`~.ScheduleGettable.compile`.
- An instrument cannot get both `compiled_instructions` and `compiled_settings`,
  for example when a `StaticSettings` names a port of the instrument that also
  plays the pulses of the schedule. Checked by
  {meth}`~.InstrumentCoordinator.prepare`, so such a schedule still compiles.
- The `StaticSettings` must have been compiled. Checked by
  {meth}`~.InstrumentCoordinator.prepare`, which raises when a schedule contains
  `StaticSettings` but its `compiled_settings` are empty.

With the qblox-scheduler backend, the compiled instructions of all Qblox
instruments are stored under a single `qblox_scheduler` entry, so the fourth
rule does not catch a `StaticSettings` on a port of a Qblox module. That schedule
fails in {meth}`~.InstrumentCoordinator.prepare` with a {exc}`KeyError` instead,
when the instrument coordinator has no component for the cluster.

The step that compiles `StaticSettings` is one of the default device compilation
passes, and it only compiles them with a hardware configuration. A compilation
without a hardware configuration, without a device configuration, or with a
device configuration that defines its own `compilation_passes` list leaves them
uncompiled. Such a compilation still works, for example to plot the schedule,
and the last rule above catches it when the result is prepared.

## The `cw_kwargs` format

```python
cw_kwargs = {
    "port_name": {
        "key_1": value_1,
        "key_2": value_2,
    }
}
```

- The outer key is a **port** on the quantum device (e.g. `"q0:vna"`) — the
  same port namespace used by `schedule_kwargs`, not a physical instrument
  name. It is resolved to an instrument via the hardware config's
  `connectivity` graph, then to the matching
  {class}`InstrumentCoordinatorComponent <.InstrumentCoordinatorComponentBase>`
  (e.g. instrument `"vna"` → component `"ic_vna"`, following the `ic_{name}`
  naming convention of {func}`.instrument_to_component_name`).
- The inner keys are the **configuration settings** the target instrument
  should be set to (e.g. `"start_frequency"`, `"npts"`, `"power"`). They are
  not interpreted by `ScheduleGettable`: the whole inner dict is forwarded
  verbatim to the component's `prepare()` method, which decides what each key
  means and applies it to the instrument. The accepted keys are therefore
  defined by the component (see below), not by quantify.
- Values that are QCoDeS {class}`~qcodes.instrument.parameter.Parameter`
  instances are evaluated to their current value before being forwarded
  (same behaviour as `schedule_kwargs`).
- Multiple ports (and their instruments) can be targeted simultaneously by
  adding more top-level keys.

````{admonition} Writing an IC component for a CW instrument
:class: note

A CW instrument coordinator component must implement the
{class}`.InstrumentCoordinatorComponentBase` interface:

```python
from typing import Any
import xarray as xr
from quantify.instrument_coordinator.components.base import (
    InstrumentCoordinatorComponentBase,
)


class MyCWComponent(InstrumentCoordinatorComponentBase):

    @property
    def is_running(self) -> bool:
        return False

    def prepare(self, params_config: dict[str, Any]) -> None:
        self.instrument.set_frequency(params_config["frequency"])
        self._params_config = params_config

    def start(self) -> None:
        self.instrument.enable_output()

    def stop(self) -> None:
        self.instrument.disable_output()

    def retrieve_acquisition(self) -> xr.Dataset:
        data = self.instrument.get_trace()
        # The top-level key is the acquisition channel (integer).
        # Use a unique acq_channel to avoid collisions with other components.
        return xr.Dataset({
            0: xr.DataArray(
                data.reshape(1, -1),
                dims=["acq_index_0", "trace_index_0"],
                attrs={"acq_protocol": "SSBIntegrationComplex"},
            )
        })

    def wait_done(self, timeout_sec: int = 10) -> None:
        pass

    def get_hardware_log(self):
        return None
```

Add the component to the {class}`~.InstrumentCoordinator` as usual:

```python
ic.add_component(MyCWComponent(my_cw_instrument))
```

The port(s) this instrument services must also be declared in the hardware
config's `connectivity` graph, so that a `cw_kwargs` port key can be resolved
to `my_cw_instrument` (and from there to `MyCWComponent`) at compile time.
````

## Relevant APIs

### `CompiledSettings`

A {class}`.CompiledSettings` dataclass in
`quantify.instrument_coordinator.components.generic` wraps the CW parameter
dict. It is not passed around as a separate object: it lives under
`CompiledSchedule.compiled_settings`, the CW counterpart to the existing
`CompiledSchedule.compiled_instructions`:

```python
compiled_schedule.compiled_settings
# CompiledSettings({"vna": {"s_params": ["S21"], "npts": 1000}})
```

Note the key here is the **instrument name** (`"vna"`), not a port: compiling
`cw_kwargs` resolves each port key to its instrument via the hardware config's
`connectivity` graph, so `compiled_settings` (like `compiled_instructions`) is
already instrument-resolved by the time it reaches the
{class}`~.InstrumentCoordinator`.

### `ScheduleGettable`

| Argument | Before | After |
|---|---|---|
| `schedule_function` | required | optional (`None`) |
| `schedule_kwargs` | required | optional (`None`) |
| `cw_kwargs` | — | new, optional (`None`) |

Both are optional; if neither is given, `compile()` returns a fully empty
`CompiledSchedule` rather than raising.

`compile()` always returns a single `CompiledSchedule` — never a tuple — in
all three modes:

- **Timed-only** — `compiled_instructions` carries the full compiled program;
  `compiled_settings` is empty, unless the schedule contains
  {class}`.StaticSettings` operations.
- **CW-only** — `compiled_schedule` wraps an empty schedule (a sentinel), so
  `compiled_instructions` is empty; `compiled_settings` carries the evaluated
  `cw_kwargs`.
- **Mixed** — both fields are populated.

`initialize()` passes that single schedule to `IC.prepare()`:

```python
compiled_schedule = self.compile()
instr_coordinator.prepare(compiled_schedule)
```

### `InstrumentCoordinator.prepare()`

```python
def prepare(
    self,
    compiled_schedule: CompiledSchedule,
) -> None:
```

`InstrumentCoordinator` only ever takes a single `CompiledSchedule` — there is
no separate CW argument. The CW settings are read from
`compiled_schedule.compiled_settings`, alongside the existing
`compiled_schedule.compiled_instructions`; each is dispatched to its matching
component.

| Mode | `compiled_instructions` | `compiled_settings` |
|---|---|---|
| Timed-only | populated | empty, unless the schedule contains `StaticSettings` |
| CW-only | empty | populated |
| Mixed | populated | populated |

`start()` and `retrieve_acquisition()` dispatch on the same two fields, always
read off the single `self._compiled_schedule` stored by `.prepare()`.

## Full example: VNA sweep (CW-only)

```python
from quantify import InstrumentCoordinator, QuantumDevice
from quantify.gettables import ScheduleGettable
from quantify.measurement.control import MeasurementControl
from qcodes import ManualParameter
import numpy as np
from quantify.instrument_coordinator.components.rohde_schwarz_znl_vna import (
    VNAInstrumentCoordinatorComponent,
)

# --- setup (done once) ---
ic = InstrumentCoordinator("ic")
ic.add_component(VNAInstrumentCoordinatorComponent(vna))

quantum_device = QuantumDevice("DUT")
quantum_device.instr_instrument_coordinator("ic")

# The hardware config's connectivity graph resolves a port to the "vna"
# instrument (and hence to its IC component), the same way it resolves
# ports for pulsed schedules.
quantum_device.hardware_config(
    {
        "hardware_description": {
            "vna": {"instrument_type": "VNA"},
        },
        "connectivity": {
            "graph": [("q0:res", "vna.input")],
        },
    }
)

meas_ctrl = MeasurementControl("meas_ctrl")

# --- CW measurement ---
start, stop, npts = 4e9, 8e9, 1001

cw_kwargs = {
    "q0:res": {
        "s_params": ["S21"],
        "sweep_type": "Linear",
        "start_frequency": start,
        "stop_frequency": stop,
        "npts": npts,
        "power": -30.0,
        "bandwidth": 1e3,
        "acquisition_type": "DBPhase",
        "electrical_delay": 0,
    }
}

ro_freq = ManualParameter("ro_freq", label="Frequency", unit="Hz")
ro_freq.batched = True

gettable = ScheduleGettable(
    quantum_device=quantum_device,
    cw_kwargs=cw_kwargs,
    batched=True,
)

meas_ctrl.settables(ro_freq)
meas_ctrl.setpoints(np.linspace(start, stop, npts))
meas_ctrl.gettables(gettable)
dataset = meas_ctrl.run("VNA S21 sweep")
```

```{admonition} Background
:class: dropdown

Prior to this feature, `ScheduleGettable` required a `schedule_function` and
`schedule_kwargs` and always produced a `CompiledSchedule`. This model was
insufficient for experiments driven entirely or partially by continuous-wave
signals. The `cw_kwargs` argument and the `CompiledSettings` abstraction,
stored under `CompiledSchedule.compiled_settings`, decouple instrument
configuration from the timed-schedule compilation pipeline, enabling all three
modes above without changing the existing pulsed-experiment interface or the
single-argument `InstrumentCoordinator.prepare()` signature.
```
