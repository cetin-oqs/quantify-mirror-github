## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Other

  - Pipeline issues still persist, because the build image is still not pulled sometimes. (Not a priority to fix it now, fix is to manually run the "Build image" jobs. Will look into it in detail when we have time.)
  - diffcover job is fixed now. We still do not turn it on as a requirement for the pipeline to pass, because that'd be too strict.

## Highlights

New release ✨ quantify-scheduler 0.22.1 ✨

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- (Re)load and write hardware configuration from and to file (!1119)
- Update docstrings for device elements(!1124)
- Allow (de)serialization of device elements (!1126)
- Remove old deprecated code (!1111)

## Quantify-core


## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business
 

## Backlog/Updates

- Will core get updated if you update scheduler? (similar question for optional matplotlib dependency)
- Get information back from hackathon
- Qblox and OrangeQS get back on how much capacity we can assign to split-off and merge - postponed
- Intersphinx pinging matplotlib causes issues on the pipeline. @qblox will look into it.
  - We should either ignore 403 errors, or run the documentation build less frequently.
- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release, date based release.
  - Qblox will internally discuss about what we would like to be in quantify 1.0. OrangeQS will do the same and in the near future we sit together and finalize the feature list. 