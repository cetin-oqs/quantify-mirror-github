(sec-dataset-design)=

# Dataset design

In this part of the documentation, you will find the dataset specification, starting with a brief overview of {doc}`Xarray <xarray:index>` on which the Quantify dataset is based, and examples of datasets that comply with that specification. Along with that, you will also find some information on the design choices and known limitations.

(dataset-spec-attributes-primary-secondary-rel)=

## Dataset attribute relationships

Dataset attributes can define relationships between variables, such as calibration
points used to interpret other variables.

(dataset-spec-coord-attrs-required)=

## Required coordinate attributes

Coordinates should include required attributes such as units and descriptive names
when applicable.

(dataset-spec-vars-attrs-required)=

## Required variable attributes

Data variables should include required attributes such as units and descriptive
names when applicable.

(dataset-spec-attrs-required)=

## Required dataset attributes

Datasets should include required metadata attributes describing the acquisition
context and provenance.

(sec-nested-mc-example)=

## Nested MeasurementControl example

Nested measurement control examples are covered in the Measurement Control how-to.
See {doc}`/howto/measurement-control` for a complete walkthrough.

(sec-dataset-advanced-examples)=

## Advanced dataset examples

Advanced examples are documented alongside the dataset design reference.

(sec-dataset-v2)=

## Dataset v2

Dataset v2 is the second format of the dataset that {class}`~quantify.measurement.control.MeasurementControl` makes. Call `run` or `run_adaptive` with `return_dataset_v2=True` to get it. The default is still the legacy format. {func}`~quantify.data.handling.is_dataset_v2` tells which format a dataset has. To analyse a dataset v2, see {ref}`howto-analysis-dataset-v2`.

Every gettable has to return its acquisition as an `xarray.Dataset`, for example a `ScheduleGettable` that was made with `return_xarray=True`. A gettable that returns numbers raises a `TypeError`. With `run_adaptive`, the adaptive function gets the same numbers as with the legacy format, so it can only measure what an adaptive run with the legacy format can measure.

These are the main differences with the legacy format:

| | Legacy dataset | Dataset v2 |
| --- | --- | --- |
| Dimension of the sweep | `dim_0` | `mc_point`, with one entry per point and no coordinate of its own |
| Settables | the coordinates `x0`, `x1`, ... (some old datasets hold them as variables) | the same coordinates, along `mc_point` |
| Data variables | `y0`, `y1`, ..., with real numbers | one variable for each acquisition channel, named after the channel as text (the channel `0` is `"0"`) |
| Complex numbers | split into two real variables, except for the protocols `TriggerCount`, `Timetag` and `ThresholdedAcquisition`, which give one | kept in one variable |
| Other dimensions | none | a channel can have more dimensions after `mc_point`, for example the samples of a trace |

Before the first acquisition, a dataset v2 has no data variables, because a gettable does not declare its channels in advance.

### Attributes of a channel

| Attribute | Meaning |
| --- | --- |
| `long_name`, `units` | Always there. Kept from the acquisition if it has them. Otherwise they come from the protocol: for example `Voltage 0` and `V`, or `Counts 1` with no unit. A protocol without a rule gives the name of the channel and no unit. |
| `acq_protocol` | The protocol of the acquisition, for example `SSBIntegrationComplex`, if the acquisition has it. |
| `acq_channel` | Only for a channel whose name was a number, such as `0`: that number, with its type. A channel with a text name does not have it. |
| `real_imag` | The `real_imag` of the gettable, if it has one. It tells how a complex channel is split into real numbers: `True` for I and Q, `False` for magnitude and phase. |
| `device_elements` | The device elements that the channel measures, for example `["q0"]`. It is only there for a schedule that is written at the circuit level, with gates such as `Measure`. After saving and loading, a list with one name comes back as that name, and an empty list as an empty array. A list with more names stays a list. |

### Attributes of the dataset

The dataset has the attributes `tuid`, `name` and `dataset_v2` (`True`). It also has the flags `grid_2d`, `grid_2d_uniformly_spaced` and `1d_2_settables_uniformly_spaced`, as the legacy format has. A sweep that was made with `setpoints_grid` over two settables also has the sizes `xlen` and `ylen` of the grid.

### Reading a dataset v2

- {func}`~quantify.data.handling.get_s21` gives the complex transmission S21 of one channel, for either format. For a dataset v2 it raises a `ValueError` if the `acq_protocol` of the channel is one for counts, times or states. For a legacy dataset it only gives the channel 0 (`y0` and `y1`), or `y0` itself if there is no `y1`.
- {func}`~quantify.data.handling.split_complex` splits complex values into two real variables: I and Q or, with `real_imag=False`, magnitude and phase in deg. Values that are already real come back as one variable.
- {func}`~quantify.data.handling.channels_of_device_element` gives the names of the channels that measure a device element.

```{toctree}
:caption: Dataset design
:maxdepth: 1

Xarray_introduction
```
