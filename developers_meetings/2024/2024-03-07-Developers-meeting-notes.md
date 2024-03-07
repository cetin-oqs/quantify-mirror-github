## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Gabor)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias, picked up by: Calvin, Varshiny)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff**

## Highlights

### Breaking changes

## Quantify-scheduler

### Merged MRs (highlights)

- Fix: Zero length operation with looping (quantify-scheduler!928) 
- Docs: Hardware backend reference guide (quantify-scheduler!817)
- Operations: Move `VoltageOffset` to common pulse library (quantify-scheduler!932)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Introduce versioning for hardware config @gdenes @v_palomar

There will be new changes to the hardware config, and it's not a good idea for quantify to heuristically figure out what's the structure of the hardware config. Instead, probably a better way to handle things is add versioning to the config, and make sure that any version is processed the same way even if a new version of quantify is released.

## Backlog/Updates

- !923 in quantify-scheduler ✅
- Release quantify-core
- Discuss run adaptive MR in quantify-core
- quantify-scheduler!773 - to be discussed with @djweigand