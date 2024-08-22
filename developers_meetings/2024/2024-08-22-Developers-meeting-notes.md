## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) 
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

✨ New release quantify-scheduler 0.21.1 ✨ 

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Add documentation for the `Timetag`, `TimetagTrace` and `Trace` protocols on the QTM. (!1046)
- Fix deserialization of `BasicElectronicNVElement`. (!1046)
- Make timestamp in filename for `QuantumDevice.to_json_file` optional. (!1063)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
  - Version pin python 3.10 (scheduler and core are conflicting).
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Schedule-as-operation @v_palomar
Just a quick notification, we are planning to soon start converting Schedule into an Operation , as agreed here:  https://gitlab.com/quantify-os/quantify-scheduler/-/issues/463

- @olebiga: No changes in the agreement from OQS side.
- @gdenes: The changes will be split up into smaller MRs. All parts will be properly scoped and discussed at developer's meetings.

## Backlog/Updates

- Robert makes an EPIC for quantify 1.0 to keep track of features to be introduced in the 1.0 release
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Quantify Hackathon 🚨
- Adaptive measurement MR in quantify-core - close MR
- Make a placeholder meeting for Acquisitions formalization ✅
