## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

*(empty)*

### Breaking changes

*(empty)*

## Quantify-scheduler

### Merged MRs (highlights)

- Qblox ICCs - Fix to allow running `ScheduleGettable` with option `always_initialize=False`. (quantify-scheduler!868)
- Subscheduling - Fix missing resources in nested schedule. (quantify-scheduler!877)

## Quantify-core

### Merged MRs (highlights)

*(empty)*

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

Tobias will have a look at core MR !501 (Timo)

## Requested discussions / Any other business

### Data types in `grid_setpoints`

> @ThomasMiddelburg: I'd like to have a brief discussion about `grid_setpoints` casting everything you pass to the same data type. As the warning in the docstring predicted, this is leading to some issues with strict (integer) validators in qblox-instruments. I have a few possible solutions I'd like to discuss.

Proposed solutions:
- Add optional data types attribute to MeasurementControl that has same dimensions as settables and contains types to cast to, or None.

Slava: why do we need numpy in meas_ctrl.grid_setpoints? Can we not just use itertools product? Then there will be no typecasting.
-> Thomas: we do require numpy array in other places in the code, and it helps with indexing.

- Use a numpy structured array, which allows mixed data types.

Timo: sometimes settables could also be strings, which is not supported by the proposed typecasting solution.

Tobias: We also ran into this issue before with the Qblox attenuations. -> Timo: Then, we worked around this by casting back to ints in the Qblox backend.

Timo: can we use xarray functionality for this? Since we are already using it in the grid_setpoints function.
- Gabor: this might not work, mixing data types within 1 xarray dimension is not allowed
- Timo: but 1 data type per settable should be sufficient and should work

Thomas will investigate these approaches further and report back.

> Slava: comment on acquisition redesign MR !869:
- we are adding `acq_channel` argument to `Measure` (exposing it at the circuit-level API)
- In some cases we might have different `Measure` acquisition protocols for the same `DeviceElement` -> these would need a different `acq_channel`
- However, maybe it is better to customize the `DeviceElement` in this case, adding two different `Measure` operations, each with its own `acq_channel` -> this avoids mixing circuit-level and device-level APIs

Gabor: this does not allow having multiple acquisition channels for the same `DeviceElement` submodule (operation) and this was a requirement for the acquisition redesign.

Tobias: how about the different acquisition protocols in the current `Measure` -> these can not be mixed within the same `Schedule`

So is it really required to mix different acquisition protocols for the same `DeviceElement` submodule (operation) within the same `Schedule`?

We should gather more opinions on this -> Slava will align with Damaz on this.

## Pending topics (for next DMs)

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st
