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

Out of the backend splitoff meeting, the conclusion is to port over hardware agnostic parts of quantify-scheduler and quantify-core to the quantify repository.  This is to experiment spliting off the Qblox and Zhinst backends and merging scheduler and core in one go. What features should be included in the stable version of quantify 1.0 @gdenes.

### Depracation warnings for 0.19.0 @avarshiny

We still have within quantify-scheduler the warnings for deprecation of feature(s) support from version 0.19.0. These haven't been removed/changed, how do we proceed. 

## Backlog/Updates

- Follow-up - versioning for hardware config @v_palomar
- Release quantify-core
- Qblox looks into merging quantify-core!472 and quantify-core!493
- Backend splitoff MR by @ThomasMiddelburg - check from OQS side - (quantify-scheduler!934) ✅
- Branch splitoff decision meeting the first week of April - @ThomasMiddelburg ✅
