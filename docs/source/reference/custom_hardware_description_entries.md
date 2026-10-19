(sec-custom-hardware-description-entries)=

# Custom `hardware_description` entries

A backend's `HardwareCompilationConfig` doesn't require every `hardware_description`
entry to be about that backend's own hardware: an entry the backend's compiler doesn't
recognize still passes validation, and is simply skipped at compile time rather than
rejected -- see {ref}`sec-che-validation` below for how.

That makes the `HardwareCompilationConfig` useful as more than compiler input: a single
document describing your whole setup, with `hardware_description` listing the
instruments a backend compiles for, plus anything else (e.g. a VNA, a switch matrix, a
DC flux source) that your own code drives directly. You get one place to look for
"what hardware do I have," instead of maintaining a separate list for your own tooling,
and your own code can read that same document and pick out only the entries it cares
about, exactly as the backend does for its own.

(sec-che-validation)=

## How a generic entry survives validation

Two things make this possible.

First, {obj}`~.backends.types.common.HardwareDescription`'s discriminator field is a
plain `str`, not a closed `Literal` of known instrument types:

```python
class HardwareDescription(DataStructure):
    instrument_type: str
    model: str | None = None
```

`instrument_type` and `model` are the only fields every instrument description carries;
neither quantify nor a vendor backend validates `instrument_type` against a known list,
so any string is accepted.

Second, a backend's `HardwareCompilationConfig`'s `hardware_description` field is typed
as a union that includes the plain base class, not only the vendor's own subclass:

```python
from quantify.backends.types.common import (
    HardwareCompilationConfig,
    HardwareDescription,
)


class VendorHardwareDescription(HardwareDescription):
    ref: str  # whatever fields this vendor's own instruments need


class VendorHardwareCompilationConfig(HardwareCompilationConfig):
    hardware_description: dict[str, HardwareDescription | VendorHardwareDescription]
```

An entry that only uses `instrument_type` and `model` validates against the plain
`HardwareDescription` member of that union, so it can sit in the same
`hardware_description` dict as the vendor's own instruments, using the backend's
existing, unmodified `HardwareCompilationConfig`.
Below, `cluster0` is an instrument the vendor's backend compiles for as usual, and
`vna0` is a custom instrument that backend has never heard of, added in the same
`hardware_description` dict:

```python
quantum_device.hardware_config(
    {
        "config_type": "package.backend.VendorHardwareCompilationConfig",
        "hardware_description": {
            # An instrument the vendor's backend compiles for as usual.
            "cluster0": {"instrument_type": "Cluster", "ref": "internal"},
            # A custom instrument that backend knows nothing about.
            "vna0": {"instrument_type": "VectorNetworkAnalyzer"},
        },
        "hardware_options": {},
        "connectivity": {"graph": []},
    }
)

resolved = quantum_device.generate_hardware_compilation_config()
resolved.hardware_description
# {'cluster0': VendorHardwareDescription(instrument_type='Cluster', model=None, ref='internal'),
#  'vna0': HardwareDescription(instrument_type='VectorNetworkAnalyzer', model=None)}
```

Which union member each entry resolves to is decided by shape, not identity: `cluster0`
has a `ref` field that isn't declared on the base `HardwareDescription`, so it only
validates against the vendor-specific member of the union. `vna0` has no extra fields,
so it validates against the base `HardwareDescription` itself -- not because pydantic
knows it's a VNA, but because that's the member its shape satisfies.

`vna0` validating is only half the story -- it still needs to be ignored at compile
time rather than misinterpreted as the vendor's own hardware. The Qblox-scheduler
backend, for example, re-validates `hardware_description` against a much stricter,
vendor-internal type before generating any instructions, and silently drops any entry
that doesn't match it. A custom entry like `vna0` doesn't match anything Qblox-specific,
so it never reaches program generation; a real `cluster0` does, because `ref` is exactly
what a real Qblox cluster entry requires. This is what makes the pattern safe in
general: a backend only acts on `hardware_description` entries it actually recognizes,
so entries meant for your own tooling can never be picked up and misinterpreted by
someone else's compiler.

(sec-che-extra-fields)=

## Adding an instrument with its own extra fields

The pattern above only covers `instrument_type` and `model` -- those are the only
fields every `HardwareDescription` carries. An entry that needs its own extra fields
(a serial number, a calibration file path, anything specific to that instrument) will
not validate against the plain `HardwareDescription` member, so it needs its own
description class, and a `hardware_description` field typed to accept it.

You do not need the vendor's cooperation for this: subclass their
`HardwareCompilationConfig` yourself, widening only `hardware_description`. Everything
else -- `hardware_options`, `connectivity`, `compilation_passes` -- is inherited
unchanged:

```python
class CustomHardwareDescription(HardwareDescription):
    serial_number: str


class MyVendorHardwareCompilationConfig(VendorHardwareCompilationConfig):
    hardware_description: dict[
        str,
        HardwareDescription | VendorHardwareDescription | CustomHardwareDescription,
    ]
```

Point `config_type` at your subclass instead of the vendor's. This is the same
resolution used everywhere in quantify: a dotted import path, resolved with a plain
`importlib` import at validation time -- no registry to add anything to, and nothing in
quantify needs to know your package exists ahead of time.

```python
quantum_device.hardware_config(
    {
        "config_type": "my_package.backend.MyVendorHardwareCompilationConfig",
        "hardware_description": {
            "cluster0": {"instrument_type": "Cluster", "ref": "internal"},
            "vna0": {
                "instrument_type": "VectorNetworkAnalyzer",
                "serial_number": "abc123",
            },
        },
        "hardware_options": {},
        "connectivity": {"graph": []},
    }
)

resolved = quantum_device.generate_hardware_compilation_config()
resolved.hardware_description["vna0"]
# CustomHardwareDescription(instrument_type='VectorNetworkAnalyzer', model=None, serial_number='abc123')
resolved.compilation_passes
# unchanged -- inherited from VendorHardwareCompilationConfig
```

(sec-che-own-tooling)=

## Reading your own entries from the shared description

The same `hardware_description` your backend validates is available to your own code
too -- `quantum_device.generate_hardware_compilation_config().hardware_description` is
just a `dict`. Write a small filter that keeps only the entries you care about, and
ignore the rest, the same way a backend ignores `vna0`:

```python
def instruments_of_type(hardware_description, instrument_type):
    return {
        name: entry
        for name, entry in hardware_description.items()
        if entry.instrument_type == instrument_type
    }


instruments_of_type(resolved.hardware_description, "VectorNetworkAnalyzer")
# {'vna0': CustomHardwareDescription(instrument_type='VectorNetworkAnalyzer', model=None, serial_number='abc123')}
```

This is how a custom entry becomes useful: your own code reads it straight out of the
same `hardware_description` a backend already validates, and drives the real instrument
directly -- entirely outside {class}`~.backends.types.common.HardwareCompilationConfig`'s
own `compilation_passes`. Nothing about this is specific to any one vendor or to
`CustomHardwareDescription`; the same filter works against any `hardware_description`,
whatever backend produced it.

## See also

- {ref}`sec-backend-api-requirements` -- the full API a backend must implement: the
  instrument coordinator component, the compilation module, the minimal backend
  definition, and the reference test case.
- {ref}`sec-hardware-backends` -- a step-by-step walkthrough implementing a backend
  against a mock instrument, from `CompilationNode`s through `InstrumentCoordinatorComponent`s.
