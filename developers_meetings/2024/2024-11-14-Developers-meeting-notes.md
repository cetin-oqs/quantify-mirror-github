## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor, Slava)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Other

  - everything works locally, but fails on pipeline. Need to manually rerun build image pipeline.
  - diffcover - sometimes not present on the runner and some others.

## Highlights

✨ quantify-core patch release ✨
✨ quantify-scheduler patch release ✨

-> Robert to announce

### Breaking changes 

Scheduler now depends on `quantify_core>=0.7.9` (note: we should update this in pyproject.toml)

## Quantify-scheduler

### Merged MRs (highlights)

- Clean autoapi when building documentation with make clean html (!1123, Robert Sokolewicz)
- Add support for fine_delay in QTM instructions (!1118, Thomas Middelburg)
- Enforce two channel names for Measure operation (!1105, Victor Gervilla Palomar)
- Fix black pre-commit stage & align line lengths (!1127, Fabio Grigolo)
- Data aquisition: remove reshaping from schedule gettable (!1093, Olga Lebiga)

## Quantify-core
Release 0.7.9

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

- quantify-scheduler!1110:
  - Ready for rereview. OrangeQS should take another look. 
  - some questions about labels to tags logic. 
    - discuss on MR, but if needed a new meeting can be held. 

## Requested discussions / Any other business


## Backlog/Updates

- Get information back from hackathon
- Qblox and OrangeQS get back on how much capacity we can assign to split-off and merge - postponed
- Intersphinx pinging matplotlib causes issues on the pipeline. @qblox will look into it.
- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release, date based release.
  - Qblox will internally discuss about what we would like to be in quantify 1.0. OrangeQS will do the same and in the near future we sit together and finalize the feature list. 