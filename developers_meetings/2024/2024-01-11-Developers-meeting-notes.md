## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights



### Breaking changes


## Quantify-scheduler

### Merged MRs (highlights)

- Backend Split-off
  - Remove Qblox backend code usage in distortion corrections (SE-345) (!898)

- Acquisition Redesign
  - Single acquisition metadata generation (SE-298) (!894)

- Bug Fixes
  - Fix: ThresholdedAcquisition dataset formation (!897)
  - Fix: fetch dependencies for bug report from metadata instead of pyproject.toml (!896)
  - Fix: profiling notebook after acq channel changes (SE-295) (!895)

- Other
  - Cleanup pyproject.toml (!886)
  - Resolve deprecation warnings in tests (SE-324) (!888)
  - pin scanpydoc<0.12 (!903)
  - Update QCoDeS documentation URLs (!901)
  - update docstrings (!902)
  - Documentation for conditional reset (!890)

## Quantify-core

### Merged MRs (highlights)

- Cleanup pyproject.toml (!504)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

> Thomas: I'd like to discuss a few things related to splitting off the Qblox backend. We're currently working on removing Qblox dependencies that are occurring outside of the Qblox backend and there are a few open questions.

- The operations ShiftClockPhase, SetClockFrequency, MarkerPulse, and NumericalWeightedIntegrationComplex currently only work on Qblox hardware. In addition, most of them use e.g. some Qblox constant as a default argument. The question is: will other backends support these operations or should we move them to the Qblox backend?
- There is a mention of "Legacy support for the old hardware config dict" in QuantumDevice.generate_hardware_compilation_config . Should we throw a FutureWarning here as well? (Probably yes, but just checking if I'm not misunderstanding something)

If you want to wait with discussing this until Slava and Edgar are back, that's also fine with me.

## Pending topics (for next DMs)

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st
