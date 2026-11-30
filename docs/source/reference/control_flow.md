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

(sec-control-flow)=

# Control flow

Complex schedules can be constructed from pulses, gates and schedules using control flow. The {class}`~.operations.control_flow_library.ConditionalOperation` can be added to a Schedule, or to another control flow operation. Note: {class}`~.operations.control_flow_library.ConditionalOperation` cannot be added to another conditional, because currently nested conditionals are not supported.

(sec-control-flow-subschedule)=

## Adding schedules to a schedule ("subschedules")

A schedule can be added to a schedule just like an operation.

This is useful e.g. to define a custom composite gate:

```{code-cell} ipython3
from quantify.operations.gate_library import X, Y90
from quantify import Schedule

def hadamard(qubit: str) -> Schedule:
    hadamard_sched = Schedule("hadamard")
    hadamard_sched.add(X(qubit))
    hadamard_sched.add(Y90(qubit))
    return hadamard_sched

my_schedule = Schedule("nice_experiment")
my_schedule.add(X("q1"))
my_schedule.add(hadamard("q1"))
```

Note: The `repetitions` argument of all but the outermost Schedules is ignored. Schedules can be nested arbitrarily. Timing constraints relative to an inner schedule interpret the inner schedule as one continuous operation. It is not possible to use an operation within a subschedule from outside as reference operation.

(sec-control-flow-loops)=

## Repetition loops

The `body` of a {class}`~.operations.control_flow_library.LoopOperation` will be repeated `repetitions` times.

This can be used to efficiently implement sequential averaging without running over the instruction limit of the hardware:

```{code-cell} ipython3
import numpy as np
from typing import Union
from quantify.operations.control_flow_library import LoopOperation
from quantify.operations.gate_library import Reset, Measure

def t1_sched_sequential(
    times: Union[np.ndarray, float],
    qubit: str,
    repetitions: int = 1,
) -> Schedule:
    times = np.asarray(times)
    times = times.reshape(times.shape or (1,))

    schedule = Schedule("T1")
    for i, tau in enumerate(times):
        inner = Schedule(f"inner_{i}")
        inner.add(Reset(qubit), label=f"Reset {i}")
        inner.add(X(qubit), label=f"pi {i}")
        inner.add(
            Measure(qubit),
            ref_pt="start",
            rel_time=tau,
            label=f"Measurement {i}",
        )
        schedule.add(LoopOperation(body=inner, repetitions=repetitions))
    return schedule
```

Hardware averaging works as expected. In `BinMode.APPEND` binning mode, the data is returned in chronological order.

```{note}
Loops are an experimental feature and come with several limitations at this time, see below.
```

### Limitations

1. The time order for zero-duration assembly instructions with the same timing may be incorrect, so verify the compiled schedule (via the generated assembly code). Using loops to implement sequential averaging for qubit spectroscopy is verified to work as expected. Known issues occur in using `SetClockFrequency` and `SquarePulse` with duration > 1us at the beginning or end of a loop, for example:

```{code-cell} ipython3
from quantify.operations.pulse_library import SquarePulse

schedule = Schedule("T1")
schedule.add(
    LoopOperation(
        body=SquarePulse(
            amp=0.3,
            port="q0:res",
            duration=2e-6,
            clock="q0.ro",
        ),
        repetitions=3
    )
)
```

### Safe use with the limitations

To avoid the limitations mentioned above, it is strongly recommended to use loops only with subschedules, with no operations overlapping with the subschedule. Adding wait times before and after loops ensures that everything works as expected:

```{code-cell} ipython3
from quantify.operations.pulse_library import IdlePulse, SquarePulse

inner_schedule = Schedule("inner")
inner_schedule.add(IdlePulse(16e-9))
# anything can go here
inner_schedule.add(
    SquarePulse(
        amp=0.3,
        port="q0:res",
        duration=2e-6,
        clock="q0.ro",
    )
)
# End the inner schedule with a wait time
inner_schedule.add(IdlePulse(16e-9))

outer_schedule = Schedule("outer")
# anything can go here
outer_schedule.add(IdlePulse(16e-9))
outer_schedule.add(LoopOperation(body=inner_schedule, repetitions=5))
outer_schedule.add(IdlePulse(16e-9))
# anything can go here
```

(sec-control-flow-conditional-reset)=

## Conditional reset (active reset)

Conditional reset, also called active reset, is a measurement-based feedback technique
used to prepare a qubit in the ground state |0⟩ before each experiment shot, replacing
the conventional passive wait (which relies on natural relaxation over a time ~5×T₁).

