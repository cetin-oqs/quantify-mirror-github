## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

`quantify-scheduler-0.17.0` is released! See [changelog](https://gitlab.com/quantify-os/quantify-scheduler/-/blob/main/CHANGELOG.md?ref_type=heads#0170-2023-10-20) for details.

### Breaking changes

*(empty)*

## Quantify-scheduler

### Merged MRs (highlights)

- Documentation: Improve Quantify logos. (quantify-scheduler!826)
- Infrastructure: Upgrade to `pydantic` V2 functionality (instead of importing from the legacy V1 module). (quantify-scheduler!714)
- Qblox backend: Improve compilation time for updating ports and clocks. (quantify-scheduler!830)
- Qblox backend: Add `debug_mode` compilation config parameter to align the q1asm program (replaces the `align_qasm_fields` setting); set to `True` for diagnostic report. (quantify-scheduler!822)
- Documentation: Update documenation for control flow. (quantify-scheduler!833)
- Documentation: Update documenation and tests for TriggerCount acquisition. (quantify-scheduler!829)
- Qblox backend: Absolute amplitude tolerance of waveform index suppression set to `2/constants.IMMEDIATE_SZ_GAIN` which prevents uploading of all gain-zero waveforms. (quantify-scheduler!842)
- Gettable - Include quantify dependency versions in the diagnostics report (`ScheduleGettable.initialize_and_get_with_report`). (quantify-scheduler!832)

## Quantify-core

### Merged MRs (highlights)

- Documentation: Improve Quantify logos. (quantify-core!497)
- Documentation: Add Documentation badge to README. (quantify-core!498)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Backend-specific default in Quantify

> @tobiasbonsen: I have a requested discussion for tomorrow's dev meeting: quite some pulses/acquisitions in the operations library use backend-specific defaults (examples: SetClockFrequency, NumericalWeightedIntegrationComplex). We'll need to get rid of those at some point. Depending on the instance that may mean removing/changing the default or moving the operation to a backend-specific operations library. Highlighting two examples:
>
> 1. For the SetClockFrequency, I think it makes sense to make the duration default to 20 ns in the determine_absolute_timing (choosing this value because it works for 1,2,4,5,10 ns grid times) and filling up that duration with wait statements in the backends where needed. That would introduce some idle time in the cases where the backend-specific duration of this operation is shorter, but that can be avoided/optimized by specifying the backend-specific duration upon schedule creation.
> 2. Maybe we should move the StitchedPulse to a qblox-specific library, since I'm not sure how well that generalizes to other backends.
>
> @djweigand: My two cents:
>
> 1. We are working on some improvements where the default could be reduced to zero. Might even be a better default?
> 2. Sounds good with me - we will need to do some refactoring of this anyway in the near(ish) future, and it is a very low level thing.

## Pending topics (for next DMs)

### Requirements for raw and processed dataset

> @ereehuis will distill the requirements for the dataset / acq redesign from the available writings; important distinction:
> - requirements for the raw dataset
> - requirements for the processed dataset

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st

### Reorganization of schedule library

> @ereehuis, @djweigand

