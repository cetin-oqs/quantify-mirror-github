---
jupytext:
  text_representation:
    extension: .md
    format_name: myst
    format_version: 0.13
    jupytext_version: 1.14.6
kernelspec:
  display_name: Python 3 (ipykernel)
  language: python
  name: python3
---

(sec-backend-api-requirements)=

# Backend API Reference and Requirements

```{raw} html
<div class="pdf-download-bar">
  <button type="button" onclick="window.print()">Download as PDF</button>
</div>
<style>
.pdf-download-bar {
  margin: 0.5em 0 1.5em 0;
}
.pdf-download-bar button {
  padding: 0.5em 1em;
  border: 1px solid var(--pst-color-border);
  border-radius: 0.375em;
  background: var(--pst-color-surface);
  color: var(--pst-color-text-base);
  cursor: pointer;
  font-size: 0.95em;
}
.pdf-download-bar button:hover {
  background: var(--pst-color-on-background);
}
@media print {
  .pdf-download-bar,
  .bd-header,
  .bd-sidebar-primary,
  .bd-sidebar-secondary,
  .bd-footer-article,
  .bd-footer-content,
  .bd-footer,
  #pst-back-to-top {
    display: none !important;
  }
  /* The theme lays out body/.bd-container/.bd-main/.bd-content as nested flex
     boxes with percentage/viewport-based heights. Chrome's print pagination
     clips flex containers like this to a single page instead of flowing
     across pages, so force plain block layout with auto height for print. */
  html, body,
  .bd-container,
  .bd-container__inner,
  .bd-main,
  .bd-content {
    display: block !important;
    height: auto !important;
    min-height: 0 !important;
    overflow: visible !important;
  }
  .bd-main,
  .bd-article-container,
  .bd-article {
    max-width: 100% !important;
    margin: 0 !important;
  }
}
</style>
```

## Overview

Quantify is an open-source, Python-based data acquisition framework for quantum computing and solid-state physics experiments. It provides a hardware-agnostic interface for defining and executing experiments, enabling deployment across different control systems.

Quantify acts as an **[abstraction layer](../user/user-guide.md)** between high-level experiment definitions and hardware-specific implementations. It orchestrates the execution of experiments, manages parameters and state, and provides a language definition to express complex quantum experiments.

## Purpose of this Document

This document defines the backend API requirements for integrating control systems with Quantify.

It defines the required capabilities that a backend must expose in order to:
- Execute control pulses and experiment sequences
- Perform data acquisition
- Return data in a consistent and usable format

In addition to functional requirements, this document provides typical numerical ranges and practical examples to clarify expectations on hardware capabilities.

The goal is to ensure that different hardware backends can be integrated in a consistent, transparent, and comparable way, while allowing flexibility in their internal implementation.

The concrete definition of a compliant minimal backend — and how to verify one against it — is given in {ref}`sec-minimal-backend-definition`.

## Design Principles

The backend requirements are guided by the following principles:

| Principle | Description | Where this is addressed |
|---|---|---|
| Transparency | Backend behavior should be observable and predictable | {ref}`Configuration <sec-hardware-requirements>`: no execution-relevant parameter may be hardcoded outside the `HardwareCompilationConfig` |
| Flexibility | Backends should support a range of experiment types and extensibility | {ref}`sec-hardware-compilation-config`: `HardwareDescription`, `HardwareOptions`, and `Connectivity` are extensible per backend |
| Reliability | Backends should adhere to well-defined and testable interfaces | {ref}`sec-software-interface` defines the interface; {ref}`sec-reference-test-case` defines how to test it |

## Who This Document Is For

This document is intended for developers and hardware vendors implementing, or planning to implement, a Quantify backend.

Its purpose is to define the functionality, interfaces, and data expectations required for integrating a control system with Quantify.

It assumes familiarity with:
- Experimental control systems
- Pulse-level programming concepts
- Data acquisition workflows

## What is Quantify?

`quantify` is a python module for writing quantum programs featuring a hybrid gate-pulse control model with explicit timing control.
It extends the circuit model from quantum information processing by adding a pulse-level representation to operations defined at the gate-level, and the ability to specify timing constraints between operations.
Thus, a user is able to mix gate- and pulse-level operations in a quantum circuit.

