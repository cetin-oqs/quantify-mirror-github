## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) (on-hold)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** 
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Feature: Timetag acquisition (quantify-scheduler!1023) 
- Feature: Add ability for frequency override in gate operations (quantify-scheduler!1039)
- Fix: Bugfix for freq override for measure (quantify-scheduler!1042) 
- CI: Fix sphinx-autoapi for docs pipeline (quantify-scheduler!1043)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Making `Connectivity` within the compilaton config as a directed graph @avarshiny

In our current implementation, the `Connectivity` datastructure is an undirected graph. This does not reflect the directionality of the signal flow 
and it would be better if we make this into a directed graph. And also add further constraints on what ports can receive signals and what ports can only
send signals. 

### Handling acquisition for multi-qubit measurements @slavoutich @gdenes @rsokolewicz @avarshiny

Issue to be discussed - https://gitlab.com/quantify-os/quantify-scheduler/-/issues/282
1. Is this solved with our current implementation of acquisition protocols?
2. What are the next steps involved in implementing the new acquisition framework?

## Backlog/Updates

- Robert makes an EPIC for quantify 1.0 to keep track of features to be introduced in the 1.0 release
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Make the split-merge prototype in quantify repo into an MR for review. 
- Quantify Hackathon 🚨

## Notes 
