# Juice

```{admonition} Note
:class: important
This documentation is only applicable to **OrangeQS Juice systems**. Ensure you are working on an OrangeQS Juice platform before proceeding.
```


This page explains what Juice is and how it can integrate Quantify.
```{figure} ../../images/juice_logo_landscape.svg
:alt: Juice logo
:width: 200px
:align: center
:target: https://orangeqs.com/products/orangeqs-juice/
```

Juice is a purpose-built open-source operating system designed to empower quantum laboratories with a seamless and intuitive environment for managing their test setups. It enables users to monitor and control their lab infrastructure in real time, while also offering a flexible framework and graphical user interface (GUI) for integrating custom code.

To learn more about Juice, check out the [documentation](https://docs.orangeqs.com/juice/core/) or connect with other users and developers in the [Juice community](https://community.orangeqs.com/)!

## Installation 
To install Quantify within a Juice environment, follow the steps described in [Package Installation](https://docs.orangeqs.com/juice/core/dev/tutorials/getting-started/first-steps.html#installing-juice-extensions-and-python-packages). If you are developing on Quantify and would like to do an editable install of Quantify, follow the steps described in [Editable Install](https://docs.orangeqs.com/juice/core/dev/tutorials/basics/installing-editable-package.html).

```{admonition} Note
:class: important
Replace the `<package_name>` in dependencies with `quantify[juice]` in order to use the Juice related tools. If the optional dependency is not mentioned, the following tools developed in Quantify for a Juice environment would not be available. 
```
There are three GUI elements specific to quantify that can be viewed on a Juice dashboard. 

## Plotmon

## Insmon

## Experiment Browser


```{toctree}
:maxdepth: 1

juice-plotmon
```