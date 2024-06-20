## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) (on-hold)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** 
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Feature: Deprecate old-style hardware config (quantify-scheduler!1002) 
- Feature: Compile dispersive measurements to subschedules (quantify-scheduler!997)
- Fix: Pin numpy version to <2.0 if using python 3.9 (quantify-scheduler!1010) 
- Qblox: Minimal refactor on ConditionalReset (quantify-scheduler!1008)
- Fix: Remove unnecessary schedule helper functions (quantify-scheduler!1011)
- Feature: Add Rxy gate with hermite pulses to NV Center backend (quantify-scheduler!1009)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Overriding device parameters on gate level operations @gdenes @npiot

Should we allow, and how to override device parameters on gate level operations?

There are several ways to solve it:
- adding kwargs to gate operations to override device parameters,
- adding a dedicated argument for gate operations,
- making it possible to use qubit names (and maybe other stuff) on device-level operations,
- not allowing this kind of gate-device level mixing at all 

Refer (quantify-scheduler!920)

## Backlog/Updates

- Robert makes an EPIC for quantify 1.0 to keep track of features to be introduced in the 1.0 release
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Make the split-merge prototype in quantify repo into an MR for review. 
- Quantify Hackathon 🚨

## Notes 