In `quantify`, both a quantum circuit consisting of gates and measurements and a timed sequence of control pulses are described as a {class}`.Schedule` .
The {class}`.Schedule` contains information on *when* operations should be performed.
When adding operations to a schedule, one does not need to specify how to represent this {class}`.Operation` on all (both gate and pulse) abstraction levels.
Instead, this information can be added later during {ref}`Compilation <sec-compilation>`.
This allows the user to effortlessly mix the gate- and pulse-level descriptions as is required for many experiments.
We support similar flexibility in the timing constraints, one can either explicitly specify the timing using {attr}`.ScheduleBase.schedulables` — the operations added to a schedule, each carrying a timing reference to another operation — or rely on the compilation which will use the duration of operations to schedule them back-to-back.

```{note}
We use the term "**device**" to refer to the physical object(s) on the receiving end of the control pulses, e.g. a thin-film chip inside a dilution refrigerator.

We employ the term "**hardware**" to refer to the instruments (electronics) involved in pulse generation and signal digitization.
```

### Concepts and terminology

`quantify` can be understood by understanding the following concepts.

- {class}`.Schedule`s describe when an operation needs to be applied.
- {class}`.Operation`s describe what needs to be done.
- {class}`~quantify.resources.Resource`s describe where an operation should be applied.
- {ref}`Compilation <sec-compilation>`: between different abstraction layers for execution on physical hardware.

The following table shows an overview of the different concepts and how these are represented at the quantum-circuit layer and quantum-device layer.

```{list-table} Overview of concepts and their representation at different levels of abstraction.
:widths: 25 25 25 25
:header-rows: 0

- *
  * Concept
  * Quantum-circuit layer
  * Quantum-device layer
- * When
  * {class}`.Schedule`
  * --
  * {ref}`Schedulables <sec-user-guide-schedulables>`
- * What
  * {class}`.Operation`
  * {ref}`Gates and Measurements <sec-user-guide-gates-measurement>`
  * {ref}`Operations <sec-user-guide-operations>`
- * Where
  * {class}`~quantify.resources.Resource`
  * {ref}`Qubits <sec-user-guide-qubits>`
  * {ref}`Resources <sec-user-guide-resources>`

```

(sec-user-guide-quantum-circuit)=

### Quantum-Circuit Layer

The quantum-circuit layer provides an abstract description of an experiment in terms of idealized quantum operations acting on qubits.

At this level:
- Operations are expressed as quantum gates and measurements
- Gates are applied to named qubits (e.g., `q0`, `q1`)
- Measurements specify where acquired data should be stored
- The description is hardware-independent and does not define physical pulse implementations

This abstraction allows experiments to be expressed independently of the underlying control hardware.

(sec-user-guide-quantum-device)=

### Quantum-device layer

The quantum-device layer holds an idealized representation of the signal that
should be present at the device, defined at the qubit. It describes, for each
operation: *what* physical action to perform (a pulse or an acquisition, {ref}`sec-user-guide-operations`),
*where* it should be applied ({ref}`sec-user-guide-resources`), and *when* it
should happen relative to the other operations in the schedule
({ref}`sec-user-guide-schedulables`).
A backend's role is to realize this idealized representation in hardware —
generating the waveform as a physical output, and capturing the acquisition as
a physical input.

These waveforms can be used to implement the idealized operations
expressed on the quantum-circuit layer, or can be used without specifying
a corresponding representation at the quantum-circuit layer.

(sec-user-guide-operations)=

#### Operations

Operations describe *what* physical action to perform: generating a waveform (a
**pulse**) or capturing and interpreting a signal (an **acquisition**). In
practice, a measurement is decomposed into one or more pulses plus one or more
acquisitions.

##### Pulses

**Pulse operations** define how control waveforms are generated (for example,
amplitude, duration, and shape).

Typical hardware characteristics for superconducting qubit setups:

| Parameter | Typical Range |
|---|---|
| Microwave frequency | 4–10 GHz |
| Sampling rate | ≥ 1 GSa/s |
| Pulse duration | 40 ns – 2 µs |
| Multiplexed tones | 1–10 per output |

##### Acquisitions

**Acquisition operations** define how measurement data is captured and, via an
acquisition protocol, how it should be interpreted.

(sec-user-guide-acquisition-protocols)=

###### Acquisition protocols

