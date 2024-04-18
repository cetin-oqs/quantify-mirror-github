## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) (on-hold)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias, picked up by: Varshiny)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

✨ New release of quantify-core - 0.7.5 ✨

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Qblox: Fix cluster start function to clear acquisition data (quantify-scheduler!955) 
- Fix: Refactor device compilation to make schedule and operation compilation more consistent (quantify-scheduler!938) 
- Fix: Replace pylint ignore rules with ruff ignore rules (quantify-scheduler!957)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Failing documentation in the pipeline @rsokolewicz

Documentation on pipeline fails due to Intersphinx not syncing with zhinst. Do we wait until this issue is resolved, or do we temporarily relax the documentation build pipeline to pass even if there are problems with intersphinx and zhinst.

## Backlog/Updates

- Release quantify-core ✅
- Qblox and OQS get back on how much capacity we can assign to work on the split-off and merge 
- Remove resolve control flow compilation node and move flatten schedule to qblox backend specific place. 
- Check in with Adriaan and Damaz on what should be included in quantify 1.0

## Notes 





