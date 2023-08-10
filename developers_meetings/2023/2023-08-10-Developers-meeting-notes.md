## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

*(empty)*

### Breaking changes

*(empty)*

## Quantify-scheduler

### Merged MRs (highlights)

- Qblox backend - `rel_tol` must be greater than zero  (quantify-scheduler!752)
- Qblox backend - Extend `to_grid_time` to check for integer multiple of 1ns  (quantify-scheduler!751)
- Qblox backend: make acquire_append and acquire_average methods private (SE-(quantify-scheduler!219))  (quantify-scheduler!739)
- Fix repr collisions  (quantify-scheduler!738) 
- Fixes for Acquistions tutorial  (quantify-scheduler!732)
- Silence pyright  (quantify-scheduler!745)
- Fix time array in interpolated complex waveform  (quantify-scheduler!710)
- Docs - Fix broken list bullets on Read-the-Docs by enforcing `sphinx-rtd-theme>=1.2.2`  (quantify-scheduler!743)

## Quantify-core

### Merged MRs (highlights)

- Fix intersphinx links and broken refs (quantify-core!469)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### communicating fixing of failing pipelines on main

@rsokolewicz - sometimes a pipeline fails not because of an error in the code, but because a new version of one of Quantify's dependencies came out and breaks something. We're usually quite fast with fixing this, but we don't always communicate to all developers working on merge requests that they should pull/merge/rebase main into their branch to get things working again. I sometimes post a message about this in this channel, but that quickly gets overlooked if you don't work on your merge request the same day. We could set up a bot to post a message in every open merge request to inform what is going on.

expected outcome of the discussion: identify if this is a real issue, and if so, a proposal how to improve communication.

### modifying the signature of compiler node functions

@gdenes - I have an other requested discussion: I'm planning to change the signature to the individual compilation node compile functions. The proposal: these functions would not have any return value, but the schedule argument is changed. And because sometimes we do not change, but rather create a new schedule in the compilation pass, the node's compile function's argument would be a reference to a schedule. That way everything can be done clearly.

## Pending topics (for next DMs)

### Requirements for raw and processed dataset

> @ereehuis will distill the requirements for the dataset / acq redesign from the available writings; important distinction:
> - requirements for the raw dataset
> - requirements for the processed dataset

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st
