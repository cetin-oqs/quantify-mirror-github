(qblox-scheduler-backend-page)=

# Qblox-scheduler backend

This backend integrates Quantify with [`qblox-scheduler`](https://docs.qblox.com/en/main/products/qblox_scheduler/)
through **direct construction**
(see {ref}`sec-hardware-backends` for how backends work in Quantify).
Quantify compiles gates to pulses. The backend reads the compiled schedule data and
directly builds a `qblox-scheduler` `TimeableSchedule`. `qblox-scheduler` then compiles
pulses to hardware instructions and executes on Qblox clusters.

(qblox-backend-one-picture-summary)=

## One-picture summary

```{mermaid}
flowchart LR
    U[User or application] --> Q[Quantify]
    Q --> DC[Direct construction]
    DC --> H[qblox-scheduler HardwareAgent]
    H --> C[Qblox clusters]
    C --> D[Acquisition data]
    D --> Q
    Q --> R[Results dataset]
```

Read this left to right:

- Experiments are described in Quantify.
- Direct construction builds a `TimeableSchedule` from the compiled schedule data.
- `qblox-scheduler` compiles to hardware instructions and runs on Qblox clusters.
- Data comes back as a standard Quantify dataset.

## Getting started

### Installation

Install the optional extra:

```bash
pip install -e ".[qblox-scheduler]"
```

or install directly:

```bash
pip install --pre "qblox-scheduler>=1.0.0b3"
```

### Hardware configuration

Use this `config_type` in `QuantumDevice.hardware_config`:

```python
"quantify.backends.qblox_scheduler.backend.QbloxSchedulerHardwareCompilationConfig"
```

`QbloxHardwareCompilationConfig` is the base schema - it defines the
`hardware_description`, `hardware_options`, and `connectivity` fields but has no
compilation passes. `QbloxSchedulerHardwareCompilationConfig` extends it by adding a
compilation pass that builds a `TimeableSchedule` and delegates to `qblox-scheduler`.

Users should always use `QbloxSchedulerHardwareCompilationConfig` as their `config_type`.
`QbloxHardwareCompilationConfig` is the base schema and is not meant to be used directly.

```python
quantum_device.hardware_config({
    "config_type": "quantify.backends.qblox_scheduler.backend.QbloxSchedulerHardwareCompilationConfig",
    "hardware_description": {"cluster0": {...}},
    "hardware_options": {...},
    "connectivity": {...},
})
```

:::{warning}
Each cluster entry in `hardware_description` must have an `ip` field.
If it is missing or `None`, `HardwareAgent` falls back to a simulated (dummy)
cluster. The dummy accepts all programming without errors but returns `NaN` for
every acquisition.

When the IP is missing, a `UserWarning` is emitted:
`"Trying to instantiate cluster with ip 'None'. Creating a dummy cluster."`
This is easy to miss if `warnings.filterwarnings("ignore")` is active.
:::

```python
"hardware_description": {
    "cluster0": {
        "instrument_type": "Cluster",
        "ref": "internal",
        "ip": "192.168.0.2",      # without this, all acquisitions return NaN
        "modules": {
            "6": {"instrument_type": "QCM_RF"},
            "12": {"instrument_type": "QRM_RF"},
        },
    },
}
```

### Minimal setup

```python
from quantify.instrument_coordinator import InstrumentCoordinator
from quantify.instrument_coordinator.components import (
    QbloxSchedulerInstrumentCoordinatorComponent,
)

instrument_coordinator = InstrumentCoordinator(
    "instrument_coordinator", add_default_generic_icc=False
)
instrument_coordinator.add_component(
    QbloxSchedulerInstrumentCoordinatorComponent()
)
quantum_device.instr_instrument_coordinator(instrument_coordinator.name)
```

The component auto-creates an instrument named ``'qblox_scheduler'``.
If you pass your own instrument it **must** carry that exact name - a ``ValueError``
is raised otherwise.
The compilation pass stores the execution payload under
``compiled_instructions["qblox_scheduler"]``, and the instrument name must match
this key for the coordinator to route the program correctly.

## Backend implementation

### Responsibility boundary

- **Quantify:**
    - schedule language and operation construction
    - circuit-to-device compilation (gates to pulses)
    - compilation pass orchestration
    - instrument coordinator lifecycle
- **Direct construction** (this module):
    - reads compiled schedule data and builds a `TimeableSchedule` directly
    - converts hardware config to qblox-scheduler format
- **qblox-scheduler:**
    - hardware compilation (pulses to hardware instructions)
    - cluster connection and execution
    - acquisition data retrieval

(qblox-backend-conversion-layer)=

### How the conversion layer works

Quantify and `qblox-scheduler` both represent schedules, operations, and resources -
but they use **different data formats**. The job of `build_timeable_schedule()` is to
read a compiled Quantify schedule and build an equivalent `qblox-scheduler`
`TimeableSchedule` from it.

Think of it as a translator between two languages that describe the same experiment.

**Input:** a Quantify `Schedule` (already compiled from gates to pulses).
**Output:** a `qblox-scheduler` `TimeableSchedule`.

The conversion handles four specific format differences, described below.
Each one is shown with a before (Quantify format) and after (qblox-scheduler format)
example.

#### Step 1: Flatten sub-schedules

**The problem:** Some Quantify operations compile into *nested schedules*. For example,
`Measure("q0")` becomes a sub-schedule that contains a readout pulse and an
acquisition - each as its own inner operation. These sub-schedules can be nested
arbitrarily deep.

While `qblox-scheduler` has its own measure operation and a similar compilation
process, it is much easier to correctly cycle operations on a flattened schedule.
Flattening up front avoids ambiguity and keeps the per-operation logic simple.

**What the code does:** Walk through every schedulable (a named slot in the schedule that
points to an operation) in order. If an operation is itself a schedule (it has its own
`operation_dict` and `schedulables`), recurse into it and pull all inner operations up
to the top level. Labels are prefixed to stay unique.

**Before** (Quantify - nested):

```text
Schedule "my_experiment"
├── schedulable "reset_0" → operation "Reset"
│       pulse_info: [{wf_func: "square", duration: 200e-9, ...}]
└── schedulable "measure_0" → operation "Measure" (sub-schedule)
        ├── schedulable "<uuid-1>" → operation "SquarePulse"
        │       pulse_info: [{wf_func: "square", duration: 1e-6, ...}]
        └── schedulable "<uuid-2>" → operation "SSBIntegrationComplex"
                acquisition_info: [{protocol: "SSBIntegrationComplex", ...}]
```

Inner schedulable labels are auto-generated UUIDs because `Schedule.add()` is called
without an explicit label inside the sub-schedule.

**After** (flattened):

```text
TimeableSchedule "my_experiment"
├── "reset_0"             → Reset                 (pulse_info: {...})
├── "measure_0_<uuid-1>"  → SquarePulse           (pulse_info: {...})
└── "measure_0_<uuid-2>"  → SSBIntegrationComplex (acquisition_info: {...})
```

Everything is at one level. Each inner label is prefixed with its parent's label so
the origin remains traceable.

#### Step 2: Split operations that contain both a pulse and an acquisition

**The problem:** In Quantify, a single operation can contain **both** `pulse_info` and
`acquisition_info`. For example, an operation might say "play this pulse AND acquire at the same time."

`qblox-scheduler` requires pulse data and acquisition data to live in **separate**
operations. One operation = one type of thing (pulse or acquisition, not both).

:::{todo}
Verify whether `qblox-scheduler` can actually hold more than one pulse or acquisition
entry per operation. If it can, this step may be unnecessary or only needed in specific
cases.
:::

**What the code does:** If an operation has both `pulse_info` entries and
`acquisition_info` entries, split it into multiple operations - one per entry. Each
gets a suffix (`_0`, `_1`, ...) on both the operation name and the schedulable label.

**Before** (Quantify - mixed operation):

```text
"readout_pulse" → {
    pulse_info:       [{wf_func: "square", duration: 1e-6, port: "q0:res", ...}],
    acquisition_info: [{protocol: "SSBIntegration", duration: 1e-6, port: "q0:res", ...}]
}
```

**After** (split into two operations):

```text
"readout_pulse_0" → {pulse_info: {wf_func: "square", duration: 1e-6, port: "q0:res", ...}}
"readout_pulse_1" → {acquisition_info: {protocol: "SSBIntegration", duration: 1e-6, port: "q0:res", ...}}
```

The same splitting also applies when an operation has **multiple** pulse entries or
**multiple** acquisition entries - each entry becomes its own operation.

#### Step 3: Unwrap pulse/acquisition info from list to dict

**The problem:** Quantify stores `pulse_info` and `acquisition_info` as a
**list of dicts** (because one operation *can* hold multiple entries).
`qblox-scheduler` expects a single **dict** per operation (after Step 2 has ensured
there is only one entry per operation).

**What the code does:** After splitting, each operation has at most one pulse or
acquisition entry. The code takes that single entry out of the list and stores it
directly as a dict.

**Before** (Quantify - list):

```python
operation.data["pulse_info"] = [{"wf_func": "square", "duration": 1e-6, ...}]
```

**After** (qblox-scheduler - dict):

```python
operation.data["pulse_info"] = {"wf_func": "square", "duration": 1e-6, ...}
```

The only change is `[{...}]` → `{...}`. The content inside is identical.

#### Step 4: Strip resource serialization wrappers

**The problem:** When Quantify serializes resources (like clocks), it wraps them in a
serialization wrapper that includes a `deserialization_type` field. This tells
Quantify how to reconstruct the Python object later.

`qblox-scheduler` does not know about Quantify's serialization format. It just wants
the plain resource data.

**What the code does:** For each resource, if its value has a `data` key, strip the
outer wrapper and keep only the `data` dict. If there is no `data` key (the resource
is already a plain dict), leave it as-is. This also recurses into sub-schedules to
collect their resources.

**Before** (Quantify - with serialization wrapper):

```python
"resource_dict": {
    "q0.01": {
        "deserialization_type": "quantify.resources.ClockResource",
        "data": {"name": "q0.01", "freq": 6e9, "phase": 0}
    }
}
```

**After** (plain dict):

```python
"resource_dict": {
    "q0.01": {"name": "q0.01", "freq": 6e9, "phase": 0}
}
```

#### What passes through unchanged

`wf_func` strings (e.g. `"quantify.waveforms.drag"`, `"quantify.waveforms.square"`)
are **not modified** by the conversion. They pass through as-is. `qblox-scheduler`
resolves these strings to actual Python functions via `importlib` at its own compile
time.

#### Summary

```{mermaid}
flowchart TD
    A["Quantify Schedule (compiled gates → pulses)"] --> B["1. Flatten nested sub-schedules"]
    B --> C["2. Split mixed pulse+acquisition ops"]
    C --> D["3. Unwrap list → dict"]
    D --> E["4. Strip resource serialization wrappers"]
    E --> F["qblox-scheduler TimeableSchedule"]
```

All four steps happen inside `build_timeable_schedule()`. The result is a
`TimeableSchedule` that `qblox-scheduler` can compile to hardware instructions and
execute on Qblox clusters.

(qblox-backend-runtime-flow)=

### Runtime flow

```{mermaid}
%%{init: {"sequence": {"messageFontSize": 20, "actorFontSize": 20}} }%%
sequenceDiagram
    participant User
    participant Q as Quantify
    participant DC as Direct Construction
    participant QBS as qblox-scheduler
    participant HW as Qblox Hardware

    User->>Q: Create schedule and config
    Q->>Q: Compile gates to pulses
    Q->>DC: Run compilation pass
    DC->>DC: Build TimeableSchedule from schedule data
    DC-->>Q: Compiled schedule with TimeableSchedule
    User->>Q: instrument_coordinator.prepare(compiled_schedule)
    Q->>DC: Pass payload to component
    User->>Q: instrument_coordinator.start()
    Q->>DC: Mark program pending
    User->>Q: instrument_coordinator.retrieve_acquisition()
    Q->>DC: wait_done(timeout)
    DC->>QBS: HardwareAgent.run(TimeableSchedule, timeout)
    QBS->>QBS: Compile pulses to hardware instructions
    QBS->>HW: Execute on clusters
    HW-->>QBS: Acquisition data
    QBS-->>DC: xarray.Dataset
    DC-->>Q: xarray.Dataset
    Q-->>User: Results dataset
```

The execution timeout is taken from the instrument coordinator's `timeout`
parameter (default 60 s) when results are retrieved via
`retrieve_acquisition()`. For long schedules, increase it before running:
`instrument_coordinator.timeout(400)`. A direct `wait_done()` call uses its
own `timeout_sec` argument (default 10 s) instead.

### Import paths

Everything lives under `quantify.backends.qblox_scheduler`:

```python
from quantify.backends.qblox_scheduler import (
    QbloxHardwareCompilationConfig,
    QbloxHardwareDescription,
    QbloxHardwareOptions,
    QbloxSchedulerHardwareCompilationConfig,
    build_timeable_schedule,
)
```

For the [qblox-scheduler API](https://docs.qblox.com/en/main/products/qblox_scheduler/), import from
`qblox_scheduler` directly.

### Known issues

#### `reference_magnitude` can be a dict

qblox-scheduler serializes `ReferenceMagnitude` via `__getstate__`, so after
a round-trip the value may be a plain dict (`{"value": 0, "unit": "dBm"}`)
instead of an object. Code that reads `.value` / `.unit` needs to handle both:

```python
ref_mag = pulse["reference_magnitude"]
if isinstance(ref_mag, dict):
    ref_power = ref_mag["value"]
    unit = ref_mag["unit"]
else:
    ref_power = ref_mag.value
    unit = ref_mag.unit
```
