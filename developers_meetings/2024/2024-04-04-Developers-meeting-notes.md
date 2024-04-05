## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias, picked up by: Varshiny)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff**

## Highlights

✨ New release of quantify-scheduler - 0.19.0 ✨

### Breaking changes 

Qblox backend - Update to qblox_instruments version 0.12.0, requires firmware version 0.7.0.

## Quantify-scheduler

### Merged MRs (highlights)

- Fix: Change duration of various operations to not be Qblox-specific (quantify-scheduler!934) 
- Fix: Remove dependency on orjson (quantify-scheduler!941) 
- Qblox: New qblox_instruments release version 0.12.0 (quantify-scheduler!942)
- Feature: Schedules - Add long time trace (quantify-scheduler!878) 
- Qblox: Speedup by starting/stopping all armed sequencers via a single call (quantify-scheduler!876) 
- Qblox: Keep order between pulses and acquisitions for opinfo and opstrategy (quantify-scheduler!939)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Backend split and porting to Quantify @ThomasMiddelburg

Out of the backend splitoff meeting, the conclusion is to port over hardware agnostic parts of quantify-scheduler and quantify-core to the quantify repository.  This is to experiment spliting off the Qblox and Zhinst backends and merging scheduler and core in one go. What features should be included in the stable version of quantify 1.0 and how much do we support control flows and subschedules in zurich instruments at quantify 1.0 @gdenes.

### Ckt-to-device compilation @djweigand

quantify-scheduler!944 -> moves gate specific parameters from gate definitions to device element. Makes it easier to create variations of device element. Check if these attributes are reflected in the snapshot. To add a gate, we would need to extend the gate set mentioned within the variation of the device element. 

## Backlog/Updates

- Follow-up - versioning for hardware config @v_palomar
- Release quantify-core
- Qblox looks into merging quantify-core!472 and quantify-core!493
- OQS looks at quantify-scheduler!933 - give a thumbs up or down
- OQS reviews quantify-scheduler!900 
- quantify-scheduler!887 Zhinst dependencies to be worked on and merged - make package installations optional
- Qblox and OQS get back on how much capacity we can assign to work on the split-off and merge 
- Remove resolve control flow compilation node and move flatten schedule to qblox backend specific place. 
- Check in with Adriaan and Damaz on what should be included in quantify 1.0

## Notes 

Recap on the epics. Epic &5 still in progress. 

Backend splitoff conclusion - merge quantify core and scheduler + port over hardware agnostic stuff. 
18.2 scheduler is to get new features of quantify-scheduler. but 19.0 is purely for new qblox instruments support. There will be a new version of qblox instruments to be noted. Should gear for new release of quantify-scheduler. Discuss !944, look at !933. 
!887 should make both qblox and zhinst package dependencies optional. 

Discussion - quantify 1.0 should be a stable version - should hold fancy stuff like control flow and acquisition redesign. So this split merge release should start with 0.1 versioning? Define quantify 1.0 - what features should it hold?

1. (Slava) Standardization -> acquisition redesign is a lot bigger and should be made in 2.0.
2. (Daniel) -> control flow fixes in quantify 1.0. 
3. Changes/cleaning up MeasurementControl? 




