(qblox-scheduler-backend-page)=

# Qblox-scheduler backend

This backend integrates Quantify with [`qblox-scheduler`](https://docs.qblox.com/en/main/products/qblox_scheduler/)
through **direct construction**
(see {ref}`sec-hardware-backends` for how backends work in Quantify).
Quantify compiles gates to pulses. The backend reads the compiled schedule data and
directly builds a `qblox_scheduler.Schedule` (qblox-scheduler's "high-level hybrid
schedule"). `qblox-scheduler` then compiles pulses to hardware instructions and
executes on Qblox clusters.

:::{note}
**Naming.** The builder function is `build_timeable_schedule()` and the execution
payload key is `"timeable_schedule"`, but the object it builds is a
`qblox_scheduler.Schedule` (imported in this codebase as
`from qblox_scheduler import Schedule as TimeableSchedule`). qblox-scheduler also
ships a *different* class actually named `TimeableSchedule`; the backend does **not**
build that one.

This distinction matters at execution time. `HardwareAgent.run()` accepts a
`Schedule`, a `TimeableSchedule`, or a `CompiledSchedule`. A `qblox_scheduler.Schedule`
runs directly; a `TimeableSchedule` or `CompiledSchedule` is first wrapped in a
`Schedule` via `ExecuteSchedule` and then run. Because this backend builds a
`qblox_scheduler.Schedule`, its output takes the direct path.
:::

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
- Direct construction builds a `qblox_scheduler.Schedule` from the compiled schedule data.
- `qblox-scheduler` compiles to hardware instructions and runs on Qblox clusters.
- Data comes back as a standard Quantify dataset.

## Getting started

### Installation

Install the optional extra (if you have `uv` in your environment, otherwise use the command below without `uv`):

```bash
uv pip install -e ".[qblox-scheduler]"
```

or install directly (if you have `uv` in your environment, otherwise use the command below without `uv`):

```bash
uv pip install --pre "qblox-scheduler>=1.0.0b5"
```

(qblox-backend-hardware-config)=

### Hardware configuration

Use this `config_type` in `QuantumDevice.hardware_config`:

```python
"quantify.backends.qblox_scheduler.QbloxSchedulerHardwareCompilationConfig"
```

`QbloxSchedulerHardwareCompilationConfig` defines the
`hardware_description`, `hardware_options`, and `connectivity` fields. It also adds a
compilation pass that builds a `qblox_scheduler.Schedule` and delegates to
`qblox-scheduler`.

An example of the hardware config entry from a user has been given below.
```python
quantum_device.hardware_config(
    {
        "config_type": "quantify.backends.qblox_scheduler.QbloxSchedulerHardwareCompilationConfig",
        "hardware_description": {"cluster0": {...}},
        "hardware_options": {...},
        "connectivity": {...},
    }
)
```

:::{warning}
Each cluster entry in `hardware_description` must have an `ip` field.
If it is missing or `None`, `HardwareAgent` falls back to a simulated (dummy)
cluster. The dummy accepts all programming without errors but returns `NaN` for
every acquisition.

When the IP is missing, a `UserWarning` is emitted (for a cluster named `cluster0`):
`"cluster0: Trying to instantiate cluster with ip 'None'. Creating a dummy cluster."`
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
qblox_scheduler_component = QbloxSchedulerInstrumentCoordinatorComponent()
instrument_coordinator.add_component(qblox_scheduler_component)
quantum_device.instr_instrument_coordinator(instrument_coordinator.name)
```

Clusters are not instantiated here. They are declared in the
`hardware_description` (see {ref}`qblox-backend-hardware-config` above,
e.g. the `cluster0` entry with its `ip`), and `qblox-scheduler`'s `HardwareAgent`
creates and connects them at run time from that description.

The component auto-creates an instrument named ``'qblox_scheduler'``.

The compilation pass stores the execution payload under
``compiled_instructions["qblox_scheduler"]``, and the auto-created instrument is used
to route the program correctly.

:::{note}
`qblox-scheduler`'s `HardwareAgent` creates the `Cluster` objects itself, from
the `hardware_description` entry of `quantum_device.hardware_config()`. Quantify
has no part in that connection, or in later replacing or closing it: the
`HardwareAgent` owns the whole lifecycle of the `Cluster` instances it creates
(see {ref}`qblox-backend-responsibility-boundary` for the full split of
responsibilities between Quantify and qblox-scheduler).

You can still create a `Cluster` yourself, for example to check the connection
before running a schedule. Give it the same name as in `hardware_description`.
When a schedule then runs, `HardwareAgent.connect_clusters()` creates each
cluster through qcodes' `find_or_create_instrument` with `recreate=True`, which
closes an instrument that already carries that name and constructs a new one in
its place. With this default, your variable then points to a closed instrument,
so do not keep using it after a schedule has run.

To keep using a `Cluster` you created yourself, create the component with
`QbloxSchedulerInstrumentCoordinatorComponent(recreate_instruments=False)`.
`HardwareAgent` then reuses the existing instrument with that name instead of
closing it and building a new one, so your variable stays valid after a
schedule has run.

Reach the live objects through the component instead, using the
`qblox_scheduler_component` from the minimal setup above. Both are available
once `instrument_coordinator.retrieve_acquisition()` has run (`gettable.get()`
calls this internally, after `.prepare()` and `.start()`):

```python
# the keys are the instrument names from `hardware_description`
cluster0 = qblox_scheduler_component.clusters["cluster0"]
cluster0.module12.in0_att(40)

# the agent itself, for its other methods
qblox_scheduler_component.hardware_agent
```

The replacement happens only when the `hardware_description` entry changes. With
`recreate_instruments=False` the new `HardwareAgent` reuses the existing `Cluster`
objects, so they stay open in that case too. A change to the rest of the
hardware compilation config updates the configuration of the running
`HardwareAgent` instead, so the existing `Cluster` object stays
open and references to it remain valid. That covers `hardware_options`, for
example a `lo_freq` under `modulation_frequencies` or a setting under
`mixer_corrections`, as well as `connectivity`.
:::


## Backend implementation

(qblox-backend-responsibility-boundary)=

### Responsibility boundary

- **Quantify:**
    - schedule language and operation construction
    - circuit-to-device compilation (gates to pulses)
    - compilation pass orchestration
    - instrument coordinator lifecycle
- **Direct construction** (this module):
    - reads compiled schedule data and builds a `qblox_scheduler.Schedule` directly
    - converts hardware config to qblox-scheduler format
- **qblox-scheduler:**
    - hardware compilation (pulses to hardware instructions)
    - cluster connection and execution
    - acquisition data retrieval

(qblox-backend-conversion-layer)=

### How the conversion layer works

Quantify and `qblox-scheduler` both represent schedules, operations, and resources -
but they use **different data formats**. The job of `build_timeable_schedule()` is to
read a compiled Quantify schedule and build an equivalent `qblox_scheduler.Schedule`
from it.

Think of it as a translator between two languages that describe the same experiment.

**Input:** a Quantify `Schedule` (already compiled from gates to pulses).
**Output:** a `qblox_scheduler.Schedule`.

The conversion handles the format differences described below.

#### Step 1: Flatten sub-schedules

**The problem:** Some Quantify operations compile into *nested schedules*. For example,
`Measure("q0")` becomes a sub-schedule (named `dispersive_measurement`) that contains
a clock-phase reset, a readout pulse, and an acquisition - each as its own inner
operation. These sub-schedules can be nested arbitrarily deep.

While `qblox-scheduler` has its own measure operation and a similar compilation
process, it is much easier to correctly cycle operations on a flattened schedule.
Flattening up front avoids ambiguity and keeps the per-operation logic simple.

**What the code does:** Walk through every schedulable (a named slot in the schedule that
points to an operation) in order. If an operation is itself a schedule (it has its own
`operation_dict` and `schedulables`), recurse into it and pull all inner operations up
to the top level. While flattening:

- The first inner schedulable inherits the sub-schedule's timing constraints
  (`ref_schedulable`, `ref_pt`, `ref_pt_new`, `rel_time`).
- Timing references from later schedulables to the sub-schedule are remapped to its
  **last** inner schedulable.
- Inner `abs_time` values are shifted by the parent's `abs_time`.
- Inner labels are kept as-is. Only on a name collision is a schedulable renamed to a
  fresh UUID (universally unique identifier); the rename is tracked so timing
  references stay correct.

**Before** (Quantify - nested; structure of a device-compiled
`Reset("q0")` + `Measure("q0")` schedule with a `BasicTransmonElement` and its
default parameters):

```text
Schedule "my_experiment"
├── schedulable "<uuid-1>" → operation "Reset q0"
│       pulse_info: [{wf_func: None, duration: 200e-6, ...}]
└── schedulable "<uuid-2>" → operation "dispersive_measurement" (sub-schedule)
        ├── schedulable "<uuid-3>" → operation "ResetClockPhase"
        │       pulse_info: [{wf_func: None, duration: 0, ...}]
        ├── schedulable "<uuid-4>" → operation "SquarePulse"
        │       pulse_info: [{wf_func: "quantify.waveforms.square", duration: 3e-7, ...}]
        └── schedulable "<uuid-5>" → operation "SSBIntegrationComplex"
                acquisition_info: [{protocol: "SSBIntegrationComplex", ...}]
```

Quantify's `Schedule.add()` assigns a random UUID as the schedulable label when no
explicit `label` is given, at the top level and inside sub-schedules alike
(`qblox_scheduler`'s `Schedule.add()` behaves the same). The **Before** tree is a
Quantify schedule, so those labels are Quantify's; flattening keeps them as-is
(renaming only on a collision), so the same UUIDs carry into the flattened tree
rather than readable names.

**After** (flattened):

```text
qblox_scheduler.Schedule "my_experiment"
├── "<uuid-1>" → Reset q0               (pulse_info: {...})
├── "<uuid-3>" → ResetClockPhase        (pulse_info: {...})
├── "<uuid-4>" → SquarePulse            (pulse_info: {...})
└── "<uuid-5>" → SSBIntegrationComplex  (acquisition_info: {...})
```

Everything is at one level. Inner labels are **not** renamed or prefixed unless they
collide with an existing label, in which case they get a fresh UUID.

#### Step 2: Translate control-flow operations

**The problem:** Control-flow operations (e.g. Quantify's `LoopOperation`) carry their
payload in `control_flow_info`, not in `pulse_info`/`acquisition_info`. Passed through
untranslated they would become empty operations and later crash qblox-scheduler's
circuit-to-device pass with `KeyError: 'device_elements'`.

**What the code does:** If an operation has `control_flow_info` with a `repetitions`
field, the backend creates a `qblox_scheduler` `LoopOperation` whose body is built by
calling `build_timeable_schedule()` recursively on the loop body. Any other
control-flow operation raises `NotImplementedError`.

#### Step 3: Enforce single entries and unwrap list to dict

**The problem:** Quantify stores `pulse_info` and `acquisition_info` as a
**list of dicts** (one operation *can* hold multiple entries). The backend supports
only a single entry of each kind per operation, stored as a plain **dict**.

**What the code does:** For each operation:

- At most **one** `pulse_info` entry and **one** `acquisition_info` entry is allowed.
  More than one of either raises `ValueError`. The backend does **not** split
  multi-entry operations.
- One operation **may** carry one pulse entry and one acquisition entry together;
  both are copied onto the same qblox-scheduler operation. qblox-scheduler's
  hardware compilation assigns pulse and acquisition data from the same operation
  independently (`assign_pulse_and_acq_info_to_devices` uses two separate `if`
  branches).
- The single entry is taken out of the list and stored directly as a dict.

**Before** (Quantify - list):

```python
operation.data["pulse_info"] = [{"wf_func": "square", "duration": 1e-6, ...}]
```

**After** (qblox-scheduler - dict):

```python
operation.data["pulse_info"] = {"wf_func": "square", "duration": 1e-6, ...}
```

The list becomes a dict. The content inside is then adapted to qblox-scheduler 1.0
as described in Step 4.

#### Step 4: Adapt pulse and acquisition info to qblox-scheduler 1.0

**The problem:** qblox-scheduler 1.0 renamed and removed several fields that Quantify
still uses, and it handles acquisitions with equal `coords` differently: it averages
them into one point, while Quantify keeps every acquisition apart.

**What the code does:**

- **`t0`** is removed from `pulse_info`, `acquisition_info` and `control_flow_info`,
  because qblox-scheduler 1.0 does not support it. The operation's start time is moved
  by `t0` instead (see Step 5). If the pulse and the acquisition of one operation have
  different `t0`, this cannot be expressed and a `ValueError` is raised.
- **`reference_magnitude`** is removed from `pulse_info`. qblox-scheduler never used it
  and removed it in 1.0. A `RuntimeWarning` is shown once per session when a pulse has
  one set.
- **Bin mode.** For acquisitions that are not Trace protocols, the bin mode is
  rewritten to qblox-scheduler's `BinMode.AVERAGE_APPEND`. qblox-scheduler 1.0 decides
  from `average_segment_repetitions` whether schedule repetitions are averaged, so it is
  set to `True` for `average` bin modes and to `False` for `append`. Trace bin modes
  pass through unchanged. `append` inside a `LoopOperation` is not supported and raises
  `NotImplementedError`, because qblox-scheduler would average over the loop
  repetitions.
- **`acq_channel`** is renamed to `acq_label`.
- **Protocol names** that qblox-scheduler 1.0 renamed are translated:

  | Quantify | qblox-scheduler 1.0 |
  |---|---|
  | `ThresholdedAcquisition` | `ThresholdedIQIntegration` |
  | `NumericalWeightedIntegration` | `IQIntegrationMixed` |
  | `WeightedThresholdedAcquisition` | `ThresholdedIQIntegrationMixed` |
  | `WeightedIntegratedSeparated` | `NumericalSeparatedWeightedIntegration` |

- **Extra coordinate.** Each acquisition gets a coordinate
  `quantify_acq_index_<acq_channel>` with its Quantify acquisition index, so that
  qblox-scheduler keeps acquisitions with otherwise equal `coords` apart. The channel is
  part of the name so that different channels do not share one dimension.

The instrument coordinator component undoes the last two in the dataset it returns: it
removes the `quantify_acq_index_<acq_channel>` coordinate and puts the Quantify protocol
names back.

#### Step 5: Rebuild timing constraints instance by instance

Quantify stores N scheduled instances pointing to M unique operations (N >= M).
`qblox_scheduler.Schedule.add()` does **not** deduplicate: every call creates one
schedulable. The backend therefore adds one operation per scheduled instance, in the
same order as the Quantify schedule.

Every schedulable's `abs_time` is then re-expressed relative to one shared anchor
(the earliest schedulable): `ref_pt` and `ref_pt_new` are both `"start"`, and
`rel_time` is the schedulable's own `abs_time` minus the anchor's. The `t0` removed in
Step 4 is added to the schedulable's `abs_time` first. The anchor itself
has no reference and a `rel_time` of 0. Every reference is explicit and points at the
same anchor, so qblox-scheduler's own timing pass has nothing ambiguous left to
resolve on its own - this is what avoids ASAP and ALAP disagreeing about how to fill
in a missing reference.

This needs absolute timing. The schedule normally already has it (it has been through
`determine_absolute_timing`). If it does not, the backend determines it first. A
schedulable that still has no `abs_time` raises `ValueError`.

#### What passes through unchanged

- `wf_func` strings (e.g. `"quantify.waveforms.drag"`, `"quantify.waveforms.square"`)
  are **not modified** by the conversion. They pass through as-is. `qblox-scheduler`
  resolves these strings to actual Python functions via `importlib` at its own compile
  time.
- Resources: the `resource_dict` (clocks etc.) is merged from the schedule and all of
  its sub-schedules and assigned to the `qblox_scheduler.Schedule` **unmodified** -
  no unwrapping, re-serialization, or conversion.

#### Summary

```{mermaid}
flowchart TD
    A["Quantify Schedule (compiled gates → pulses)"] --> B["1. Flatten nested sub-schedules"]
    B --> C["2. Translate control flow to LoopOperation"]
    C --> D["3. Enforce single entries, unwrap list → dict"]
    D --> E["4. Adapt pulse and acquisition info"]
    E --> F["5. Rebuild timing constraints"]
    F --> G["qblox_scheduler.Schedule"]
```

All steps happen inside `build_timeable_schedule()`. The result is a
`qblox_scheduler.Schedule` that `qblox-scheduler` can compile to hardware instructions
and execute on Qblox clusters.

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
    DC->>DC: Build qblox_scheduler.Schedule from schedule data
    DC-->>Q: Compiled schedule with execution payload
    User->>Q: instrument_coordinator.prepare(compiled_schedule)
    Q->>DC: Pass payload to component
    User->>Q: instrument_coordinator.start()
    Q->>DC: Mark program pending
    User->>Q: instrument_coordinator.retrieve_acquisition()
    Q->>DC: wait_done(timeout)
    DC->>QBS: HardwareAgent.run(qblox_scheduler.Schedule, timeout)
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
