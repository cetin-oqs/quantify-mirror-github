## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor, Slava)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Other

  - everything works locally, but fails on pipeline. Need to manually rerun build image pipeline. 

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Fix ruff error: remove get() default None 
- Change edge finding for symmetric gates to find matching edges (quantify-scheduler!1097)

## Quantify-core

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

## Backlog/Updates

- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release, date based release.
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Quantify Hackathon 🚨
- Olga has two preperatory MRs open:
    - some tests still need to be updated (tests that expect arrays vs xarrays)
    - schedulegettable to return xarray. teach MC to accept xarrays. 
    - how to make it backwards compatible?
        - MC will be smart enough depending on what kind of data it receives (numpy arrays or xarrays)
        - maybe add a flag? 
        - Suggestions to: Draft: Data aquisition: remove reshaping from schedule gettable
