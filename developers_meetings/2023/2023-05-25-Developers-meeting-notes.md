## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)
- https://gitlab.com/groups/quantify-os/-/epics/2 **Documentation, User Guide and add _New Tutorials_** (spearheaded by: Robert, Edgar, Daniel)

- **Parallel work**:
  1. Clean up open tickets (~~215~~ **199** open [board](https://gitlab.com/groups/quantify-os/-/boards)) :hourglass:

## Highlights

- ReferenceMagnitude is implemented as an interface, but not implemented in the compilation. Currently, if it is specified compilation emits a warning.
- quantify-scheduler!653 introduces Graphviz as a dependency, which is very undesirable and we are thinking how to adjust it now.

### Breaking changes

*(empty)*

## Quantify-scheduler

### Merged MRs (highlights)

- Compilation - Introduced new `ReferenceMagnitude` parameter for pulses to allow specification of amplitudes and powers over different orders of magnitude (using variable attenuations, for example) (quantify-scheduler!652, quantify-scheduler!684)
  - Currently, only the user interface is implemented - changes to the backends will be made later (quantify-scheduler#413)
  - The code is backwards compatible, i.e., all schedules remain valid, but pulse amplitudes are not backwards compatible and will need adjustment / re-calibrating
  - If `ReferenceMagnitude` is set, `RuntimeWarning` is emitted.
- Qblox backend - Lowering the minimum time between acquisitions to 300 ns (quantify-scheduler!676, quantify-scheduler#369)
- Operations - The function `convert_to_numerical_pulse` has been added, which can be used to convert `StitchedPulse` to `NumericalPulse` (quantify-scheduler!665).
- Documentation - Fix double graph compile figure and some polish" (quantify-scheduler!681)
- Documentation - Add `UML_class_diagrams` notebook for visualizing class hierarchies (quantify-scheduler!653)
  - N.B. This MR introduces Graphviz as a dependency, which is very undesirable and we are thinking how to adjust it now.
- Gettables - When `ScheduleGettable.get()` is called and the associated `InstrumentCoordinator` returns nothing (for example, if the hardware configuration was never set), this will no longer raise a KeyError from the xarray module. Instead, a more helpful error is raised before the data processing (quantify-scheduler!671).
- Compilation - Support batched frequencies in schedule resources (quantify-scheduler!670)
- Compilation - Move `PowerScaling` (gain/attenuation) to `CompilationConfig.hardware_options` (quantify-scheduler!673)
- Qblox backend - Compilation uses `math.isclose` instead of `numpy.isclose` in certain cases to improve compile time (quantify-scheduler!682)

## Quantify-core

### Merged MRs (highlights)

*(empty)*

## Requested discussions / Any other business

*(empty)*

## Review open (external) MRs

Given the somewhat decreased number of open MRs, we should be able to review using:
- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Pending topics (for next DMs)

### Requirements for raw and processed dataset

> @ereehuis will distill the requirements for the dataset / acq redesign from the available writings; important distinction:
> - requirements for the raw dataset
> - requirements for the processed dataset

