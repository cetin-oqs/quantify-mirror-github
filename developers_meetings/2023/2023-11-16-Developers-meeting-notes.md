## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

*(empty)*

### Breaking changes

*(empty)*

## Quantify-scheduler

### Merged MRs (highlights)

- Documentation - Moved all `__init__` docstrings to class description and minor docstring changes. (quantify-scheduler!788)
- Compilation - Allow additional third-party instruments with custom complilation nodes in hardware backends. (quantify-scheduler!837)
- Schedules - Prevent FutureWarning when creating `Schedule.timing_table` and sort by `abs_time`. (quantify-scheduler!852)
- Qblox backend - Fix `MarkerPulse` playback on QRM-RF and QCM-RF. (quantify-scheduler!828)
- Compilation - Allow specifying one-to-many, many-to-one, and many-to-many connections in the `Connectivity`. (quantify-scheduler!841)

## Quantify-core

### Merged MRs (highlights)

*(empty)*

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Default documentation version

> @tobiasbonsen: One requested discussion point: going to https://quantify-os.org/docs/quantify-scheduler will currently redirect you to the latest version of the documentation, which corresponds to the latest commit on main. However, if a user installs quantify from pypi, this will be the latest release. If this user then (naively) tries to run one of the tutorials from the online docs, this could fail due to version mismatches. To address this, we could:
>
> 1. Change the redirect to default to the docs of the latest released version instead of latest main
> 2. Change the latest version tag on the documentation to something that more clearly reflects that this is not the latest release, but the latest main
> 3. … ?

## Pending topics (for next DMs)

### Requirements for raw and processed dataset

> @ereehuis will distill the requirements for the dataset / acq redesign from the available writings; important distinction:
> - requirements for the raw dataset
> - requirements for the processed dataset

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st