```{warning}
Currently, conditional reset only works if the qubit's readout and drive are on modules
in the same Qblox cluster. Otherwise the schedule compiles and runs without an error,
but the conditional X is never played. See
{ref}`sec-control-flow-conditional-reset-requirements`.
```

It is composed of two operations:

1. A {class}`~.operations.gate_library.Measure` with
   ``acq_protocol="ThresholdedAcquisition"`` — measures the qubit state and produces
   a binary result (|0⟩ or |1⟩) based on a configurable threshold.
2. A {class}`~.operations.control_flow_library.ConditionalOperation` — plays its
   ``body`` only if the preceding thresholded acquisition on the same qubit returned
   |1⟩. ``ConditionalOperation`` is general-purpose (its body can be any operation or
   subschedule); for conditional reset the body is simply an X gate, which flips the
   qubit back to |0⟩ when triggered.

### Linking the measurement to the conditional gate

The two components are connected via ``feedback_trigger_label``, which must be set to
the same qubit name on both the ``Measure`` and the ``ConditionalOperation``.
``feedback_trigger_label`` is explicit on ``Measure``, but on ``ConditionalOperation``
it is derived from ``qubit_name`` — both must agree:

```{code-cell} ipython3
from quantify.operations.gate_library import Measure, X
from quantify.operations.control_flow_library import ConditionalOperation

# feedback_trigger_label is explicit on Measure...
measure = Measure("q0", acq_protocol="ThresholdedAcquisition", feedback_trigger_label="q0")

# ...but derived from qubit_name on ConditionalOperation - both must agree
conditional_x = ConditionalOperation(body=X("q0"), qubit_name="q0")
```

During hardware compilation, ``compile_conditional_playback`` reads the
``feedback_trigger_label`` on the ``ConditionalOperation`` and resolves it to a
physical ``feedback_trigger_address`` — the hardware channel that carries the
threshold decision from the readout module to the drive sequencer.
If the labels do not match, this resolution fails and the conditional gate will not
be triggered correctly.

### Using conditional reset as a subschedule

{func}`~.operations.measurement_factories.conditional_reset` returns a {class}`~.Schedule`
that can be inserted into any parent schedule with
{meth}`~.schedules.schedule.Schedule.add`, just like any other operation.
The ``feedback_delay`` parameter is the time between the end of the measurement and
the start of the conditional X. It must be longer than the time the hardware takes to
deliver the threshold decision to the drive sequencer (see
{ref}`sec-control-flow-conditional-reset-requirements`).

```{code-cell} ipython3
from quantify.operations import conditional_reset
from quantify.schedules.schedule import Schedule
from quantify.operations.gate_library import X, Measure

FEEDBACK_DELAY = 480e-9  # example value; must exceed your setup's feedback latency

# Conditional reset as a standalone schedule
cr = conditional_reset("q0", feedback_delay=FEEDBACK_DELAY)

# Or embedded in a larger experiment — the qubit is reset before every shot
experiment = Schedule("experiment_with_reset")
experiment.add(conditional_reset("q0", feedback_delay=FEEDBACK_DELAY))
experiment.add(X("q0"))
experiment.add(Measure("q0"))
```

By default the reset's measurement is averaged over the repetitions. To keep the
decision of every shot, pass ``bin_mode=BinMode.APPEND`` (see
{ref}`sec-control-flow-conditional-reset-check`).

### Using the ConditionalReset gate

{class}`~.operations.gate_library.ConditionalReset` is the gate-level form of the same
reset. During compilation, the device element's ``conditional_reset`` entry replaces it
with the subschedule from {func}`~.operations.measurement_factories.conditional_reset`.
The reset's measurement is then always averaged over the repetitions; use the function
directly when you need each shot's decision.

```{code-cell} ipython3
from quantify.operations.gate_library import ConditionalReset

experiment = Schedule("experiment_with_reset_gate")
experiment.add(ConditionalReset("q0", feedback_delay=FEEDBACK_DELAY))
experiment.add(X("q0"))
experiment.add(Measure("q0"))
```

(sec-control-flow-conditional-reset-requirements)=

### Limitations and requirements

Conditional reset is compiled only by the qblox-scheduler backend
({ref}`qblox-scheduler-backend-page`), and it has the following limitations and
requirements on the hardware side. The first two fail without an error: the experiment
runs, but the X is never played.

