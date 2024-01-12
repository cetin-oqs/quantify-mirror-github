## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
  - Not much to update now. This will be a few months more of work to finalize.

- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)
  - maintainers will discuss how to continue with this.

## Highlights

- **Backend Split-off**
  - Remove Qblox backend code usage in distortion corrections (SE-345) (quantify-scheduler!898)

- **Acquisition Redesign**
  - Single acquisition metadata generation (SE-298) (quantify-scheduler!894)


### Breaking changes

## Quantify-scheduler

### Merged MRs (highlights)

- **Bug Fixes**
  - Fix: ThresholdedAcquisition dataset formation (quantify-scheduler!897)
  - Fix: fetch dependencies for bug report from metadata instead of pyproject.toml (quantify-scheduler!896)
  - Fix: profiling notebook after acq channel changes (SE-295) (quantify-scheduler!895)

- **Other**
  - Cleanup pyproject.toml (quantify-scheduler!886)
  - Resolve deprecation warnings in tests (SE-324) (quantify-scheduler!888)
  - pin scanpydoc<0.12 (quantify-scheduler!903)
  - Update QCoDeS documentation URLs (quantify-scheduler!901)
  - update docstrings (quantify-scheduler!902)
  - Documentation for conditional reset (quantify-scheduler!890)

## Quantify-core

### Merged MRs (highlights)

- Cleanup pyproject.toml (quantify-core!504)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

- @axean will open an issue and merge request soon to fix an issue where dc offsets are defaulted to zero when:
  - using cluster.reset;
  - AND ScheduleGettable.run;
  - AND a schedule contains an IdlePulse anywhere;
  - AND only on the first iteration of ScheduleGettable.run.
- (quantify-scheduler!848): @rsokolewicz will create a poll to determine which classes should have optional schedule names.
- (quantify-scheduler!792): subroutines work, except for ordering issues with zero-time instructions. Further development is on hold until qblox-backend splitoff is done.
- (quantify-scheduler!769), (quantify-scheduler!773) and (quantify-scheduler!750): @tobiasbonsen together with maintainers will decide how to proceed.
- (quantify-core!493) and (quantify-core!474): @rsokolewicz will quickly review and merge these.
- (quantify-core!505) needs a review from OQS (@slavoutich)


## Requested discussions / Any other business

> Thomas: I'd like to discuss a few things related to splitting off the Qblox backend. We're currently working on removing Qblox dependencies that are occurring outside of the Qblox backend and there are a few open questions.
>
> - The operations ShiftClockPhase, SetClockFrequency, MarkerPulse, and NumericalWeightedIntegrationComplex currently only work on Qblox hardware. In addition, most of them use e.g. some Qblox constant as a default argument. The question is: will other backends support these operations or should we move them to the Qblox backend?

**Decision**: Qblox contants can be refactored out, and replaced by default 0ns values. MarkerPulse might be better to be refactored as a basic SquarePulse that acts only on digital outputs. Other operations we need input from Adriaan, Jules, Damaz,... etc. to determine whether these gates are Qblox hardware specific, or if we can keep them in the common gate/operation/pulse library, but without implementation for non-qblox backend.
> - There is a mention of "Legacy support for the old hardware config dict" in QuantumDevice.generate_hardware_compilation_config . Should we throw a FutureWarning here as well? (Probably yes, but just checking if I'm not misunderstanding something)
>

**Decision**: yes

> Other discussions: We will organize two technical meetings. Invites will be sent early next week:
> 1. Technical meeting to decide on the backend-splitoff deprecation process. (@tmiddelburg and @gdenes)
> 2. Technical meeting to modify `compile_circuit_to_device`. There are use-cases where we would like to replace a gate as a schedule, but then you run into issues of the definition of a quantum operation vs a quantify operation, and more. The compiler is not very efficient because an operation can consists of multiple pulses, where pulses are added to itself (`Pulse.add`). (@dweigand and @npiot)


## Pending topics (for next DMs)

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
