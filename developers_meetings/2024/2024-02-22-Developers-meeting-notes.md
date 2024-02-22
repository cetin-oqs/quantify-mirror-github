## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias, picked up by: Calvin, Varshiny)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff**

## Highlights

✨ New release of quantify-scheduler - 0.18.1 ✨

### Breaking changes

- Acquisition channel ordering in ScheduleGettable (quantify-scheduler!924)

## Quantify-scheduler

### Merged MRs (highlights)

- Adjust acquisition channel ordering in ScheduleGettable (quantify-scheduler!924)
- Add new acquisition protocols (quantify-scheduler!880)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

A few small merge requests on core are ready to be merged.

- Gabor is going to review quantify-scheduler!817, Daniel will quickly scan through.
- quantify-scheduler!773 can be closed.

## Requested discussions / Any other business

### Continuous Wave signals in quantify @adamorangeqs @rsokolewicz

> Following the discussion, we had a few points on implementation in https://gitlab.com/quantify-os/quantify-scheduler/-/issues/464 and a nice MR from @slavoutich (quantify-core!514). Continuing the discussion here.

We are going to make a technical meeting after APS march meeting about control flow in general (loops, CW signals, etc.)
@adamorangeqs will organize this meeting around end of March.

### Update on implementing Reference Magnitude (https://gitlab.com/quantify-os/quantify-scheduler/-/issues/465)

Qblox has capacity to do it in summer. OrangeQS will make a first implementation for Zurich Instruments backend, and Qblox can draw inspiration from it.

## Backlog

### Control flow technical meeting

@adamorangeqs will organize around the end of march
