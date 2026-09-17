---
file_format: mystnb
kernelspec:
    name: python3
    display_name: Python 3
---

```{code-cell} ipython3
---
mystnb:
  remove_code_source: true
---
# Make output easier to read
from rich import pretty
pretty.install()
```

(compilers)=

# Compilers

In order to execute a {class}`~.Schedule` on physical hardware or a simulator one needs to compile the schedule.
This is done using a {class}`~.backends.graph_compilation.QuantifyCompiler`.
The {meth}`~.backends.graph_compilation.QuantifyCompiler.compile` method requires both the {class}`~.Schedule` to compile and a {class}`~.CompilationConfig` that describes the information required to perform the compilation.

Upon the start of the compilation, the {class}`~.backends.graph_compilation.QuantifyCompiler` defines a directed acyclic graph in which individual nodes represent compilation steps.
A {class}`~.Schedule` can be compiled by traversing the graph.
The {class}`~.Schedule` class serves as the intermediate representation which is modified by the compiler passes.
For most practical purposes, a user does not need to be aware of the internal structure of the compilation backends.

## Compiling a schedule

To compile a schedule, one needs to instantiate a {class}`~.backends.graph_compilation.QuantifyCompiler` and call the {meth}`~.backends.graph_compilation.QuantifyCompiler.compile` method.
This method requires both the {class}`~.Schedule` to compile as well as a {meth}`~.QuantumDevice.generate_compilation_config()`.
This config can conveniently be generated from a {class}`~.QuantumDevice` object which describes the knowledge required for compilation.

```{note}
Here we focus on using a {class}`~.backends.graph_compilation.QuantifyCompiler` to compile a {class}`~.Schedule` in isolation.
When executing schedules, one needs to interact with and manage the parameters of an experimental setup.
For this we refer to the {ref}`section on execution <sec-user-guide-execution>` in the user guide.
```

First, we set up a mock setup and create a simple schedule that we want to compile.

```{code-cell} ipython3
import numpy as np
from quantify.device_under_test.mock_setup import set_up_mock_transmon_setup, set_standard_params_transmon
from quantify.schedules.timedomain_schedules import echo_sched

# instantiate the instruments of the mock setup
mock_setup = set_up_mock_transmon_setup()

# provide some sensible values to allow compilation without errors
set_standard_params_transmon(mock_setup)

echo_schedule = echo_sched(times=np.arange(0, 60e-6, 1.5e-6), qubit="q0", repetitions=1024)
```

Next, we retrieve the {class}`~.CompilationConfig` from the quantum device and see for which compilation backend this is suitable.
In the current example we have a simple {class}`~.backends.graph_compilation.SerialCompiler` that is used to do different compilation passes as a linear chain.

```{code-cell} ipython3
quantum_device = mock_setup["quantum_device"]
config = quantum_device.generate_compilation_config()

print(config.backend)
```

We can then instantiate the compiler and compile the program.

```{code-cell} ipython3
from quantify.backends.graph_compilation import SerialCompiler

compiler = SerialCompiler(name="Device compile")
comp_sched = compiler.compile(schedule=echo_schedule, config=config)

comp_sched
```

## Understanding the structure of compilation

A compilation backend defines a graph of compilation steps.
This makes it really easy to visualize the different steps in the compilation process by drawing the graph.

Here we show the compilation structure for the default device compiler and the mock
backend included with quantify.
To do this, we use the mock hardware configuration bundled with the code and then
use the quantum device to generate the relevant {class}`~.CompilationConfig` s.
Note that in the future we want to improve how the hardware compilation config is
managed so one does not need to set a custom dictionary to the hardware config
parameter of the ``quantum_device`` object.

```{code-cell} ipython3
from quantify.schemas.examples import utils


dev_cfg = quantum_device.generate_compilation_config()
```

```{code-cell} ipython3
from quantify.backends import SerialCompiler
import matplotlib.pyplot as plt

# Constructing graph is normally done at compile time as it
# requires information from the compilation config
dev_compiler = SerialCompiler(name="Device compiler")
dev_compiler.construct_graph(dev_cfg)

# Single-panel figure
fig, ax = plt.subplots(figsize=(8, 6))

# Show the graph of the currently included compiler
dev_compiler.draw(ax)
ax.set_title("Device Backend")

plt.show()
```

## Performance optimization by not preserving the original schedule

There is a way to potentially decrease the compilation time by about 20-40 % depending on the schedule if you do not need to keep the original, uncompiled schedule after the compilation. Using `keep_original_schedule = False` in the {class}`~.CompilationConfig` modifies parts of the original schedule, making the original schedule potentially unusable after the function call.

```{note}
The returned schedule references objects from the original schedule if `CompilationConfig.keep_original_schedule = False` is used. Refrain from modifying the original schedule after compilation in this case!
```

