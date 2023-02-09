# Epics (APSMM23 release)

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize hardware configuration** (spearheaded by: Edgar)
  - https://gitlab.com/quantify-os/quantify-scheduler/-/issues/332 Update CompilationConfig with high-level structure
- https://gitlab.com/groups/quantify-os/-/epics/2 **Documentation, User Guide and add _New Tutorials_** (spearheaded by: Daniel)
- **Parallel work**:
  1. [milestone 3](https://gitlab.com/groups/quantify-os/-/milestones/3)  Quantify Platform release aka The Website :tm: (remaining: website + RTD replacement)
  1. Remove deprecated code / usage
  1. Clean up open tickets (~~256~~ **259** open and counting [board](https://gitlab.com/groups/quantify-os/-/boards))
  1. Fast feedback in Quantify (first MRs) (Qblox)
  1. https://gitlab.com/quantify-os/quantify-scheduler/-/issues/320 ProfiledScheduleGettable needs refactoring (Qblox)
  1. https://gitlab.com/quantify-os/quantify-scheduler/-/compare/main...QAE-472-Draft-parallel-hardware-prepare-support (Qblox)
  1. ...

## Highlights

`quantify-core-0.7.0` and `quantify-scheduler-0.11.1` have been released.

### Breaking changes

- Qblox backend - `"input_att"` can be the property of `"complex_input_0"` and `"complex_output_0"`, but not both at the same time for QRM-RF (!596, !597)

## Quantify-scheduler

### Merged MRs (highlights)

- Visualization - Make box separation in circuit_diagram_matplotlib always equal to one (!589)
- Compilation - Add `determine_relative_latencies` that determines latencies for all port-clock combinations in the hardware config relative to the minimum latency (!566, #379)
- Qblox backend - `"input_att"` can be the property of `"complex_input_0"` and `"complex_output_0"`, but not both at the same time for QRM-RF (!596, !597)

## Quantify-core

### Merged MRs (highlights)

*(empty)*

## Requested discussions / Any other business

### State of the epic 5 (Data handling)

@slavoutich: Current state of the data handling is following:
- `quantify-scheduler` has [(almost) implemented](https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/550) internal machinery to return datasets out of `retrieve_acquisition()`.
- `quantify-core` has [(almost) implemented](https://gitlab.com/quantify-os/quantify-core/-/merge_requests/408) machinery to receive structured data from gettables.

Next step will be actually implementing new-style `ScheduleGettable` in `quantify-core` that returns `xarray` data instead of list of arrays (current behavior).

The problem with that is that it will lead to the change of the dataset structrue and therefore we'll need to gradualy port over lots of analysis, ensure that plotmon will still work, etc.
That will take a lot of time.

## Review open (external) MRs

Given the somewhat decreased number of open MRs, we should be able to review using:
- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Pending topics (for next DMs)

*(empty)*

