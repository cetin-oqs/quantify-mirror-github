## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor, Slava) 
  - Olga has two preperatory MRs open:
    - some tests still need to be updated (tests that expect arrays vs xarrays)
    - schedulegettable to return xarray. teach MC to accept xarrays. 
    - how to make it backwards compatible?
        - MC will be smart enough depending on what kind of data it receives (numpy arrays or xarrays)
        - maybe add a flag? 
        - please add suggestions: Draft: Data aquisition: remove reshaping from schedule gettable

- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Other

  - everything works locally, but fails on pipeline. Need to manually rerun build image pipeline. 

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- close mpl figures after each test (!1035)
- Add missing re import (!1078)
- Fix StitchedPulseBuilder not taking its t0 into account for VoltageOffsets (!1089)

## Quantify-core

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

- RampPulse
    - different options: 
        - add flag to switch between old and new behavior
        - add one more pulse
        - let user define their own pulse
        - do nothing

## Backlog/Updates

- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Quantify Hackathon 🚨
