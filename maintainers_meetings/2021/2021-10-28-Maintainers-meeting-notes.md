## Present:

### Maintainers and Project Owners

- [ ] Kelvin
- [ ] Luis
- [ ] Damien
- [ ] Victor
- [ ] Slava
- [ ] Adriaan (PO)
- [ ] Jules (PO)

### Community

- [ ] Jordy
- [ ] Adam
- [ ] Diogo
- [ ] Gijs
- [ ] Damaz

## Introduction new member:

## Highlights:
- We now have both v0.5 for core and scheduler! Thanks to Damien and Adriaan for the release in quantify-scheduler.

- Quantify-core dataset v2 specification has been merged! (https://gitlab.com/quantify-os/quantify-core/-/merge_requests/224).


### Quantify-scheduler:

### v0.6 milestone
- We need to come up with prio list for v0.6. Kelvin and Damien to discuss and come up with initial `key` prios from the issues list?

- Breaking changes: `instrument_coordinator.last_schedule` is now a property (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/252).

- Factor out `mock_setup` from `test`? (https://gitlab.com/quantify-os/quantify-scheduler/-/issues/211)

- RampPulse incorrect sampling (https://gitlab.com/quantify-os/quantify-scheduler/-/issues/212)

- Default `init_duration` for spectroscopy schedules has been reduced from `200e-6` to `10e-6` (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/237/)

- ICC for generic components (https://gitlab.com/quantify-os/quantify-scheduler/-/issues/208, https://gitlab.com/quantify-os/quantify-scheduler/-/issues/215).
    - Design needed.


#### Merged MRs (highlights)
- ScheduleGettableSingleChannel underwent a minor refactor (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/249).

- ScheduleGettableSingleChannel now supports trace acquisitions (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/248).


### Quantify-core:

- Mentioned in highlights.

#### v0.6 milestone

- Milestone board: https://gitlab.com/quantify-os/quantify-core/-/milestones/9
- Target: End of October

- Discussion (still draft):
    - Dataset v2 implementation draft (https://gitlab.com/quantify-os/quantify-core/-/merge_requests/243)
    - Multifile data extractor function (https://gitlab.com/quantify-os/quantify-core/-/merge_requests/239)

- Discussion:
    - Improvements proposal ci (https://gitlab.com/quantify-os/quantify-core/-/merge_requests/215)


#### Merged MRs (highlights)
- Plotmon refresh has been factored out of MeasurementControl (https://gitlab.com/quantify-os/quantify-core/-/merge_requests/248).


## Requested discussions:

- (Requested by Kelvin) Have formal procedure on external contributions.


## AOB:
-

## Pending topics (for next MMs):
-
