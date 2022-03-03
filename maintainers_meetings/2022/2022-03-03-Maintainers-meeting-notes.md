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

- Docs issue for quantify-scheduler (zhinst). Maintainers decided to remove intersphinx mapping of zhinst related objects.

## Breaking changes:
- * Instrument Coordinator - IC stop function has an `allow_failure` parameter which allows IC components attached to it to fail to stop with warning instead of raising errors. Allows for situations when some components cannot have a stop instruction sent before the prepare stage. (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/359)
- * Zhinst backend - Removed `latency` and `line_trigger_delay` keys in the channels of the devices for the Zhinst hardware config. (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/363)


### Quantify-scheduler:
- Present milestones. (https://gitlab.com/quantify-os/quantify-scheduler/-/milestones)
_`scheduler`: by Friday_


#### Merged MRs (highlights)
- Adds multiplexing schedule to the verification schedules (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/329).


### Quantify-core:
- There will be delays for the release of v1.0 due to many intersecting circumstances.


#### Merged MRs (highlights):


## Requested discussions:


## AOB:
- Open the floor.  

## Pending topics (for next MMs):

- No pending topics
