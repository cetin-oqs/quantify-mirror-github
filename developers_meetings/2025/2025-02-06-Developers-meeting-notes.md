## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor)
  - Gabor merged first mr :party:
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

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
- Interface changes requested by Qblox
  - abstract away some parts of Qblox hardware instantiation (e.g. hide away cluster components and instrument coordinator from the user)
  - extend the ScheduleGettable class to (optionally) instantiate instrument coordinator, components, ...
  - add functionality to quickly setup an N qubit experiment. e.g. QuantumDevice.create_qubits(10, BasicTransmonElement, "q{i}")




## Backlog/Updates

- Get information back from hackathon
  - Robert has all information. Still need to put it online.
- Qblox and OrangeQS get back on how much capacity we can assign to split-off and merge - postponed
- Intersphinx pinging matplotlib causes issues on the pipeline.
  - We should either ignore 403 errors, or run the documentation build less frequently.
- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release, date based release.
  - Qblox will internally discuss about what we would like to be in quantify 1.0. OrangeQS will do the same and in the near future we sit together and finalize the feature list. 