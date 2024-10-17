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

## Quantify-scheduler

### Merged MRs (highlights)

- Unignore ruff rules UP007 and UP006
- Improving imports in quantify 
- Allow user to change `rel_tolerance` in `to_grid_time` function
- Introduce trigger count bin mode to replace AVERAGE with DISTRIBUTION 
- Readd Operation as direct import from quantify_scheduler

## Quantify-core

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business


## Backlog/Updates

- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Intersphinx pinging matplotlib causes issues on the pipeline. @qblox will look into it.
- Quantify Hackathon 🚨
  - Created an initial list of cases
- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release, date based release.
  - Qblox will internally discuss about what we would like to be in quantify 1.0. Orange will do the same and in the near future we sit together and finalize the feature list. 