An **acquisition protocol** defines how raw measurement signals are converted into
usable data. Each protocol specifies a processing algorithm and the output data schema
returned by an {ref}`instrument coordinator component <sec-user-guide-hal>` (ICC).
The specific protocols required for a minimal backend are listed under {ref}`Acquisition <sec-hardware-requirements-acquisition>` in the {ref}`Hardware requirements <sec-hardware-requirements>` section below.

Typical acquisition performance characteristics:

| Feature | Typical Capability |
|---|---|
| Acquisition duration | Up to several µs |
| Simultaneous integration weights | 1–10 per acquisition channel |
| Shot memory | 10⁴ – 10⁶ shots per channel |
| Real-time processing | Demodulation, integration, thresholding |
| Data transfer mode | Buffered or streaming |

(sec-user-guide-resources)=

#### Resources

Resources describe *where* an operation is applied. Quantify separates this
into a **port** (physical space) and a **clock** (frequency/phase space).

##### Ports

A **port** is a string identifier for a device connection point (for example,
{code}`P0`, {code}`feedline_in`, {code}`q0:mw_drive`). Including a qubit prefix
(such as {code}`q0:`) is optional but useful for readability.

##### Clocks

A **clock** is a {class}`~quantify.resources.ClockResource` that stores frequency and
phase under a stable name. The name should reflect the transition or purpose, not
the current numeric frequency value. This keeps schedules readable while allowing
frequency updates through calibration.

If a clock frequency is set to 0, the pulse is interpreted as baseband and
real-valued.

{numref}`resources_fig` shows how the resources (qubit, port and clock) map to a physical device.

```{figure} /images/device-ports-clocks.svg
:name: resources_fig
:width: 800

Resources are used to indicate *where* operations are applied.
(a) Ports (purple) indicate a location on a device.
By prefixing the name of a qubit in a port name (separated by a colon {code}`:`) a port can be associated with a qubit (red), but this is not required.
(b) Clocks (blue) denote the frequency and phase of a signal.
They can be set to track the phase of a known transition.
By prefixing the name of a qubit in a clock name (separated by a colon {code}`:`) a clock can be associated with a qubit (red), but this is not required.
Device image from {cite:t}`dickel2018scalability`.
```

(sec-user-guide-schedulables)=

#### Schedulables

A **schedulable** describes *when* an operation happens: a timing constraint that
places one operation in time relative to another. It specifies a reference
operation (`ref_op`), a reference point on that operation (`ref_pt`: start,
center, or end), a reference point on the new operation (`ref_pt_new`), and a
relative time (`rel_time`) between the two.

This is what distinguishes a schedulable from an operation: an **operation**
defines the pulse or acquisition itself — its shape, port, clock, and so on —
independent of any position in time. A **schedulable** does not carry any of
that content; it only places an (otherwise timing-agnostic) operation at a
position in the schedule. The same operation can in principle be referenced
by more than one schedulable, each giving it a different position in time.

Before hardware compilation, all relative timing constraints are resolved into
absolute times, so a backend's compilation passes receive operations with a
fixed, absolute start time rather than a chain of relative references.

(sec-compilation)=

## Compilation

Quantify compiles a `Schedule` by running it through a sequence of **compilation passes** — self-contained transformations that each take a `Schedule` (plus the relevant configuration) and return an updated `Schedule` with more concrete information filled in. The entity that runs this sequence end-to-end, feeding the output of one pass as the input to the next, is called a **compiler**.

There are two kinds of passes in this sequence: circuit-to-device passes, which translate the quantum-circuit layer (gates) into the quantum-device layer (pulses), and hardware-compilation pass(es), which translate the quantum-device layer into per-instrument instructions. The circuit-to-device passes are provided by Quantify; the hardware-compilation pass(es) are implemented by the backend — this is where the backend participates in compilation.

Quantify's default compiler, the {class}`~.backends.graph_compilation.SerialCompiler`, runs these passes as a fixed, linear sequence. A backend registers its hardware-compilation pass(es) as the final step(s) of this sequence.

