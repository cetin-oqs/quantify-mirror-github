## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor) (on-hold)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** 
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Feature: Introduce Long time trace acquisition protocol (quantify-scheduler!958) 
- Fix: Adjustments to LongTimeTrace (quantify-scheduler!1014)
- Fix: Fix potential NCO grid time misalignment due to loops and latency corrections (quantify-scheduler!996) 
- Fix: Add documentation URL to hardware config deprecation message (quantify-scheduler!1016) # very nice motivation for MR :D
- Qblox: Automatic Mixer Calibration with xfail (quantify-scheduler!1017)
- Qblox: Add QTM InstrumentCoordinatorComponent classes (quantify-scheduler!1006)
- Qblox: Lower conversion of hardware config in the qblox backend (quantify-scheduler!1013)

## Quantify-core

- Fix: Fix bug in TUID.is_valid exception message (quantify-core!524)

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Quantify-core dependency on deprecated `qcodes_loops` @rsokolewicz

`qcodes_loops` package is not compatible with `numpy==2.0`, and essentially forces us to stick to `numpy<2.0`. 
The maintainers of QCoDeS are reluctant to accept any pull request at `qcodes_loops` (because the package is marked as deprecated).

Possible options:

1. pin `numpy<2.0` in the requirements.
2. copy the relevant submodule to core and do maintenance ourselves. (we only need qcodes_loops.pyqtgraph)
3. refactor our pyqtgraph backend to not depend on qcodes_loops

## Backlog/Updates

- Robert makes an EPIC for quantify 1.0 to keep track of features to be introduced in the 1.0 release
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Make the split-merge prototype in quantify repo into an MR for review. 
- Quantify Hackathon 🚨
- Fix quantify-core documentation

## Notes 