- **Readout and drive in the same cluster.** The threshold decision travels from the
  readout sequencer to the drive sequencer over the cluster's trigger network, which
  does not connect separate clusters. Neither quantify nor qblox-scheduler currently
  checks this, so make sure the hardware configuration and the wiring put the qubit's
  readout module and drive module in the same cluster.
- **A long enough ``feedback_delay``.** The time the decision takes to reach the drive
  sequencer depends on the setup. Find the shortest delay that works by running the
  check below at a few delays, and keep some margin above it.
- **A calibrated thresholded readout.** The reset is only as good as its decision. Set
  ``acq_threshold`` and ``acq_rotation`` in the qubit's ``measure`` submodule from a
  single-shot readout calibration before using it.
- **A limited number of qubits per schedule.** Each conditionally reset qubit uses one
  feedback trigger address, and qblox-scheduler allows at most
  ``MAX_FEEDBACK_TRIGGER_ADDRESS`` (in ``qblox_scheduler.backends.qblox.constants``) of
  them in one schedule. Compiling a schedule that needs more raises a ``ValueError``.

(sec-control-flow-conditional-reset-check)=

### Checking that the feedback works

Prepare |1⟩ with an X gate, apply the conditional reset, and measure again, keeping both
results of every shot with ``BinMode.APPEND``:

```{code-cell} ipython3
from quantify.enums import BinMode
from quantify.operations.gate_library import Reset


def conditional_reset_check(qubit, feedback_delay, repetitions=1):
    schedule = Schedule("conditional_reset_check", repetitions=repetitions)
    schedule.add(Reset(qubit))
    schedule.add(X(qubit))
    schedule.add(
        conditional_reset(qubit, feedback_delay=feedback_delay, bin_mode=BinMode.APPEND)
    )
    schedule.add(
        Measure(qubit, acq_protocol="ThresholdedAcquisition", bin_mode=BinMode.APPEND)
    )
    return schedule


check = conditional_reset_check("q0", feedback_delay=FEEDBACK_DELAY)
```

Each shot then gives two values, the reset's decision followed by the final result. On
hardware, run it with a batched {class}`~.gettables.ScheduleGettable` that expects two
values per shot:

```python
import numpy as np
from qcodes.parameters import ManualParameter

from quantify.gettables import ScheduleGettable

repetitions = 1000
quantum_device.cfg_sched_repetitions(repetitions)

shot = ManualParameter("shot", unit="#")
shot.batched = True

gettable = ScheduleGettable(
    quantum_device,
    schedule_function=conditional_reset_check,
    schedule_kwargs={"qubit": "q0", "feedback_delay": FEEDBACK_DELAY},
    batched=True,
    max_batch_size=2 * repetitions,  # two values per shot
)
meas_ctrl.settables(shot)
meas_ctrl.setpoints(np.arange(2 * repetitions))
meas_ctrl.gettables(gettable)
dataset = meas_ctrl.run("conditional_reset_check")

reset_bit, final_bit = dataset.y0.values.reshape(-1, 2).T
print(reset_bit.mean(), final_bit[reset_bit == 1].mean(), final_bit.mean())
```

The three printed numbers are:

1. **P(reset bit = 1):** how often the reset saw |1⟩ and played the X. It should be
   close to 1, minus readout error and decay; a value far below that means the readout
   threshold is wrong.
2. **P(final = 1 | reset bit = 1):** of the shots where the X played, how many still end
   in |1⟩. This shows whether the feedback works. If the X never plays (readout and
   drive in different clusters, or ``feedback_delay`` too short), it stays high, as if
   there were no reset.
3. **P(final = 1):** the excited population left after the reset, over all shots.

In a sweep of ``feedback_delay``, the second number drops sharply once the delay is long
enough.

### Replacing the passive reset

A passive {class}`~.operations.gate_library.Reset` idles for the duration set on the
device element (``reset.duration``), typically several T₁. Conditional reset can
replace it at the start of every shot:

```{code-cell} ipython3
from quantify.operations.pulse_library import IdlePulse

experiment = Schedule("pi_pulse_with_conditional_reset", repetitions=1000)
# let the previous shot's readout photons leave the resonator
experiment.add(IdlePulse(1e-6))
experiment.add(conditional_reset("q0", feedback_delay=FEEDBACK_DELAY))
experiment.add(X("q0"))
experiment.add(Measure("q0"))
```

Without the passive wait, each shot starts in the state the previous shot left, and the
residual excited population is set by the reset's readout errors. Each shot is shorter
by the passive reset duration, minus the time the conditional reset takes.
