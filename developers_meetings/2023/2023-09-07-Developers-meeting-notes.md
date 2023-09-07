## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

[Sneak peak on the planned documentation hosting place](https://quantify-os.org/docs/quantify-core/latest/) as a replacement for ReadTheDocs.

### Breaking changes

- `quantify-scheduler` now requires strictly `pydantic>=2.0` (quantify-scheduler!768, quantify-scheduler!781)
- Data - The `long_name` and `name` attributes of dataset coordinates now contain information about the root instrument and submodules in addition to the settable (quantify-core!478)

## Quantify-scheduler

### Merged MRs (highlights)

- Documentation - Add a short explanation and examples of the `StitchedPulse` and `StitchedPulseBuilder` to the Schedules and Pulses tutorial. (quantify-scheduler!766)

## Quantify-core

### Merged MRs (highlights)

- Data - The `long_name` and `name` attributes of dataset coordinates now contain information about the root instrument and submodules in addition to the settable (quantify-core!478)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Another iteration of API documentation dicscussion

> We are still trying to find a good way to build API reference documentation.
> Previously we converged on `autosummary` approach, but that likely was a bad decision.
> We should exchange our thoughts and discuss possible alternatives
> (like [sphinx-autodoc2](https://pypi.org/project/sphinx-autodoc2/),
> [sphinx-autoapi2](https://pypi.org/project/sphinx-autoapi2/) or vanilla
> [sphinx-autoapi](https://pypi.org/project/sphinx-autoapi/)).

## Pending topics (for next DMs)

### Requirements for raw and processed dataset

> @ereehuis will distill the requirements for the dataset / acq redesign from the available writings; important distinction:
> - requirements for the raw dataset
> - requirements for the processed dataset

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st

### Reorganization of schedule library

> @ereehuis, @djweigand
