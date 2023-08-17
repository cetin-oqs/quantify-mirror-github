## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

*(empty)*

### Breaking changes

- Qblox backend - Rename `is_within_grid_time ` helper function to `is_within_half_grid_time` (quantify-scheduler!753)
- Qblox backend - Strictly requires v0.11.x of the `qblox-instruments` package (quantify-scheduler!723)

## Quantify-scheduler

### Merged MRs (highlights)

- Qblox backend - Added warning if waveform playback or acquisition is interrupted by another waveform or acquisition, respectively (quantify-scheduler!744, quantify-scheduler#436)
- Qblox backend - Hotfix for quantify-scheduler!723: turn on channel map parameters associated with inputs for the cases of output io names (e.g. `complex_output_0`) defined in readout modules. (quantify-scheduler!760)
- Documentation - Restore Qblox documentation on using the old-style hardware config (quantify-scheduler!761)
- Documentation - Fix broken xarray display in docs (propagate from quantify-core!470) (quantify-scheduler!762)

## Quantify-core

### Merged MRs (highlights)

- Analysis - Added analysis class for qubit spectroscopy (quantify-core!463)
- Documentation - Fix broken xarray display in docs and resolve sphinx warnings (quantify-core!470)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Data types in Quantify datasets

> @slavoutich: I believe that data types we use for storing data in datasets are unnecessarily heavy and perhaps we should introduce more compact conventions for them on the acquisition protocol. Example: in ThresholdedAcquisition protocol, we store 0 or 1 in int32 (on Windows) or int64 (on Linux), whereas int8 would be completely enough and datasets would be significantly smaller.

### Implicit timing constraints at `Schedule.add` level

> @djweigand: I'd like to refactor such that the timing constraint is always filled by Schedule.add when not explicitly specified (default case) instead of determine_absolute_timing . This seems to have no functional impact and makes the logic much clearer, but I'd like to check if there are edge cases I forgot where this is not possible.

### Specifying timing contraints relatively to the root and the end of the schedule

> @djweigand: For subscheduling, it would be useful to have access to the root and ideally also the end of a schedule. As a similar discussion came up with as late as possible scheduling, I'd like to align.

## Pending topics (for next DMs)

### Presentation on newly introduced ThresholdedAcquisition

> @rsokolewicz will present after holidays so we have larger audience

### Requirements for raw and processed dataset

> @ereehuis will distill the requirements for the dataset / acq redesign from the available writings; important distinction:
> - requirements for the raw dataset
> - requirements for the processed dataset

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st
