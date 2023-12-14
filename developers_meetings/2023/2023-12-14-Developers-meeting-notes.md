## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

*(empty)*

### Breaking changes

- Pulses - The phase argument for `SquarePulse` has been removed. (quantify-scheduler!867)

## Quantify-scheduler

### Merged MRs (highlights)

- Compilation - Add helper functions and validators to convert old-style hardware config dicts to new-style `HardwareCompilationConfig` datastructures. (quantify-scheduler!843)
- Compilation - Allow `MarkerPulse`s to be appended to other operations. (quantify-scheduler!867)
- Acquisition - Add `acq_channel` argument to `Measure` operation and make `acq_channel` device element accept hashable types. (quantify-scheduler!869)
- Qblox backend - Remove "imag" sequencer mode from qblox backend, rename `io_name` to `channel_name` and `path0`/`path1` to `path_I`/`path_Q`. (quantify-scheduler!870)
- Testing - Silence some warnings when running pytest. (quantify-scheduler!872)

Victor mentions there is a small bug in (quantify-scheduler!843), where the hardware validator is not called when passing old-style hardware compilation configs. 
Similarly, in (quantify-scheduler!870), the user will not see the future warnings when using old-style channel names. These should be fixed before releasing. 

## Quantify-core

### Merged MRs (highlights)

- Visualisation - Ensure that `plot_2d_grid` plots x and y axes in the correct order for both ascending and descending arrays (quantify-core!500, quantify-core#369)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

*(empty)*

## Pending topics (for next DMs)

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st
