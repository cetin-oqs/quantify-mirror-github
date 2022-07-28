## Highlights
_None_

## Breaking changes
_None_

## Quantify-scheduler
_None_

#### Merged MRs (highlights)
- New scheduler tutorials [Schedules and Pulses; Compiling to Hardware; Operations and Qubits] (QAE-23) (quantify-scheduler!336)
- Generalize Qblox Backend for External Downconverters (QAE-134) (quantify-scheduler!418)
- Add generate_diagnostic_report method to ScheduableGettable (QAE-95) (quantify-scheduler!408)
- Call `determine_absolute_timing` in `qcompile` when no `device_cfg` supplied (quantify-scheduler!436)
- Pin sphinx to 5.0.2 due to crash in napoleon (_consume_inline_attribute) (quantify-scheduler!437)
- Qblox backend - Remove all references to the inactive `"line_gain_db"` param (quantify-scheduler!435)

## Quantify-core
_None_

#### Merged MRs (highlights)
_None_

## Requested discussions / Any other business

- Follow-up on edge naming (due to disallowed `-`)
  - Change to underscore in edge names
  - Disallow underscore in qubit names:
    - Raise error upon creation

- Adriaan: On the graph based compilation https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/407 Konstantin raised some valid questions on naming:
  - "backend is too generic a name"
  - ...


## Pending topics (for next DMs)
_None_
