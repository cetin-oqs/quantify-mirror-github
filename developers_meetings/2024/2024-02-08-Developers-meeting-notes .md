## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias(?))
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff**

## Highlights

Discussion regarding support of Continuous Wave signals in quantify-scheduler (https://gitlab.com/quantify-os/quantify-scheduler/-/issues/464). One idea for implementation from @slavoutich is in MR https://gitlab.com/quantify-os/quantify-core/-/merge_requests/514 (Docs - https://quantify-os.gitlab.io/-/quantify-core/-/jobs/6118049859/artifacts/docs/_build/html/dev/design/hal.html)

### Breaking changes

## Quantify-scheduler

### Merged MRs (highlights)

- Updates from ruff (quantify-scheduler!922)

## Quantify-core

### Merged MRs (highlights)

- Add option to prevent auto-scaling in `set_xlabel` and `set_ylabel` (quantify-core!512)
- Resolve `argmin` and `argmax` deprecation warning (quantify-core!513)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

A few small merge requests on core are ready to be merged.

## Requested discussions / Any other business

### Overriding settings in operations @rsokolewicz

https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/920 - MR to allow users to pass settings to operations by overriding existing setting. 

**Questions to discuss**
1. Should this behaviour be extended to all gates?
2. How should this work when sweeping parameters with measurement control? (See discussion https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/920#note_1760127912)

### Other @rsokolewicz
MR https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/915 (changing a sign convention of DragPulse when doing a X180 and Z180 pulse/gate) 

## Pending topics (for next DMs)

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
