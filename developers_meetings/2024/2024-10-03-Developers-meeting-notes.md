## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor, Slava)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Other

  - everything works locally, but fails on pipeline. Need to manually rerun build image pipeline.
  - diffcover - sometimes not present on the runner and some others.

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Fix ruff error: remove get() default None 
- Change edge finding for symmetric gates to find matching edges (quantify-scheduler!1097)

## Quantify-core

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
  - !1098 resource validation: mixed opinions about whether or not we should validate what is passed to `schedule.add_resource(...)`. 
  - !1093 reshape data
    - Not everyone likes the NumpyAdapter. remove/make private? Since it's a temporary interface anyway, we can leave it. For the sake of it, let's make it private as well.
    - `process_acquired_data` -> `_process_acquired_data`? We don't expect users to rely on this, so the change is fine.

- https://gitlab.com/quantify-os/quantify-core/-/merge_requests
  - the 0.7.7 release is blocked by a failing windows py3.9 pipeline (maybe related to `DeepDiff`?)
  - !538 dataset v2 processing in measurementcontrol:
    - brief discussion about if MeasurementControl or Gettable or Dataset should have the responsibility of knowing about acquisition protocols and others. In long term: yes, MeasurementControl should have to deal with this. However, in the short term this is the best we can do. 
    - a concern was raised that this will introduce a breaking change: no, because the logic only appears for when measurementcontrol receives an xarray dataset. 

## Requested discussions / Any other business

- Quantify Hackathon 🚨
  - Created an initial list of cases
  - Estimate 20-30 attendees, @Varshiny to instruct Andrea to book a room for 30 people. 
- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release, date based release.
  - Qblox will internally discuss about what we would like to be in quantify 1.0. Orange will do the same and in the near future we sit together and finalize the feature list. 

## Backlog/Updates

- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release, date based release.
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Quantify Hackathon 🚨
