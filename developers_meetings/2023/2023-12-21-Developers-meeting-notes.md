## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Slava, Edgar)
- https://gitlab.com/groups/quantify-os/-/epics/1 **Formalize compilation configuration** (spearheaded by: Tobias)

## Highlights

`quantify-core-0.7.4` released, see [changelog](https://gitlab.com/quantify-os/quantify-core/-/blob/main/CHANGELOG.md?ref_type=heads#074-2023-12-15) for details.
`quantify-scheduler-0.18.0` is going to be released soon.

### Breaking changes

- Operations - Modify the parameters of the `VoltageOffset` operation (please also note below that this operation is moved). (quantify-scheduler!863)
  - Deprecate the `duration` parameter. The duration of a `VoltageOffset` is always 0.
  - Make the `port` parameter non-optional, and the `clock` parameter by default `BasebandClockResource.IDENTITY`.
  - N.B., this changes the order of the arguments. The correct signature is now `VoltageOffset(offset_path_0, offset_path_1, port, clock=BasebandClockResource.IDENTITY, t0=0, reference_magnitude=None)`. Using the `duration` parameter reults in a `FutureWarning`.
- Deprecation - removed deprecated code: (quantify-scheduler!881)
  - function `helpers.convert_hw_config_to_portclock_configs_spec`
  - argument `repetitions` in `ScheduleGettable.process_acquired_data`
  - method `ScheduleGettable.generate_diagnostics_report`
  - argument `t` in `NumericalWeightedIntegrationComplex`

## Quantify-scheduler

### Merged MRs (highlights)

- Testing - Silence some warnings when running pytest. (quantify-scheduler!872)
- Documentation - Add colored terminal output when building documentation. (quantify-scheduler!883)
- Qblox backend - Add `_preprocess_legacy_hardware_config` to `QuantumDevice.generate_hardware_compilation_config`. (quantify-scheduler!885)
- Compilation - Move the default device `compilation_passes` from the `QuantumDevice.generate_device_config()` to the `DeviceCompilationConfig` datastructure to ensure backwards compatibility (quantify-scheduler!884).

## Quantify-core

### Merged MRs (highlights)

- Documentation - Add colored terminal output when building documentation. (quantify-core!502)
- SI utilities - Cast large values for seconds to minutes or hours (quantify-core!501)

## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Requested discussions / Any other business

### LTS release of `quantify`?

> @slavoutich: At the weekly maintainers sync we have discussed the ideas how to split backends from `quantify-scheduler`
> and concluded that one of the best options for that is releasing an LTS of Quantify and allow ourselves to break
> several things afterwards. Besides splitting backends, that could include making bunch of stuff private or
> cleaning up measurement control. In addition, our marketing department will be happy about a stable release :)
>
> Downsides are that we must indeed commit into the maintaining a stable branch and ensure it is stable.
>
> I would like to hear what your thoughts are on that.

## Pending topics (for next DMs)

### Overview of current state of Acquisition redesign and work remaining

> @ereehuis promises to provide this upon new RawDataset implemented in quantify-scheduler
> Upcoming first milestone: set of agreed upon requirements for RawDataset and ProcessedDataset by August 1st
