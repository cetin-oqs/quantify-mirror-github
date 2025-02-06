## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor)
  - Gabor merged first mr :party:
- https://gitlab.com/groups/quantify-os/-/epics/13 **Standard interface for Quantify** (spearheaded by: Gabriel)
  - https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Qblox Backend splitoff** (on-hold)

## Other

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)
- Add duration to profiler https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/1182
- Adding A charge sensor to the spin back-end https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/1171
- Fix: "Schedule serialization not working" https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/1177
- Nv pulse shape change https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/1150

## Quantify-core

### Merged MRs (highlights)
- Support compression for QCoDeS instruments snapshots in measurement control https://gitlab.com/quantify-os/quantify-core/-/merge_requests/549


## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests

- https://gitlab.com/quantify-os/quantify-core/-/merge_requests
  - bokeh plotmon backend on hold because too little time. :sad:

## Requested discussions / Any other business
- Pin ruff, black to prevent pipelines breaking?

- Standard interface from Quantify
  - Opinions on parts that are qblox agnostic within quantify scheduler, cause the parts that are generic have not been made explicit in quantify-scheduler. 
  - Change will be breaking, but the change should only be imports and changing of imports 
  - Schedule object, API to Schedule object, Operation, pulses and gates, interface definition of compilation, Acqusitions framework -> the parts that should ideally belong in this standard Quantify. 


- Interface changes requested by Qblox
  - abstract away some parts of Qblox hardware instantiation (e.g. hide away cluster components and instrument coordinator from the user) -> Qblox specific
  - extend the ScheduleGettable class to (optionally) instantiate instrument coordinator, components, ...
    - Instrument information should be picked up from hardware config
    - Instrument coordinator API is important and all the methodology -> Qblox can inherit this to make an InstrumentCoordinator that can directly get information from hardware config. 
    - ScheduleGettable as the place to instantiate everything else -> not good. 
  - add functionality to quickly setup an N qubit experiment. e.g. QuantumDevice.create_qubits(10, BasicTransmonElement, "q{i}") - Sure

  - Snapshots of qblox instruments -> loads of information on pulses etc, takes up lots of space. A method to reduce the size of the snapshots would be a valuable addition. 
  - Quantify 1.0 -> standard interface, only flux tunable transmons
  - Quantify 2.0 -> performance of quantify for usage in large systems, support for spin, nv centers, fluxoniums, quasi static signals



## Backlog/Updates

- Get information back from hackathon
  - Robert has all information. Still need to put it online.

- Intersphinx pinging matplotlib causes issues on the pipeline.
  - We should either ignore 403 errors, or run the documentation build less frequently.
  - Refacting CI to manually build documentation
