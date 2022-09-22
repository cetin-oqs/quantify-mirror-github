## Highlights

### Breaking changes

- Rarely used functionality was removed from `quantify-core` (quantify-core!378, quantify-core!379)
- If `analysis = Analysis(tuid).run()` fails, instead of raising and exception it will return a partially complete
  analysis. Exceptions are intercepted and logged instead. (quantify-core!379).

## Quantify-scheduler

### Merged MRs (highlights)

- QBlox backend: it is now possible to set input output gain attenuation from quantify (quantify-scheduler!458)

## Quantify-core

### Merged MRs (highlights)

*Empty*

## Requested discussions / Any other business

### Conclusion to the discussion on SpecPulse
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/330
- Intended outcome: conclusion on whether we need it and where to place the code

Konstantin (https://gitlab.com/quantify-os/quantify-scheduler/-/issues/330#note_1101844539):
1. rename to SpectroscopyOperation
2. nv_library (leaving it in the circuit library): one lib for each qubit arch
3. leave gate_library unchanged

Adam: uses it too for transmon, so nv_libary not best place, new spectroscopy lib perhaps

Slava: is not so important for normal user, as they interact with DeviceElement

On review:
Slava: plz insert reverse compatibilty aliases where required (e.g. `@deprecated`)

Qblox SE will review before next dev meeting

### Third-party backends (@slavoutich)

- There was an internal discussion by maintainers about how we manage third-party backends.
- *Intended outcome*: people get informed and can ask questions or give suggestions.

### Extra discussion

*Empty*

## Pending topics (for next DMs)

### Public API (No follow up yet since 2022-08-4) [Owner: @rsokolewicz (guidelines, listing)]
Also see https://quantify-hq.slack.com/archives/C02DE4ZENNQ/p1659630403947179?thread_ts=1659541477.414369&cid=C02DE4ZENNQ

We need to discuss about plans for making formal the public APIs so that we do not expose everything within Quantify as a public API. This is so that any internal implementations would not break a dependent package. (quantify-scheduler#313)
- What is public (and thus breaking, in need of using deprecation scheme upon change), what is private
- Make whole modules private?

**Decision**:
- Whatever user needs is public.
- Guideline: "private, unless..."
- Process: minor changes incorporated to actual work.

### Line lengths (No follow up yet since 2022-08-4) [Owner: @damazdejong]
Requested by Damaz - A proposal to improve the way we work with Quantify styles.

Damaz: Codacy is complaining when Black fails to reformat a string to 88 chars.
Zhihao: Docstrings are not formatted at all.
**Decision**: Move the discussion online.

### Intermediate representation (No follow up yet since 2022-08-4) [Owner: @gtaifu]
Xiang: we are interested in discussion on intermediate representation, especially in the context of Quingo compiler (https://dl.acm.org/doi/10.1145/3483528).
**Decision**: Xiang will make slides about Quingo and share them in Slack, later we will schedule a slot for presentation.
