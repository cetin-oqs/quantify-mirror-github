## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) 
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Update LICENSE copyright year
- Qblox: New style qblox compiler (quantify-scheduler!1036) 
- Fix: Optimize validate_overlapping_pulses and introduce new performance notebook (quantify-scheduler!1056)
- Feature: `LongTimeTrace` dispersive measurement compilation fixes with reset clock phase and gate pulse amp (quantify-scheduler!1053)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### changelog @rsokolewicz
We've discussed this in the past a few times that it's you often get merge conflicts in the changelog and that is annoying. we had some old ideas:
change the merge strategy for changelog from merge to both. This fixes headaches during development, but after a release sometimes entries are moved from Unreleased to Release
## Backlog/Updates

- Robert makes an EPIC for quantify 1.0 to keep track of features to be introduced in the 1.0 release
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Make the split-merge prototype in quantify repo into an MR for review. 
- Quantify Hackathon 🚨
- Adaptive measurement MR in quantify-core
- Discuss internally (both OQS and QBlox) what the date for the planning session should be - last week of August or first week of September
