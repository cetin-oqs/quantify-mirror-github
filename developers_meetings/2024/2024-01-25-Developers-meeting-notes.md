## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias(?))

## Highlights

*(empty)*

### Breaking changes

## Quantify-scheduler

### Merged MRs (highlights)



## Quantify-core

### Merged MRs (highlights)


## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### Preventing instrument with label already exist errors @rsokolewicz
In notebooks you often rerun the same cell and if there is any instrument defined QCoDeS will raise an error saying that an instrument with that name already exists. For physical instruments like a Cluster that might okay, but when defining device elements or quantum device I think it should always be okay to reinstantiate it.

**Possible suggestions**:
1. `InstrumentCoordinator` , `Edge`, `DeviceElement`, `QuantumDevice` and `MockLocalOscillator` will silently reinstantiate and not raise warning.
2. Reinstantiate and raise warning.
3. Silently keep the old instance and not raise warning.
4. Keep the old instance and raise warning.

implementation wise, we can use https://microsoft.github.io/Qcodes/api/instrument/#qcodes.instrument.find_or_create_instrument inside the `__init__()` call probably.

### Optional naming of Schedule, Compiler and others @rsokolewicz

I don't like writing SerialCompiler("compiler") , Schedule("a schedule") , QuantumDevice("quantum device"), InstrumentCoordinator("instrument coordinator") , MeasurementControl("measurement control"). 

**Possible suggestions:**
1. Deprecate naming.
2. Making naming optional.

(Refer poll outputs)

### Separating operations for backends @ThomasMiddelburg 
Back in November I decided to move the VoltageOffset operation into the Qblox backend (together with StitchedPulse ) since we did not foresee any other backend implementing it soon. However, we have since decided to keep operations like SetClockFrequency , ShiftClockPhase in the frontend despite them being only implemented for Qblox at this point in time.
I think all of these operations should be treated consistently, so perhaps we should move VoltageOffset back (note: I would keep StitchedPulse in the backend as its behaviour and usecase is quite specific to Qblox hardware). The VoltageOffset is currently in a deprecated state in the frontend, so reverting the move is still easy. Another reason for doing so would be to unblock https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/878

### Backend splitoff notes

> @gdenes: Where do we host the backend splitoff agreed things? For example the things we have just agreed on todays meeting.

## Pending topics (for next DMs)

### Allowing for both input and output lines of readout to be specified within `Connectivity`
> Currently, quantify doesn't allow to specify both the readout lines and raises an error. It would be good to allow this for the readout modules which would also enable us to make `Connectivity` a directed graph @avarshiny. 

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
