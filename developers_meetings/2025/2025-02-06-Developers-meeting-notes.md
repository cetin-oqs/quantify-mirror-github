## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor)
  - Gabor merged first mr :party:
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Other

## Highlights
Support compression for QCoDeS instruments snapshots in measurement control

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

## Quantify-core


## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
  - new schedule to json bug fix mr by Gabriel -> looks good. Robert to give another look :)
  - cool mermaid diagrams by Enido. 

- https://gitlab.com/quantify-os/quantify-core/-/merge_requests
  - json compression MR in review
  - bokeh plotmon backend on hold because too little time. :sad:

## Requested discussions / Any other business



## Backlog/Updates

- Will core get updated if you update scheduler? (similar question for optional matplotlib dependency)
  - :shrug:
- Get information back from hackathon
  - Robert has all information. Still need to put it online.
- Qblox and OrangeQS get back on how much capacity we can assign to split-off and merge - postponed
- Intersphinx pinging matplotlib causes issues on the pipeline.
  - We should either ignore 403 errors, or run the documentation build less frequently.
- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release, date based release.
  - Qblox will internally discuss about what we would like to be in quantify 1.0. OrangeQS will do the same and in the near future we sit together and finalize the feature list. 