# Start Instrument Monitor in Juice

```{admonition} Note
:class: important
This documentation is only applicable to **OrangeQS Juice systems**. Ensure you are working on an OrangeQS Juice platform before proceeding.
```

```{admonition} Prerequisite
:class: warning
The extension `orangeqs_juice_ext.device_and_instruments` **must be installed** to use these features.
```
Run this in your Juice service or notebook:

```python
from orangeqs.juice_ext.device_and_instruments.instrument_monitor import InstrumentMonitorPublisher

InstrumentMonitorPublisher().start()
```

After starting, open the Instrument Monitor dashboard page to view live instrument status updates.
