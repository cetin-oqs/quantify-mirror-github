## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias, picked up by: Varshiny)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff**

## Highlights

✨ New release of quantify-core - 0.7.5 ✨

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

## Backlog/Updates

- Follow-up - versioning for hardware config @v_palomar 
- Release quantify-core ✅
- Qblox looks into merging quantify-core!472 and quantify-core!493 ✅
- OQS looks at quantify-scheduler!933 - give a thumbs up or down ✅
- OQS reviews quantify-scheduler!900 - closed for now
- quantify-scheduler!887 Zhinst dependencies to be worked on and merged - make package installations optional - ran into problems
- Qblox and OQS get back on how much capacity we can assign to work on the split-off and merge 
- Remove resolve control flow compilation node and move flatten schedule to qblox backend specific place. 
- Check in with Adriaan and Damaz on what should be included in quantify 1.0

## Notes 





