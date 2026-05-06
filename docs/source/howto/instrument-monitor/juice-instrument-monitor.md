# Start Instrument Monitor in Juice

```{admonition} Note
:class: important
This documentation is only applicable to **OrangeQS Juice systems**. Ensure you are working on an OrangeQS Juice platform before proceeding.
```

Run this in your Juice service or notebook:

```python
from quantify.juice.insmon import InstrumentMonitorPublisher

InstrumentMonitorPublisher().start()
```

After starting, open the Instrument Monitor dashboard page to view live instrument status updates.
