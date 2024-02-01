## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias(?))
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff**

## Highlights

*(empty)*

### Breaking changes

## Quantify-scheduler

### Merged MRs (highlights)

*(empty)*

## Quantify-core

### Merged MRs (highlights)

*(empty)*

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### CW signals in quantify @adamorangeqs

> refer issue https://gitlab.com/quantify-os/quantify-scheduler/-/issues/464

### Allowing for both input and output lines of readout to be specified within `Connectivity` @avarshiny
> Currently, quantify doesn't allow to specify both the readout lines and raises an error. It would be good to allow this for the readout modules which would also enable us to make `Connectivity` a directed graph .

### Backend splitoff notes

> @gdenes: Where do we host the backend splitoff agreed things? For example the things we have just agreed on todays meeting.

quantify-scheduler!460 is a place for discussions and documenting a process (if needed, it may be promoted to epic).

Tobias has an [MR with a hardware backend reference guide](https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/817).
This guide is a proper place to document decisions about backends' structure (but not a process of getting them implemented - issue is still a better place for that).

@slavoutich has added backend splitoff issue to the focus list of developers meetings.

## Pending topics (for next DMs)

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
