## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)
- https://gitlab.com/groups/quantify-os/-/epics/2 **Documentation, User Guide and add _New Tutorials_** (spearheaded by: Robert, Edgar, Daniel)

## Highlights

*(empty)*

### Breaking changes

*(empty)*

## Quantify-scheduler

### Merged MRs (highlights)

- Documentation - New acquisitions tutorial (!694)

## Quantify-core

### Merged MRs (highlights)

- Deprecation - The `@deprecated` decorator now returns a function when decorating a function, instead of a class with a `__call__` method (!462).

## Requested discussions / Any other business

### Recovering the state of the setup after the experiment

> @slavoutich @adamorangeqs @Timo_van_Abswoude
>
> Follow-up from internal dicsussions in OQS: when we sweep a parameter
> in measurement control (for example flux bias current), after the experiment
> it will be set to the last settable. More user-friendly behaviour would be
> to restore it. Is it a good improvement?

## Review open (external) MRs

Given the somewhat decreased number of open MRs, we should be able to review using:
- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Pending topics (for next DMs)

### Requirements for raw and processed dataset

> @ereehuis will distill the requirements for the dataset / acq redesign from the available writings; important distinction:
> - requirements for the raw dataset
> - requirements for the processed dataset