```{mermaid}
:caption: Compilation passes progressively add information to a Schedule. The circuit-to-device passes are provided by Quantify; the hardware-compilation pass(es) are implemented by the backend and populate the schedule's `compiled_instructions`, keyed by instrument name.

graph LR
    A["Schedule<br/>quantum-circuit layer<br/>(gates, measurements)"] -->|"Quantify:<br/>circuit-to-device pass(es)"| B["Schedule<br/>quantum-device layer<br/>(pulses, acquisitions)"]
    B -->|"Backend:<br/>hardware-compilation pass(es)"| C["Schedule<br/>compiled_instructions<br/>(per instrument)"]
    C --> D["Executed on hardware"]
```

```{figure} /images/compilation-overview.svg
:align: center
:name: compilation_overview
:width: 900px

A schematic overview of the different abstraction layers and the compilation process.
Both a quantum circuit, consisting of gates and measurements of qubits, and timed sequences of control pulses are represented as a {class}`.Schedule` .
The information specified in the {ref}`device configuration <sec-device-config>` (the {class}`~.backends.graph_compilation.DeviceCompilationConfig`) is used during compilation to add information on how to represent {class}`.Operation` s specified at the quantum-circuit layer as pulses and acquisitions at the quantum-device layer.
The information in the {ref}`hardware description <sec-hardware-description>`, {ref}`hardware options <sec-hardware-options>`, and {ref}`connectivity <sec-connectivity>` is then used to compile the control pulses into instructions suitable for hardware execution.
Once executed on the hardware, a dataset is returned to the user.
```

(sec-hardware-compilation-config)=

### Hardware Compilation Configuration

The hardware compilation step is configured via a {class}`~.backends.types.common.HardwareCompilationConfig` containing three datastructures:

| Datastructure | Role |
|---|---|
| {obj}`~.backends.types.common.HardwareDescription` | Specifies control hardware instruments and their instrument-specific settings |
| {class}`~.backends.types.common.HardwareOptions` | Per port-clock compilation settings (e.g. modulation, latency, corrections) |
| {class}`~.backends.types.common.Connectivity` | Maps quantum-device ports to hardware inputs/outputs |

(sec-backend-hardware-description)=

### Hardware Description

The {obj}`~.backends.types.common.HardwareDescription` datastructure specifies a control hardware instrument in the setup, along with its instrument-specific settings. There is a specific `HardwareDescription` subclass for each supported instrument type, discriminated through the `instrument_type` field.

```{eval-rst}
.. autoapiclass:: quantify.backends.types.common.HardwareDescription
  :noindex:
  :members:

```

(sec-backend-hardware-options)=

### Hardware Options

The {class}`~.backends.types.common.HardwareOptions` datastructure contains the settings used when compiling from the quantum-device layer to instructions for the control hardware. Most hardware options are structured as `Dict[str, HardwareOption]`, keyed by the port-clock combination the setting applies to.

```{eval-rst}
.. autoapiclass:: quantify.backends.types.common.HardwareOptions
  :noindex:
  :members:

```

(sec-connectivity)=

### Connectivity

The {class}`~.backends.types.common.Connectivity` datastructure describes how ports on the quantum device are connected to the control hardware, represented as an undirected graph between device ports and hardware inputs/outputs.

```{eval-rst}
.. autoapiclass:: quantify.backends.types.common.Connectivity
  :noindex:
  :members: graph

```

```{admonition} One-to-many, many-to-one, many-to-many
See {ref}`sec-connectivity-examples` for different ways of specifying connectivity graphs.
```

```{important}
  Nodes that correspond to an input/output channel of an instrument should be named
  ``"instrument_name.channel_name"``, where the ``instrument_name`` should correspond
  to a {class}`~quantify.backends.types.common.HardwareDescription` in
  the {class}`~quantify.backends.types.common.HardwareCompilationConfig`.

  Nodes that correspond to a port on the quantum device should be identical
  to a port that is used in the {class}`~quantify.schedules.schedule.Schedule`.
  If you use gate-level operations, you should use:

  - `"device_element_name:mw"` for `Rxy` operation (and its derived operations),
  - `"device_element_name:res"` for any measure operation,
  - `"device_element_name:fl"` for the flux port.
  ```

(sec-user-guide-execution)=

## Execution

Compiled schedules are executed through a layered instrument architecture. Quantify provides two kinds of instruments that work together to manage experiment execution ({numref}`instruments_overview`).

