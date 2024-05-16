## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) (on-hold)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias, picked up by: Varshiny)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

✨ New release of quantify-scheduler - 0.20.1 ✨

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Fix: Convert transmon-specific hardware configs in test suite and docs to new style (quantify-scheduler!972) 
- Feature: Allow any clock name for digital channels (quantify-scheduler!967) 
- Qblox: Refactor Qblox compiler and add QTM-related classes (quantify-scheduler!937)
- Fix: Fix large warning message spam in tests (quantify-scheduler!977)
- Feature: Add interface for hardware distortion correction protocols (quantify-scheduler!789)

## Quantify-core

- Fix: Use consistent colormap in the Basic2DAnalysis and allow overwrite (quantify-core!521)

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Measurement Control @rsokolewicz

Make measurement control easier to use to run a single schedule in batched mode without having to set a dummy settable - quantify-core!522.

## Backlog/Updates

- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Make the split-merge prototype in quantify repo into an MR for review. 

## Notes 


