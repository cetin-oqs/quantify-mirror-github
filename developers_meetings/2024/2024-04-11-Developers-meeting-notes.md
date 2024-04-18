## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) (on-hold)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias, picked up by: Varshiny)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Qblox: Update dummy cluster config in Experiment tutorial (quantify-scheduler!951) 
- Fix: Make types compatible with NumPy 2.0 (quantify-scheduler!952) 
- Qblox: Move logic for updating SetClockFrequency operation data out of distribute_data (quantify-scheduler!949)
- Qblox: Refactor finding the integration length (quantify-scheduler!946) 
- Feature: Make schedulables ordering more apparent (quantify-scheduler!933) 

## Quantify-core

### Merged MRs (highlights)

- Fix: Make quantify-core compatible with numpy 2.0 (quantify-core!517) 
- Fix: Make grid_setpoints return list of lists, preserving setpoints data types (quantify-core!505)
- Feature: ResonatorFluxSpectroscopyAnalysis (quantify-core!493)
- Feature: ConditionalOscillationAnalysis (quantify-core!472)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Backend split and porting to Quantify @rsokolewicz @avarshiny

Out of the backend splitoff meeting, the conclusion is to port over hardware agnostic parts of quantify-scheduler and quantify-core to the quantify repository.  This is to experiment spliting off the Qblox and Zhinst backends and merging scheduler and core in one go. What features should be included in the stable version of quantify 1.0. We need to discuss how to plan the group session.

**follow-up** -> on-hold until next quarter (@rsokolewicz discusses internally Qblox)

## Backlog/Updates

- Release quantify-core 
- Qblox and OQS get back on how much capacity we can assign to work on the split-off and merge 
- Remove resolve control flow compilation node and move flatten schedule to qblox backend specific place. 
- Check in with Adriaan and Damaz on what should be included in quantify 1.0

## Notes 





