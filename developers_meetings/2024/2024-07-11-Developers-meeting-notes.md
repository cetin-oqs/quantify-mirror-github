## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) (on-hold)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

✨ quantify-core 0.7.6 documentation fixed ✨

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Fix: Resolve new pyright errors (quantify-scheduler!1027) 
- Feature: Add tutorial for Conditional reset (quantify-scheduler!984)
- Fix: Refactor profiling notebook experiments and reduce number of runs/complexity parameters (quantify-scheduler!1029) 
- Feature: Introduce BasicSpinElement spin device element (quantify-scheduler!1015)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### New BinMode for QTM related `DigitalTrace` @ThomasMiddelburg

Discussion on MR quantify-scheduler!1037

Outcome of the discussion:

- We like the idea of a new BinMode. We might want to change the name from `Once` to `First`. 
- The idea of a new acquisition protocol we need to discuss internally a bit more to see how it fits in the new acquisition design and if it can be made compatible with `BinMode.APPEND`.

## Backlog/Updates

- Robert makes an EPIC for quantify 1.0 to keep track of features to be introduced in the 1.0 release
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Make the split-merge prototype in quantify repo into an MR for review. 
- Quantify Hackathon 🚨

## Notes 
