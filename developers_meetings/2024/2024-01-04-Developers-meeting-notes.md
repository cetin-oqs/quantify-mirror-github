## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

`quantify-scheduler-0.18.0` has been released, see [changelog](https://gitlab.com/quantify-os/quantify-scheduler/-/blob/main/CHANGELOG.md?ref_type=heads#0180-2023-12-22) for details.

### Breaking changes

- Qblox backend - Fix missing signal on O2 and O4 outputs of baseband modules in real mode (reverting quantify-scheduler!803). (quantify-scheduler!891)

## Quantify-scheduler

### Merged MRs (highlights)

- Operations - Make it possible to specify a custom name for `StitchedPulse`. `StitchedPulse` instances created by `long_square_pulse`, `long_ramp_pulse` and `staircase_pulse` now have the same name as the factory function. (quantify-scheduler!871)
- Visualization - Allow plotting `VoltageOffset` operations in both the `"mpl"` and `"plotly"` backends. (quantify-scheduler!873).
- Qblox backend - Add io_name validators for connectivity (both graph input list and legacy hardware config) in QbloxCompilationConfig, as well as a get_valid_channels method in the cluster module and pulsar hardware descriptions (quantify-scheduler!874)

## Quantify-core

### Merged MRs (highlights)

*(empty)*

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

> @djweigand: Couple of requested discussions from myself and @npiot that come out of the spin qubit development:
>
> - We would like a mechanism for unstable features so that we can start merging them earlier in development, even if development takes multiple releases (avoiding huge MRs). Examples are loops and the new spin qubit backend. Our suggestion would be a key experimental_features or something like that in the hardware config.
> - How to implement gates as subschedules (we talked about this before, but I'm not sure where we landed). Would be nice to document this.
> - We should improve the nomenclature for ports with the new connectivity. When talking about it, it is not clear if you talk about electronics, connections to the chip, or even connections on the chip.
> - `device_under_test` should get subfolders. Our suggestion is one folder per qubit family where appropriate, and an init for easy access. E.g. `device_under_test.transmon.TransmonFluxTunable` and `device_under_test.transmon.TransmonFluxTunableWithCoupler` etc. This will be required for spin qubits, but we think it is also a good idea for transmons.
>
> This is a lot, so not all of these need to be done today of course

## Pending topics (for next DMs)

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st
