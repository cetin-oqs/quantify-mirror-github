(run-id-quickstart)=
# Run ID quickstart

```{admonition} Note
:class: important
This documentation is only applicable to **OrangeQS Juice systems**. Ensure you are working on an OrangeQS Juice platform before proceeding.
```

```{admonition} Prerequisite
:class: warning
The extension `orangeqs_juice_ext.device_and_instruments` **must be installed** to use these features.
```

A run ID tags all data from a measurement run so you can trace data to a specific session.

## 1) Configure run IDs for your service

Edit `identifiers.toml` and add:

```toml
[services."device"]
run = "device"
```

Common locations:
- `<your_lab_repo>/src/lab/config/identifiers.toml`
- `/etc/juice/config/identifiers.toml`

Validate config:

```bash
juice config list identifiers
```

Apply changes by restarting the services.

```python
from orangeqs.juice.client.service import restart_service

restart_service("device") # or other service name
```

Alternatively, restart `juice` from the terminal as an `admin` user:

```bash
juice install --restart
```

## 2) Generate a new run ID

Run this inside the `device` service kernel:

```python
from orangeqs.juice_ext.device_and_instruments import new_run_id

new_run_id()
```

This creates and activates a new current run ID for that service.

## 3) Tag data with the current run ID

Use `current_run_id()` whenever you report data (inside the same service):

```python
from orangeqs.juice_ext.device_and_instruments import current_run_id

my_data = run_measurement()
my_data["run_id"] = current_run_id()
store_data(my_data)
```

## 4) Read the latest run ID from anywhere

Use `latest_run_id()` from any service or user container:

```python
from orangeqs.juice_ext.device_and_instruments import latest_run_id

run_id = latest_run_id()
load_data_for_run(run_id)
```

## Best practice

Call `current_run_id()` and `latest_run_id()` at use time, so you always use the most up-to-date run ID.
