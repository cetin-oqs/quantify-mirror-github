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

## Requested discussions / Any other business

### Data types in `grid_setpoints`

> @ThomasMiddelburg: I'd like to have a brief discussion about `grid_setpoints` casting everything you pass to the same data type. As the warning in the docstring predicted, this is leading to some issues with strict (integer) validators in qblox-instruments. I have a few possible solutions I'd like to discuss.

## Pending topics (for next DMs)

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st
