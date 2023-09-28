## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

Both [quantify-core](https://quantify-os.org/docs/quantify-core/latest/) and [quantify-scheduler](https://quantify-os.org/docs/quantify-scheduler/latest/) documentation have the new locations.
These will be official soon, with ReadTheDocs being eventually disabled.

### Breaking changes

- Acquisition - `WeightedIntegratedComplex` and `NumericalWeightedIntegratedComplex` now return normalized integrations, similar to `SSBIntegrationComplex` (quantify-scheduler!801)

## Quantify-scheduler

### Merged MRs (highlights)

- Infrastructure - Bump `quantify_core` version dependency to 0.7.1 to include the fix to `without()` in quantify-corequantify-scheduler!438. (quantify-scheduler!795)
- Plotting - Fix error while plotting numerical pulses with non-zero rel_time (quantify-scheduler!783)
- Acquisition - `WeightedIntegratedComplex` and `NumericalWeightedIntegratedComplex` now return normalized integrations, similar to `SSBIntegrationComplex` (quantify-scheduler!801)

## Quantify-core

### Merged MRs (highlights)

- Infrastructure - Remove dependency on `pendulum` (quantify-core!491)
- Data - Fix a bug in instrument names generation indoduced in quantify-core!478. (quantify-core!486)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

*(empty)*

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

