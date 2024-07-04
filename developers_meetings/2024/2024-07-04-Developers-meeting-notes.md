## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) (on-hold)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** 
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

✨ quantify-core 0.7.6 release ✨

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Feature: Override gate operations with device level parameters (quantify-scheduler!1018) 
- Fix: Ruff and bug in NCO grid timing check (quantify-scheduler!1021)
- Feature: Add cnot_as_h_cz_h in composite_factory (quantify-scheduler!1020) 

## Quantify-core

- Fix: Pin numpy<2.0.0 (quantify-core!527)
- Feature: Html repr analysis (quantify-core!526)

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Acquisition re-design @gdenes

Additional requirement - Binmode for loops

### quantify documentation deployment @slavoutich @rsokolewicz @avarshiny

Automatic deployment of documentation from git pipelines fails due to size limitations. 
**Solution** -> remove old versions of quantify documentation. 

## Backlog/Updates

- Robert makes an EPIC for quantify 1.0 to keep track of features to be introduced in the 1.0 release
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Make the split-merge prototype in quantify repo into an MR for review. 
- Quantify Hackathon 🚨
- Fix quantify-core documentation

## Notes 