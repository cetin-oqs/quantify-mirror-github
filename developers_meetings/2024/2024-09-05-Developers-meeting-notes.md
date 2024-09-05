## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor, Slava) 
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Highlights

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- Change CPMG schedule to enable Ramsey style decoupling measurements (quantify-scheduler!1041) 
- Refactor Qblox compiler classes: frequencies and the "parent" attribute (quantify-scheduler!1069) 
- Remove settings parameter from SequencerCompiler init (quantify-scheduler!1068) 

## Quantify-core

- Add experiment_name property to the QuantifyExperiment (quantify-core!530) 
- Fix name generation for parameter in ChannelTuple (quantify-core!516) 
- Unpin numpy2 

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
  - Version pin python 3.10 (scheduler and core are conflicting).
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

## Backlog/Updates

- Robert makes an EPIC for quantify 1.0 to keep track of features to be introduced in the 1.0 release
- Qblox and OQS get back on how much capacity we can assign to split-off and merge - postponed
- Check in with Adriaan and Damaz on what should be included in quantify 1.0 - Use date based release.
- Quantify Hackathon 🚨
- Adaptive measurement MR in quantify-core - close MR