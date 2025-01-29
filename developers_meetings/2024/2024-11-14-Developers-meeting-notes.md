## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor, Slava)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Other

  - everything works locally, but fails on pipeline. Need to manually rerun build image pipeline.
  - diffcover - sometimes not present on the runner and some others.

## Highlights


### Breaking changes 

Scheduler now depends on `quantify_core>=0.7.9` (note: we should update this in pyproject.toml)

## Quantify-scheduler

### Merged MRs (highlights)

- Clean autoapi when building documentation with make clean html (!1123, Robert Sokolewicz)
- Add support for fine_delay in QTM instructions (!1118, Thomas Middelburg)
- Enforce two channel names for Measure operation (!1105, Victor Gervilla Palomar)
  - when adding "version: v0.2" to the hardware config, this will enforce the user to specify
    both e.g. `complex_input_0` and `complex_output_0` per port-clock combination. 
- Fix black pre-commit stage & align line lengths (!1127, Fabio Grigolo)
  - set to 100 characters
- Data aquisition: remove reshaping from schedule gettable (!1093, Olga Lebiga)
  - this requires quantify-core==0.7.9 or higher

## Quantify-core

Release 0.7.9 :party:

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

**Gábor Oszkár Dénes**

> I'd like to request a developers meeting this week. (I know we agreed to do it every second week, but I've a requested topic I'd like to discuss relatively urgently.)
It's about hardware config and device config separation redefinition. The current definition is a bit inconsistent, and also limits us with some of the features we plan.
The discussions spawned by an MR. More info: https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/1080#note_2201092979 .

  - examples that illustrate the problems: 
    - tunable couples that are not qubits
    - setting a flux bias / dc offset on qubits (currently either offset of a cluster, or a setting a qcodes parameter of an SPI rack). We all agree the current definition is a bit inconsistent. 
  - device element is not always a qubit (see example above)
  - we all agree current interface/destinction is not nice and not consistent
  - Will discuss later when we have concrete proposals
  - What to do with this MR? Gábor and Rohit will talk, make a few changes and then it is good to go. 


**Robert Sokolewicz**

  > Idea to turn the quantify documentation into a "developer's guide", and qblox and zhinst specific documentation can live elsewhere as a "user guide".

  - Outcome of discussion: Yes/no. Some examples should remain in the base quantify documentation, but iteratively replaced with a dummy backend. 

## Backlog/Updates

- Will core get updated if you update scheduler? (similar question for optional matplotlib dependency)
- Get information back from hackathon
- Qblox and OrangeQS get back on how much capacity we can assign to split-off and merge - postponed
- Intersphinx pinging matplotlib causes issues on the pipeline. @qblox will look into it.
  - We should either ignore 403 errors, or run the documentation build less frequently.
- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release, date based release.
  - Qblox will internally discuss about what we would like to be in quantify 1.0. OrangeQS will do the same and in the near future we sit together and finalize the feature list. 