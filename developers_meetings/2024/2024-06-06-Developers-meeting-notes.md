## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) (on-hold)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** 
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Qblox: Make nv center tests compatible with QbloxHardwareCompilationConfig validation (quantify-scheduler!966) 
- Feature: Add compilation of MarkerPulse for QTM (quantify-scheduler!975)
- Fix: Subschedule serialization (quantify-scheduler!992) 
- Fix: Tau definitions in time domain schedules (quantify-scheduler!810)
- Qblox: Remove warning when latency corrections are not on a 4ns timegrid for Qblox backend (quantify-scheduler!994)
- Fix: Add copy button to documentation code cells (quantify-scheduler!993)

## Quantify-core

- Fix: Add overloads to 'wrap_text' for better type hinting (quantify-core!523)

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Usage of `helpers.schedule` functions @gdenes

How much do Users need the functions within `helpers.schedule` such as `get_port_timeline`, `get_total_duration`, `get_operation_start` and `get_operation_end`

## Backlog/Updates

- Robert makes an EPIC for quantify 1.0 to keep track of features to be introduced in the 1.0 release
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Make the split-merge prototype in quantify repo into an MR for review. 
- Quantify Hackathon !!!

## Notes 


