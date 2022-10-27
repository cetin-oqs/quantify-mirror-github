## Highlights

### Breaking changes

- Qblox backend now resets clock phase every measurement by default (quantify-shceduler!434)
- `quatnify_core.visualization.SI_utilities.set_xlabel()` funciton has changed signature. (quantify-core!376)

## Quantify-scheduler

### Merged MRs (highlights)

- Writing pulse sequence file on disk can be disabled in Qblox backend (quantify-scheduler!438)
- Optimization/bugfix in Qblox acquisition manager (quantify-scheduler!478):
  - It is possible te set length of scope acquisition
  - It is possible to set different duration for each sequencer in acquisition.
- To avoid state-dependent behaviour inconsistencies in tests, all instrruments are closed at the start of every test.
  This, however, increases the duration of the test suite ~~significantly~~ slightly (quantify-scheduler!492)

## Quantify-core

### Merged MRs (highlights)

- `load_settings_onto_instrument()` function (which loads settings from a specified TUID onto the current setup) now supports granular upload (onto a specific instrument, channel or parameter) (quantify-core!384:)

## Requested discussions / Any other business

### @gdenes: Removing the deprecated functionality

> We're going to have a small quantify-scheduler minor release in the following 1-2 weeks. I want to have a small
> discussion whether we can remove deprecated functionality, which we already said would be removed in previous
> versions, like 0.7.0.
### Extra discussion

*Empty*

### Review open (external) MRs

Given the somewhat decreased number of open MRs, we should be able to review using:
- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests
- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

## Pending topics (for next DMs)

### Public API (No follow up yet since 2022-08-4) [Owner: @rsokolewicz (guidelines, listing)]
Also see https://quantify-hq.slack.com/archives/C02DE4ZENNQ/p1659630403947179?thread_ts=1659541477.414369&cid=C02DE4ZENNQ

We need to discuss about plans for making formal the public APIs so that we do not expose everything within Quantify
as a public API. This is so that any internal implementations would not break a dependent package. (quantify-scheduler#313)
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
Xiang: we are interested in discussion on intermediate representation, especially in the context of Quingo compiler
(https://dl.acm.org/doi/10.1145/3483528).
**Decision**: Xiang will make slides about Quingo and share them in Slack, later we will schedule a slot for presentation.
