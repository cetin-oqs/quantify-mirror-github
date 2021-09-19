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

## Introduction new member:
- Gijs (from Orange QS)

## Current state:

- Any new updates.
- Nothing much (mostly minor fixes).

### Quantify-scheduler:

- Any new updates.

### Quantify-core:

- Focus for the near future: releasing **Quantify-core v1.0**.
    - Timeline target: December.
    - High-level features target: Implementing and integrating the new dataset.
    - See discussion in slack and gitlab [quantify-core MR 224](https://gitlab.com/quantify-os/quantify-core/-/merge_requests/224), [quantify-core RTD MR 224](https://quantify-quantify-core--224.com.readthedocs.build/en/224/technical_notes/index.html).
    - Action: New meeting with interested parties
    - Action: How do we divide the work units such that we can release the versions in a timely manner?
    - Action: Define the specification [Victor already working on]
    - Action: See example from Sander de Snoo [modularization]
    - Action: Update InstrumentMonitor and plotmon to use the data server kind of IO.
    - Action: Analysis, MC

## Requested discussions:

- (Requested by Adriaan) Suppress warning in load_settings_onto_instrument when trying to set parameters to None (quantify-core#232).
    - When loading parameters from snapshots, sometimes parameters are not yet configured and are set to None. When reloading settings, we get warning due to setting to None.
    - We agree that these warnings should be suppressed.
    - Actionable task? [Adam already working on an MR]

- (Requested by Victor) Heads up: we are not following proper process for milestones/issue triage/features implementation/etc.
    - Concern: Bugs not being picked up, old issues being missed, milestones not being assigned.
    - Actionable: Victor to discuss with Adriaan


## AOB (max 5 mins):

- May be better for core and scheduler to be one repo
    - Easier to merge, deal with dependencies
    - Alternatively, reduce coupling between core and scheduler
    - Not urgent: Postponed to another

- (Requested by Slava) rename/restructure branches
    - Suggest combining master and develop into main
    - Maintenance branches as well
    - Decision approved, create issue to follow up later

- (Suggested by Adriaan) nightly releases
    - Nightly pypi pre-releases.
    - Put on hold.

- (Requested by Slava) use our own CI fleet (custom runners)
    - More time needed.

- (Requested by Victor) pending implementation: ship tests with pypi
    - Kelvin did you pick this up a while ago?
        - Yes, to be done.

- Always introduce new folks in the MM.

## Pending topics (for next MMs):

- Stricter review of the SW architecture.