```{figure} /images/instruments-overview.svg
:align: center
:name: instruments_overview
:width: 600px

A schematic overview of the different kinds of instruments present in an experiment.
Physical instruments are QCoDeS drivers that are directly responsible for executing commands on the control hardware.
On top of the physical instruments is a hardware abstraction layer, that provides a hardware agnostic interface to execute compiled schedules.
The instruments responsible for experiment control are treated to be as stateless as possible.
```

### Physical instruments

[QCoDeS](https://microsoft.github.io/Qcodes/drivers_api/index.html) — a Python framework for instrument control that Quantify builds on — instrument drivers represent the physical hardware. Instruments are treated as stateless — the compiled instructions contain all configuration needed for an experiment. For performance reasons, not all parameters are reconfigured on every schedule execution; instead, the software tracks the hardware state to enable lazy configuration and to ensure experiment metadata captures the current instrument settings correctly.

(sec-user-guide-hal)=

### Hardware abstraction layer

Different physical instruments have different interfaces. The hardware abstraction layer provides a uniform interface through the {class}`~.InstrumentCoordinator`, to which individual {class}`InstrumentCoordinatorComponent <.InstrumentCoordinatorComponentBase>`s are added — one per instrument. Each component wraps the instrument-specific interface and exposes a common API for schedule execution. This is the API a backend implements; its methods and the execution cycle are specified in {ref}`sec-software-interface`.

(sec-minimal-backend-definition)=

## Minimal Backend Definition

A minimal backend is defined by the software interfaces described below — an instrument coordinator component and a compilation module — correctly implemented to interface with Quantify, and capable, through those interfaces, of meeting every requirement in {ref}`sec-hardware-requirements`: Configuration, Pulse Generation, Acquisition, Batch Execution, DC Flux Control (where applicable), and Data Output.

(sec-software-interface)=

### Software Interface

In Quantify, the word "backend" refers to two cooperating components: an **instrument coordinator component** that communicates with physical hardware, and a **compilation module** that translates Quantify schedules into instructions that hardware understands.

**Instrument Coordinator Component.** The entry point is the {class}`~.InstrumentCoordinatorComponentBase` class — the abstraction that the {class}`~.InstrumentCoordinator` uses to control a physical instrument (see {ref}`sec-user-guide-hal`). Each component wraps a single instrument and exposes a common execution API. A backend implements one or more `InstrumentCoordinatorComponent`s by subclassing `InstrumentCoordinatorComponentBase` and providing seven methods:

| Method | Responsibility |
|---|---|
| `prepare(program)` | Upload the compiled schedule (passed as `program`) and configure hardware |
| `start()` | Trigger execution |
| `stop()` | Halt execution |
| `is_running` (property) | Report whether hardware is currently executing |
| `wait_done(timeout_sec)` | Block until execution completes |
| `retrieve_acquisition()` | Return `xarray.Dataset` with acquisition results (or `None` if no acquisition) |
| `get_hardware_log(compiled_schedule)` | Optional: return diagnostic information for debugging, or `None` if unavailable |

During an experiment, the `InstrumentCoordinator` drives all registered components through the fixed cycle: `prepare → start → wait_done → retrieve_acquisition → stop`. Components that do not perform acquisition return `None` from `retrieve_acquisition()`; only data from those that do is included in the dataset returned to the user.

**Compilation Module.** The second part of a backend is the compilation module that compiles Quantify schedules into hardware instructions. It consists of one or more {class}`~.backends.graph_compilation.CompilationNode`s that transform a device-level {class}`.Schedule` into hardware-specific instructions and instrument settings. The {class}`~.backends.types.common.HardwareCompilationConfig` carries three required sections — `hardware_description`, `hardware_options`, and `connectivity` — described in {ref}`sec-hardware-compilation-config`. Backends extend this base class with any additional fields their compilation requires.

Together, the compilation module and the instrument coordinator component are the two interfaces that Quantify defines for external hardware. Everything below — pulse generation, acquisition, batch execution, DC flux — must be accessible through these two seams.

(sec-reference-test-case)=

### Reference Test Case

The definition above is an interface: it does not by itself confirm that a backend produces physically meaningful results. The following four experiments, performed in order, are a reference test case for checking that a backend meets the definition — not part of the definition itself.

1. **Resonator spectroscopy** — locate the readout resonator by sweeping a microwave tone across a frequency range and measuring the transmitted or reflected signal. This is the first confirmation that the device is responding at the expected frequency.

2. **Qubit spectroscopy** — locate the qubit transition frequency using a two-tone experiment: a fixed readout tone monitors the resonator response while a second swept drive tone probes for the qubit. A shift in the resonator response signals that the qubit has been driven.

3. **Rabi oscillation** — calibrate the π-pulse amplitude by applying a drive pulse of fixed duration and sweeping its amplitude. The resulting oscillation in the readout signal yields the amplitude required for a 180° rotation.

4. **T₁ measurement** — characterize qubit relaxation by exciting the qubit with a π-pulse, waiting a variable delay, then reading out. The exponential decay of the readout signal gives the energy relaxation time.

Together these four experiments establish that the resonator is readable, the qubit exists and its transition frequency is known, controlled single-qubit rotations are possible, and the qubit has measurable coherence. A backend that cannot run all four does not meet the minimal backend definition.


(sec-user-guide-acq-data-format)=

## Acquisition Data Requirements

Backends return measurement results through
{meth}`InstrumentCoordinator.retrieve_acquisition() <quantify.instrument_coordinator.instrument_coordinator.InstrumentCoordinator.retrieve_acquisition>`,
which must return an `xarray.Dataset`. Each `xarray.DataArray` in the dataset corresponds
to one acquisition channel; its shape and structure are determined by the acquisition
protocol and bin mode associated with that channel. See the
{ref}`acquisition protocols reference <sec-acquisition-protocols>` for per-protocol data schemas.

### Key Concepts

| Concept | Description |
|---|---|
| `AcquisitionChannel` | A stream of data corresponding to a measured device element. Identified by a `str` or `int` name. All acquisitions on a channel must use the same acquisition protocol and bin mode. |
| `AcquisitionIndex` | An identifier for an acquisition event within a single schedule repetition, unique per channel. Determines the order of data in the channel's data array. |
| `BinMode` | Specifies how multiple schedule repetitions are handled: `APPEND` adds entries along the repetition dimension; `AVERAGE` averages all repetitions. |
| `AcquisitionCoordinates` | Optional user-provided coordinates along the `AcquisitionIndex` dimension. Formatted as a numpy-compatible array with optional `units` and `long_name` attributes. |

### Dataset Structure

For example, a schedule with two acquisition channels (`0` and `1`), where channel `0`
is measured three times and channel `1` twice per repetition in `BinMode.APPEND`, returns:

```{code-cell} ipython3
---
mystnb:
  remove_code_source: true
---

import numpy as np
import xarray as xr

num_repetitions = 5
num_meas_0 = 3
num_meas_1 = 2
shape_0 = (num_repetitions, num_meas_0)
shape_1 = (num_repetitions, num_meas_1)

ds = xr.merge([
    xr.DataArray(
        np.random.rand(*shape_0).round(3) + 1j * np.random.rand(*shape_0).round(3),
        dims=("repetition", "acq_index_0"),
        name=0,
    ),
    xr.DataArray(
        np.random.rand(*shape_1).round(3) + 1j * np.random.rand(*shape_1).round(3),
        dims=("repetition", "acq_index_1"),
        name=1,
    ),
])
ds
```

Returned datasets must preserve the relationship between acquisition operations,
channels, indices, and repetitions. Dimension names are not guaranteed to be consistent
across protocols — they should be retrieved dynamically during dataset processing.

### Supported Data Types

| Data Type | Description |
|---|---|
| Real-valued data | Scalar measurement values |
| Complex-valued data | IQ or demodulated measurements |
| Digitized data | Thresholded or classified measurement outcomes |

### Dataset Metadata Requirements

Backends must provide metadata that:
- Associates returned data with acquisition operations
- Defines expected data shapes and data types
- Preserves acquisition ordering and indexing
- Identifies sweep parameters and repetitions


(sec-hardware-requirements)=

## Hardware requirements

The following requirements define what a minimal backend must support to run the reference test case described above.

### Configuration

A backend must expose complete configuration coverage — via `HardwareDescription`, `HardwareOptions`, and `Connectivity` (together, the `HardwareCompilationConfig`; see {ref}`sec-hardware-compilation-config`) — that maps every instrument parameter to qubit-facing ports and clocks. Every parameter that affects experiment execution — carrier frequencies, amplitudes, attenuations, timing offsets — must be settable through this configuration, not hardcoded in the backend. This ensures that Quantify can drive the hardware entirely from compiled schedules without manual instrument intervention.

(sec-compilation-api)=

### Compilation API

A backend's hardware-compilation pass(es) (see {ref}`sec-compilation`) must implement the following input/output contract:

**Input:**
- A device-level `Schedule` — already compiled from the quantum-circuit layer to the quantum-device layer, i.e. containing pulses and acquisitions with resolved timing, ports, and clocks.
- The `HardwareCompilationConfig` described above.

**Output:**
- The same `Schedule`, with its `compiled_instructions` populated: a mapping from instrument name to that instrument's instructions. The value for each instrument is entirely backend-defined; it is exactly the `program` that the instrument's coordinator component receives as input to `prepare(program)` (see {ref}`sec-software-interface`). The compilation pass(es) and the instrument coordinator component are implemented by the same backend, so they can agree on this format freely — Quantify does not impose one.

Apart from this input/output contract, a backend has full freedom in how it translates a device-level schedule into per-instrument instructions — this is the one part of the API where implementation details are entirely internal to the backend.

### Pulse Generation

Quantify represents control pulses as parameterized operations at the quantum-device layer. A backend must be able to generate the following pulse shapes, which cover the requirements from spectroscopy through coherence characterization and gate calibration:

- **Square pulses** — flat-top pulses defined by amplitude and duration; used in spectroscopy and basic time-domain experiments
- **Gaussian pulses** — bell-shaped envelopes; used for spectrally clean qubit rotations
- **DRAG pulses** — derivative removal via adiabatic gate (DRAG); required to suppress leakage to the second excited state of a transmon

Waveforms must be uploadable to and stored on the instrument itself, so that batch execution does not require re-uploading between setpoints. All pulses across output channels must be aligned to a shared uniform time grid, both within a single instrument and between instruments in the same setup.

(sec-hardware-requirements-acquisition)=

### Acquisition

The acquisition subsystem must support the following modes, which together cover spectroscopy (averaged), single-shot readout, and state discrimination:

- **SSB integration** (Single-Sideband integration) — demodulate and integrate the received signal over a programmable window; the primary readout mode for dispersive qubit measurement
- **Averaging** (`BinMode.AVERAGE`) — average the integrated result over repeated schedule executions; used in spectroscopy and coherence experiments
- **SSRO** (Single-Shot ReadOut, `BinMode.APPEND`) — store each integrated result individually without averaging; required for measuring single-shot fidelity and building histograms
- **Multiplexed readout** — acquire from multiple qubits simultaneously on independent acquisition channels within a single schedule execution
- **Trace acquisition** — return the raw time trace of the received signal; useful for debugging and calibrating integration windows
- **Thresholded acquisition** — apply a pre-calibrated threshold to return a binary state assignment (0 or 1) instead of the raw integrated value

**Weighted integration** — integration using custom complex-valued weight functions for optimal SNR — is desirable but considered optional for a minimal backend.

### Batch Execution

Running a parameter sweep (frequency, amplitude, delay) by re-uploading and restarting the hardware for every setpoint is prohibitively slow. A minimal backend must support batch execution: the full sweep is compiled into a single program that the hardware executes autonomously, stepping through setpoints internally.

Within a batch, the backend must support:

- **Real-time frequency sweep** — update the local oscillator or NCO (numerically controlled oscillator) frequency between setpoints without re-uploading the waveforms
- **Amplitude and attenuation changes** — vary pulse amplitude or output attenuation across setpoints within the same batch execution

### DC Flux Control

Flux-tunable qubits require a DC current bias to set the operating point (sweet spot). This is not required for fixed-frequency qubit architectures but is mandatory for flux-tunable systems:

- Stable DC current sourcing on a dedicated flux bias channel
- Current sweep to map the flux arc and identify the sweet spot

### Data Output

After execution, `retrieve_acquisition()` must return an `xarray.Dataset` whose structure matches the acquisition protocol and bin mode used in the schedule. The shape, dimension names, and data types must be consistent with the {ref}`sec-user-guide-acq-data-format` specification. Incorrect or inconsistently shaped datasets will cause Quantify's post-processing to fail.
