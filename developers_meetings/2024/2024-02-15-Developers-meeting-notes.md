## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff**

## Highlights

### Breaking changes

## Quantify-scheduler

### Merged MRs (highlights)

- Remove unused fixture (quantify-scheduler!919)

## Quantify-core

### Merged MRs (highlights)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

A few small merge requests on core are ready to be merged.

## Requested discussions / Any other business

### Reference magnitude implementation in the backend @adamorangeqs

> The new `reference_magnitude` parameter in Quantify has no implementation in the backend, so while the user can set a reference magnitude, it will not compile to any actual hardware settings. At the time it was decided that Qblox would eventually get round to implementing this, but this has not happened yet.

> At OQS, we implemented a hacky fix to get around this and use the reference magnitude parameter to configure the attenuation on the Qblox hardware. But this only works with the Qblox equipment, not any other backend.
> @CalvinOQS is now looking to implement this parameter for the Zurich instruments backend. It would be nice to try and find a more general solution in Quantify so that we can eliminate our hacky fix and implement this parameter for all backends.

Decision: @CalvinOQS will implement a prototype implementation for the new ZI backend. After that we synchronize with Qblox on porting this implementation to Qblox backend.

## Backlog

*(empty)*
