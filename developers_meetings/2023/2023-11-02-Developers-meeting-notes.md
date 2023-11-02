## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

We finally merged merge request on connectivity configuration (quantify-scheduler!734)!

### Breaking changes

- QuantumDevice - Revert quantify-scheduler!813: `ManualParameter` `elements` and `edges` have been changed back from `dict` to `list` (quantify-scheduler!846)
  - The change broke serialization/deserialization of QuantumDevice via snapshot, see quantify-scheduler#452

## Quantify-scheduler

### Merged MRs (highlights)

- Schedules - Add CPMG schedule function `timedomain_schedules.cpmg_sched` for dynamical decoupling experiments. (quantify-scheduler!805).
- Gettable - Change reference timezone included in the diagnostics report from "Europe/Amsterdam" to UTC. (quantify-scheduler!849)
- Utilities - Add profiling notebooks to Developer guide (quantify-scheduler!845)
- QuantumDevice - Serialize by adding `__getstate__` and `__setstate__` methods to the class, includes `DeviceElement`, `Edge` and `cfg_sched_repetitions`. (quantify-scheduler!802)
- Compilation - Implement Connectivity datastructure for specifying connections between ports on the quantum device and on the control hardware in the `HardwareCompilationConfig`. (quantify-scheduler!734)

## Quantify-core

### Merged MRs (highlights)

*(empty)*

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Qiskit-Quantify interface demo

> @axean: Hello, I have removed the draft label for my Qiskit interface MR (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/764).
>At the next Quantify developer's meeting Thursday, November 2, I would like to hold a 15-20 minute presentation, showing what I have made and how it can be used with Quantify. This is to alleviate a review of it since it contains a lot of new code.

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

