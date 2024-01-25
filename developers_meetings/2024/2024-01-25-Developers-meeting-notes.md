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

### Preventing instrument with label already exist errors @rsokolewicz

> In notebooks you often rerun the same cell and if there is any instrument defined QCoDeS will raise an error saying that an instrument with that name already exists. For physical instruments like a Cluster that might okay, but when defining device elements or quantum device I think it should always be okay to reinstantiate it.
>
> **Possible suggestions**:
> 1. `InstrumentCoordinator` , `Edge`, `DeviceElement`, `QuantumDevice` and `MockLocalOscillator` will silently reinstantiate and not raise warning.
> 2. Reinstantiate and raise warning.
> 3. Silently keep the old instance and not raise warning.
> 4. Keep the old instance and raise warning.

> implementation wise, we can use https://microsoft.github.io/Qcodes/api/instrument/#qcodes.instrument.find_or_create_instrument inside the `__init__()` call probably.

Discussion:

- This is largely QCoDeS limitation
- Suggestion (Timo): instantiating instruments only once (i.e. in the top cell of a notebook) and don't re-run it ever
- Suggestion (Victor): use QCoDeS find_or_create_instrument() function internally
- Suggestion (Slava): implement Setup abstraction, that wraps QCoDeS and handles proper instrument initialization

@rsokolewicz is going to write a draft for setup.

### Optional naming of Schedule, Compiler and others @rsokolewicz

> I don't like writing SerialCompiler("compiler") , Schedule("a schedule") , QuantumDevice("quantum device"), InstrumentCoordinator("instrument coordinator") , MeasurementControl("measurement control").
>
> **Possible suggestions:**
> 1. Deprecate naming.
> 2. Making naming optional.
>
> (Refer poll outputs)

Having default is a good option.

What is a benefit to have certain classes as QCoDeS instruments instead of plain Python classes? - They are displayed in the instrument monitor.

@rsokolewicz is going to draft MR to make default names for common instruments.

### Separating operations for backends @ThomasMiddelburg

> Back in November I decided to move the VoltageOffset operation into the Qblox backend (together with StitchedPulse ) since we did not foresee any other backend implementing it soon. However, we have since decided to keep operations like SetClockFrequency , ShiftClockPhase in the frontend despite them being only implemented for Qblox at this point in time.
> I think all of these operations should be treated consistently, so perhaps we should move VoltageOffset back (note: I would keep StitchedPulse in the backend as its behaviour and usecase is quite specific to Qblox hardware). The VoltageOffset is currently in a deprecated state in the frontend, so reverting the move is still easy. Another reason for doing so would be to unblock https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/878

`VoltageOffset` is indeed a universal (aka not platform-specific) interface that should be shared between several platforms.

Decision: move `VoltageOffset` back into Quantify.

### Backend splitoff notes

> @gdenes: Where do we host the backend splitoff agreed things? For example the things we have just agreed on todays meeting.

quantify-scheduler!460 is a place for discussions and documenting a process (if needed, it may be promoted to epic).

Tobias has an [MR with a hardware backend reference guide](https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/817).
This guide is a proper place to document decisions about backends' structure (but not a process of getting them implemented - issue is still a better place for that).

@slavoutich has added backend splitoff issue to the focus list of developers meetings.

## Pending topics (for next DMs)

### Allowing for both input and output lines of readout to be specified within `Connectivity`
> Currently, quantify doesn't allow to specify both the readout lines and raises an error. It would be good to allow this for the readout modules which would also enable us to make `Connectivity` a directed graph @avarshiny.

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
