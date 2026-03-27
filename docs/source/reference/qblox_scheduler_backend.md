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

The component creates its own `QbloxSchedulerBackendInstrument` automatically.
The compilation pass stores the execution payload under
`compiled_instructions["qblox_scheduler"]`, and the instrument name matches
this key by default.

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

### How it works

`build_timeable_schedule()` reads the compiled quantify schedule's data dictionary
and handles four format differences:

1. **Flatten sub-schedules** - `Measure` compiles into a nested schedule; inner
   operations are walked recursively and promoted to the top level.
2. **Split mixed operations** - qblox-scheduler requires pulse and acquisition data
   in separate operations; mixed operations are split.

   :::{todo}
   Verify behavior for operations containing multiple pulses with Qblox.
   :::

3. **Unwrap pulse/acquisition info** - quantify stores these as `list[dict]`;
   qblox-scheduler expects `dict`.
4. **Unwrap resources** - strip the serialization envelope to expose `freq`/`phase`
   directly.

`wf_func` strings (e.g. `"quantify.waveforms.drag"`) pass through unchanged -
`qblox-scheduler` resolves them via `importlib` at compile time.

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
    DC->>QBS: HardwareAgent.run(TimeableSchedule)
    QBS->>QBS: Compile pulses to hardware instructions
    QBS->>HW: Execute on clusters
    HW-->>QBS: Acquisition data
    QBS-->>DC: xarray.Dataset
    DC-->>Q: xarray.Dataset
    Q-->>User: Results dataset
```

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
