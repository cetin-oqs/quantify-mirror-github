## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias(?))
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff**

## Highlights

*(empty)*

### Breaking changes

## Quantify-scheduler

### Merged MRs (highlights)

- Remove pulsar references (quantify-scheduler!893)
- Fix types in `Schedule.add` (quantify-scheduler!907)
- Only start instruments that are in compiled instructions (quantify-scheduler!909)
- Implement `NotImplementedError` for `SetClockFrequency` when compiling to zhinst hardware. (quantify-scheduler!910)

## Quantify-core

### Merged MRs (highlights)

- Silence `PytestRemovedIn8Warning` warnings in pytest (quantify-core!508)
- Add `QubitFluxSpectroscopyAnalysis` (quantify-core!495)
- Add `ReadoutCalibrationAnalysis` (quantify-core!474)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

A few small merge requests on core are ready to be merged.

## Requested discussions / Any other business

### Running continuous wave signals in quantify (Adam)

> I would like to propos a topic for the developers meeting: CW signals in quantify (summarized in this issue: quantify-scheduler#464)

notes from the 01/02/2024 developer's meeting:

- in a quantify `Schedule` everything is defined as a pulse. 
- this makes it difficult to make it work with instruments that are always on.
- there should be a general solution to all use-cases.
  - things to keep in mind:
  - a CW signal should be on during the entire experiment
  - turning DC off and on between schedules might cause voltage jumps (bad)
  - can be both static (dc offset) or dynamic such as a VNA sweep
- Should it be part of the `Schedule` (e.g. `Resources`, or something else), or part of `InstrumentCoordinator` or `MeasurementControl`?
- One downside of `InstrumentCoordinator` is that it is built to work with `ScheduleGettable`, and support for CW pulses might require something else than `ScheduleGettable`. 
- playing a CW pulse should be handled by a compilation node, to make life easy for users (so that they can just say: please do VNA or please do spectroscopy).

@adamorangeqs will organize a technical meeting next week to think more about this topic.

### Allowing for both input and output lines of readout to be specified within `Connectivity`
> Currently, quantify doesn't allow to specify both the readout lines and raises an error. It would be good to allow this for the readout modules which would also enable us to make `Connectivity` a directed graph @avarshiny.

Victor might have implemented support for this. @victor will talk to @avarshiny

## Pending topics (for next DMs)



### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
