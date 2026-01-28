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

```{toctree}
:caption: Dataset design
:maxdepth: 1

Xarray_introduction
```
