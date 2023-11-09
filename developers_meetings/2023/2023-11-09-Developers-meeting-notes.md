## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

`quantify-scheduler-0.17.1` is released with a hotfix for `QuantumDevice` snapshotting functionality using QCoDeS at the cost of reverting to weak reference problems described in quantify-scheduler#442 (see quantify-scheduler#452, quantify-scheduler!846).
Proper fix is coming with quantify-scheduler!855 (not released yet).

### Breaking changes

*(empty)*

## Quantify-scheduler

### Merged MRs (highlights)

- Documentation - Update outdated connectivity docs (quantify-scheduler!856)
- QuantumDevice - Store element and edge instrument references in quantum device. (quantify-scheduler!855, quantify-scheduler#442)

## Quantify-core

### Merged MRs (highlights)

*(empty)*

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Peroidic performance review

> @gdenes: Requested discussion: This proposition for periodic performance checks for changes.
> https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/851

People like the setup

Gabor to add to the docs how to manually run on new notebook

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

SetClockFrequency: 
- Daniel: just set to zero, and let user make sure it is right

For some operations were there is vendor specific duration, default duration can be zero 
- This would then be handled in the backend

For operations requiring vendor specific duration and default zero is not possible, we would require the user to supply duration for it in the schedule

StitchedPulse: Let's move to Qblox specific

We'll need to probably split determine_absolute_timing into hardware agnostic and hardware specific at some point

### Timing table adjustments

> @rsokolewicz 
>
> in quantify-scheduler!852 I want to make some changes to CompiledSchedule.timing_table:
> - fix a FutureWarning from pandas
> - add more columns (e.g. acquisition_type and pulse_type)
> - sort by time
> question is if we want all of those as part of the MR.

Remove the two columns, and sort by absolute time


## Pending topics (for next DMs)

### Requirements for raw and processed dataset

> @ereehuis will distill the requirements for the dataset / acq redesign from the available writings; important distinction:
> - requirements for the raw dataset
> - requirements for the processed dataset

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st
