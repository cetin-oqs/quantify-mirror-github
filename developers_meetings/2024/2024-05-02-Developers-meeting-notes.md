## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) (on-hold)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias, picked up by: Varshiny)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Qblox: Make transmon tests compatible with QbloxHardwareCompilationConfig validation (quantify-scheduler!964) 
- Qblox: Allow operations to live on a 1ns timegrid (quantify-scheduler!936)

## Quantify-core

- Fix: Fix MeasurementControl.measurement_description (quantify-core!520)

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Hardware config @rsokolewicz

The compiler now accepts two styles of hardware configs: "old style" in the form of a dict, and the new style (hardware options, connectivity and something). We would like to deprecate the use of a bare dictionary.

## Backlog/Updates

- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Remove resolve control flow compilation node and add flatten schedule as compilation node within specific backends. 
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Make the split-merge prototype in quantify repo into an MR for review. 

## Notes 