```{code-cell} ipython3
config.keep_original_schedule = False

compiler = SerialCompiler(name="Device compile")
comp_sched = compiler.compile(schedule=echo_schedule, config=config)

comp_sched
```

## Scheduling strategies

{attr}`~.QuantumDevice.scheduling_strategy` decides where a schedule's
unaccounted idle time goes. A timing constraint means the same thing under
either strategy, and neither changes how long the schedule takes.

`ASAP`, the default, starts every operation as early as its references allow.
`ALAP` does that first, and then advances each operation into idle time it
cannot otherwise use.

Idle time goes unaccounted for when one device element finishes its own part of
a schedule before something it shares with another element comes up. A use
case is several device elements running in parallel, each with its own wait, in
front of a shared measurement. Under `ASAP` the element with the shorter wait
sits idle in front of that measurement, where it keeps dephasing. Under `ALAP`
the same idle time lands just after the shared reset, where the element is still
in its ground state.

The block below is a Ramsey experiment on two device elements at once. They
share a reset and a measurement, `q0` waits 200 ns between its two gates and
`q1` waits 100 ns. Every operation refers to one added before it, the way any
schedule is written.

```{code-cell} ipython3
from quantify import Schedule
from quantify.enums import SchedulingStrategy
from quantify.operations.gate_library import Measure, Reset, X90


def parallel_ramsey(delay_q0, delay_q1):
    sched = Schedule("parallel ramsey")
    sched.add(Reset("q0", "q1"), label="reset")
    sched.add(X90("q0"), label="q0_first", ref_op="reset", ref_pt="end")
    sched.add(X90("q1"), label="q1_first", ref_op="reset", ref_pt="end")
    sched.add(
        X90("q0"),
        label="q0_second",
        ref_op="q0_first",
        ref_pt="end",
        rel_time=delay_q0,
    )
    sched.add(
        X90("q1"),
        label="q1_second",
        ref_op="q1_first",
        ref_pt="end",
        rel_time=delay_q1,
    )
    sched.add(Measure("q0", "q1"), label="measure", ref_op="q0_second", ref_pt="end")
    return sched


def start_times(schedule, strategy):
    quantum_device.scheduling_strategy(strategy)
    compiled = SerialCompiler(name="Device compile").compile(
        schedule=schedule, config=quantum_device.generate_compilation_config()
    )
    # Start times in ns.
    return {
        name: round(schedulable["abs_time"] * 1e9)
        for name, schedulable in compiled.schedulables.items()
    }


{
    "ASAP": start_times(parallel_ramsey(200e-9, 100e-9), SchedulingStrategy.ASAP),
    "ALAP": start_times(parallel_ramsey(200e-9, 100e-9), SchedulingStrategy.ALAP),
}
```

The reset ends at 200000 ns and every gate is 20 ns long. Under `ASAP` both
elements start their first gate there, and `q1` finishes its second gate at
200140 ns, 100 ns before the measurement starts at 200240 ns. Under `ALAP` both
of `q1`'s gates move 100 ns later, so `q1` spends that 100 ns idle straight
after the reset and its second gate ends exactly where the measurement begins.
`q0`, the reset, the measurement and the total length are identical under both.

Nothing in that schedule says `q1` may not run later. Two operations that share
a device element and do not overlap are in a fixed order anyway, so `ALAP` may
move `q1`'s gates towards the measurement but never past it. Operations that do
overlap are left where they are, so operations meant to run together are never
pulled apart.

To hold two operations at a fixed offset, give the constraint the same reference
point at both ends, for example `ref_pt="start"` together with
`ref_pt_new="start"`. A pair held that way moves as one and `ALAP` never opens a
gap between them.

## Several timing constraints on one schedulable

A schedulable can carry more than one timing constraint.
{meth}`~.Schedule.add` gives it the first one and
{meth}`~.Schedulable.add_timing_constraint` adds the rest. Every constraint is a
lower bound, so the schedulable starts once all of them have been met, which
means the latest one decides.

A shared operation needs one constraint per branch. In the block above the
measurement refers to `q0`'s branch only, which is fine while `q0` waits the
longer of the two delays. Swap the delays and that single constraint lets the
measurement start while `q1` is still mid-gate.

```{code-cell} ipython3
# `q1` now waits the longer of the two, so its branch is the one that finishes
# last.
per_branch = parallel_ramsey(100e-9, 300e-9)
per_branch.schedulables["measure"].add_timing_constraint(
    ref_schedulable="q1_second", ref_pt="end"
)

{
    "measurement refers to q0 only": start_times(
        parallel_ramsey(100e-9, 300e-9), SchedulingStrategy.ASAP
    ),
    "one constraint per branch": start_times(per_branch, SchedulingStrategy.ASAP),
}
```

With one constraint the measurement starts at 200140 ns while `q1`'s second gate
runs at 200320 ns. With one constraint per branch it waits for whichever branch
finishes last, and starts at 200340 ns.
