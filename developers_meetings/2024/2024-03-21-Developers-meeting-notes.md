## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias, picked up by: Varshiny)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff**

## Highlights

### Breaking changes

## Quantify-scheduler

### Merged MRs (highlights)

- Feature: Allow gates to be device compiled to schedules, add Hadamard gate (quantify-scheduler!904) 
- Qblox: Refactor qblox cluster module components (quantify-scheduler!931) 
- Fix: Remove StitchedPulse conversion in pulse diagram (quantify-scheduler!935)
- Fix: Small refactor of fixtures (quantify-scheduler!918) 
- Fix: Remove trivial name check in Schedule instantiation (quantify-scheduler!848) 
- Feature: Documentation on the acquisition framework (quantify-scheduler!929)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Acquisition implementation @gdenes

User interface - https://gitlab.com/groups/quantify-os/-/epics/5#2-implementation-plan-for-quantify-scheduler, (quantify-scheduler!900) 

## Backlog/Updates

- Follow-up - versioning for hardware config @v_palomar
- Release quantify-core
- Discuss run adaptive MR in quantify-core 
- Update quantify-scheduler!887 with main, add documentation on ZI installation @avarshiny
- Qblox looks into merging quantify-core!472 and quantify-core!493
- Backend splitoff MR by @ThomasMiddelburg - check from OQS side - (quantify-scheduler!934)
- Branch splitoff decision meeting the first week of April - @ThomasMiddelburg
- Update Epic 5(acquisition epic) based on recent developments - @slavoutich