## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)
- https://gitlab.com/groups/quantify-os/-/epics/2 **Documentation, User Guide and add _New Tutorials_** (spearheaded by: Robert, Edgar, Daniel)

- **Parallel work**:
  1. Clean up open tickets (~~232~~ **222** open [board](https://gitlab.com/groups/quantify-os/-/boards)) :hourglass:

## Highlights

`quantify-core-0.7.2` is released, fixing installation with `qcodes-0.38`.

### Breaking changes

*(empty)*

## Quantify-scheduler

### Merged MRs (highlights)

- Operations - Introduce the `StitchedPulse`, an Operation that can be composed of AWG offset instructions and waveforms, and the `StitchedPulseBuilder` which can be used to create `StitchedPulse`s (quantify-scheduler!588, quantify-scheduler!666).
- Qblox backend - Add the `marker_debug_mode_enable` parameter to the hardware configuration, which toggles markers at the start of operations on inputs and outputs where it is set to True (quantify-scheduler!606).
- Compilation - Move `ModulationFrequencies` to `CompilationConfig.hardware_options` (quantify-scheduler!660)

## Quantify-core

### Merged MRs (highlights)

- QCoDeS - Add qcodes-loop as dependency to ensure `InstrumentMonitor` runs correctly (quantify-core!452)
- Analysis - Allow adding additional arguments to `create_figures()` method of classes that inherit from `BaseAnalysis` (quantify-core#364, quantify-core!454)
- Visualization - `set_xlabel`, `set_ylabel` and `set_cbarlabel` now add an offset to the values displayed on the tick labels, if that is needed to properly display small ranges with a large offset (quantify-core!450, quantify-core#165)

## Requested discussions / Any other business

### @slavoutich: voltage biasing support in Qblox

> I am aware that there is work actively going in supporting voltage biasing of qubits, that will perhaps allow
> to remove a current source from racks. I want to check how it is going.

## Review open (external) MRs

Given the somewhat decreased number of open MRs, we should be able to review using:
- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Pending topics (for next DMs)

*(empty)*

