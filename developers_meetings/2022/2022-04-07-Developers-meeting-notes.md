## Highlights
- Harold and Pieter are now developers in the quantify-core and quantify-scheduler.

## Breaking changes
_None_
  
## Quantify-scheduler

- New compilation backend has unwanted clocks bug for qblox backend. (https://gitlab.com/quantify-os/quantify-scheduler/-/issues/278, https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/371). Fix testing on actual hardware still in progress (_mentioned before in 2022-03-24 meeting notes_)

- New qblox-instruments driver: Release early next week containing updated InstrumentCoordinator Qblox components (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/377)
  - Firmware, driver, quantify needs to be updated.

#### Merged MRs (highlights)
_None_


## Quantify-core
_None_

#### Merged MRs (highlights)
_None_


## Requested discussions / Any other business
- External MRs have been neglected, and it indicates the bottleneck comes from lack of engagement from the maintainers. Currently only 3 active maintainers (who are also fully loaded). This is not sustainable. Propose to discuss way of working and approval.
- (by @slavoutich) I think we must adapt https://numpy.org/neps/nep-0029-deprecation_policy.html as a reference to drop Python version support and drop Python 3.7 support (we are still kinda "support" it officially, right?)
- (by @tobiasbonsen) Another point for discussion: [Commit 1f1f4483 @ quantify-scheduler](https://gitlab.com/quantify-os/quantify-scheduler/-/commit/1f1f448345d2b92ec4ce8664489449732db1e9e9) initialises unknown values in the transmon element to `float("nan")` (instead of `None` ) since this was required by Pydantic ([Issue #274](https://gitlab.com/quantify-os/quantify-scheduler/-/issues/274)). However, it seems that this change leads to multiple issues ([#278](https://gitlab.com/quantify-os/quantify-scheduler/-/issues/278), [#277](https://gitlab.com/quantify-os/quantify-scheduler/-/issues/277), and maybe more in the future).  It would be good to discuss if we want to stick to these `float("nan")` values and how it affects the existing software & future work.
## Pending topics (for next DMs)
