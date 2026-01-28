# Profiling

Quantify provides a small profiling helper to measure runtime spent in schedule
compilation and instrument coordinator steps. It is designed for quick, lightweight
checks during development.

The core tool is `ProfiledScheduleGettable`, which wraps a normal
`ScheduleGettable` and records timing information.

## Basic usage

```python
from quantify.gettables_profiled import ProfiledScheduleGettable

profiled_gettable = ProfiledScheduleGettable(
    quantum_device=quantum_device,
    schedule_function=schedule_function,
    schedule_kwargs=schedule_kwargs,
)

profiled_gettable.initialize()
# run your acquisition here
profiled_gettable.close()

profile = profiled_gettable.log_profile()
profiled_gettable.plot_profile()
```

### Notes

- `log_profile()` returns the collected timing information and can optionally write
  it to JSON if you pass `path` and `filename`.
- `plot_profile()` writes a simple PDF plot of the average runtimes.
