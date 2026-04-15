(di-extension)=
# Device & instruments management

```{admonition} Note
:class: important
This documentation is only applicable to **OrangeQS Juice systems**. Ensure you are working on an OrangeQS Juice platform before proceeding.
```

```{admonition} Prerequisite
:class: warning
The extension `orangeqs_juice_ext.device_and_instruments` **must be installed** to use these features.
```

The _Device & instruments management_ extension is responsible for managing device configuration and activation, instrument configuration and storing measurement data.

## Key Features

```{toctree}
:maxdepth: 1

run_id_quickstart
monitoring_quickstart
run_id
measurement_control/custom_data_source
```

## Description

**The device and instrument configuration describe a quantum device and how it maps to physical instruments.**
The device configuration describes the layout and design of a quantum device, e.g. a quantum chip.
This describes the elements of the device (qubits, couplers, feedlines), including their connection and design parameters.
The instrument configuration maps a device configuration to physical instruments that interact with the quantum device.

**The extension manages a library of device configurations and is able to activate a configuration from the library, thereby setting up the required instruments.**
The library contains multiple device configurations that can be listed, added, removed and activated.
The extension adds an OrangeQS Juice service where devices will be activated.
Only one device can be activated at a time.
Activating a device configuration ensures that the device is ready to run tests and measurements.
The activation function activates a device and is responsible for configuring all instruments and populating the service namespace with a quantum_device.
Note that part of the instrument initialization could also happen at service boot.

**The extension ships with dashboard pages for device activation and visualization, instrument monitoring and plot monitoring.**
The device page shows a visualization of the currently activated device, the device library from which a device can be activated and deactivated and the kernel status of the OrangeQS Juice service.
The instrument monitor shows all initialized instruments and their status.
The plot monitor displays a plot of the current experiment, which updates continuously as new data points become available.

**Finally, the extension configures and manages how experiment data is stored on disk and in the database.**
The extension stores measurement and analysis results in a common shared location.
It associates each separate experiment with a unique time-based identifier.
It stores updated device parameters (quantities of interest) in the Influx time-series database.
It associates experiments and device parameter with a unique run identifier.

## Dependencies

- [`quantify`](https://quantify-os.gitlab.io/quantify/) for managing the quantum device, defining measurements and storing measurement results.
- [`quantify_scheduler`](https://quantify-os.org/docs/quantify-scheduler/) for controlling instruments and compiling hardware schedules.
