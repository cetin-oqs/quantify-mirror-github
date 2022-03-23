
## Highlights
_None_


## Breaking changes
_None_


## Quantify-scheduler
- Feature added to Zhinst backend which allows an AWG to orchestrate other AWGs or UHFQAs. (https://gitlab.com/quantify-os/quantify-scheduler/-/tree/264-marker-and-triggers-not-configured-properly-in-zi-backend)
- New compilation backend has unwanted clocks bug for qblox backend. (https://gitlab.com/quantify-os/quantify-scheduler/-/issues/278, https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/371). Fix testing on actual hardware still in progress.

#### Merged MRs (highlights)
- New TransmonElement using QCoDeS submodules (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/374).


## Quantify-core
- Saving user-defined text files inside experiment container (https://gitlab.com/quantify-os/quantify-core/-/issues/302)
- Memory leakage due to matplotlib saved figures. (https://gitlab.com/quantify-os/quantify-core/-/issues/298)

#### Merged MRs (highlights)
_None_


##  Requested discussions / Any other business
- Nested MeasurementControl, and formalizing relationships between dataset (https://gitlab.com/quantify-os/quantify-core/-/issues/303)

## Pending topics (for next MMs)
