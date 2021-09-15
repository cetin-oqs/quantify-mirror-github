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

## Current state:

- Any new updates.

### Quantify-scheduler:

- Any new updates.

### Quantify-core:

- Focus for the near future: releasing **Quantify-core v1.0**.
    - Timeline target: December.
    - High-level features target: Implementing and integrating the new dataset.
    - See discussion in slack and gitlab [quantify-core MR 224](https://gitlab.com/quantify-os/quantify-core/-/merge_requests/224), [quantify-core RTD MR 224](https://quantify-quantify-core--224.com.readthedocs.build/en/224/technical_notes/index.html).

## Requested discussions:

- (Requested by Adriaan) Suppress warning in load_settings_onto_instrument when trying to set parameters to None (quantify-core#232).
    - When loading parameters from snapshots, sometimes parameters are not yet configured and are set to None. When reloading settings, we get warning due to setting to None.
    - We agree that these warnings should be suppressed.
    - Actionable task?

- (Requested by Victor) Heads up: we are not following proper process for milestones/issue triage/features implementation/etc.
    - Review this when all maintainers are back, and get back on track.

## AOB (max 5 mins):

- May be better for core and scheduler to be one repo
    - Easier to merge, deal with dependencies
    - Alternatively, reduce coupling between core and scheduler
    - Discuss another time

- (Requested by Slava) rename/restructure branches
    - Suggest combining master and develop into main
    - Maintenance branches as well
    - Decision approved, create issue to follow up later

- (Suggested by Adriaan) nightly releases
- (Requested by Slava) use our own CI fleet (custom runners)
- (Requested by Victor) pending implementation: ship tests with pypi
    - Kelvin did you pick this up a while ago?
        - Yes, to be done.

## Pending topics (for next MMs):

