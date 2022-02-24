## Present:

### Maintainers and Project Owners

- [ ] Kelvin
- [ ] Damien
- [ ] Slava
- [ ] Adriaan (PO)
- [ ] Jules (PO)

### Community

- [ ] Jordy
- [ ] Adam
- [ ] Diogo
- [ ] Gijs
- [ ] Damaz
- [ ] Vraj
- [ ] Tobias
- [ ] Achmed

## Introduction new member:

## Highlights:

- Docs issue solved temporarily. QCoDeS version pinned to <0.32.0 again in both repos.

## Breaking changes:

- Gettables - `ScheduleGettable` now first stops all instruments in IC during initialization (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/324)

### Quantify-scheduler:
- Present milestones. (https://gitlab.com/quantify-os/quantify-scheduler/-/milestones)

#### Merged MRs (highlights)

- QuantumDevice - Unknown values are initialized as `float('nan')` (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/356/)
- Qblox ICCs - Stop now disables sync on all sequencers to prevent hanging during next run, where it gets re-enabled if needed (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/324)
- Qblox ICCs - Fixed bug where QRM scope mode sequencer does not get set correctly (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/342/)
- Qblox backend - NCO phase now gets reset every averaging loop (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/337)
- Zhinst backend - Fixes bug when doing SSRO experiments. No more duplicated shots. Adds support for BinMode.APPEND during compilation. (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/358)


### Quantify-core:
- Please mind we set the deadline for a 1.0 release before the 14th of March.
  - Milestones: https://gitlab.com/quantify-os/quantify-core/-/milestones/9
  - Status data backends https://gitlab.com/quantify-os/quantify-core/-/merge_requests/303?

#### Merged MRs (highlights):

- Allow `test_basic_1d_plot` to fail on Windows (https://gitlab.com/quantify-os/quantify-core/-/merge_requests/306)
- Measurement control - Add option to not save data in MC (https://gitlab.com/quantify-os/quantify-core/-/merge_requests/308)

## Requested discussions:

- Google meet access rights
- Plan next releases `core` and `scheduler`

## AOB:

- Open the floor.

## Pending topics (for next MMs):

- No pending topics
