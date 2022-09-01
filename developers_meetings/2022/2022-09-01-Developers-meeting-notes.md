## Highlights

### Breaking changes

- (quantify-core!371) Refactored and moved some helper functions from quantify-core to quantify-scheduler.

## Quantify-scheduler

### Merged MRs (highlights)
- Fix UnicodeDecodeError when pip installing from source on Windows (also see quantify-core!367) (quantify-scheduler!464)
- `search_settable_param` fix for finding wrong parameters (quantify-scheduler!461)
- Add xxhash to requirements (quantify-scheduler!460)

## Quantify-core

### Merged MRs (highlights)
- (quantify-core!373) Fixes for the SI unit conversion.

## Requested discussions / Any other business

### Do we need a SpecPulse operation?
Fokko introduces a discussion point to be discussed this week. There are plans to include a spec pulse operation to Quantify, but he feels treating it as an operation is redundant and should be treated as a pulse instead.

### Edgar: Do we need to release a patch version for core (or: we probably need .. etc)? 
**Intro**: With quantify-core!373 merged and quantify-core!375 merged soon, we have fixed the quantify-core#327 Instrument Monitor init issue occuring for (Qblox) hardware with None values in instrument params  
**Outcome**: decision on patch release

### Extra discussion

## Pending topics (for next DMs)

### External MR (No follow up yet since 2022-08-11)
- Looks like Kelvin needs to review the MR on the zhinst backend. (quantify-scheduler!399)

### Public API (No follow up yet since 2022-08-4) [Owner: @rsokolewicz (guidelines, listing)]
Also see https://quantify-hq.slack.com/archives/C02DE4ZENNQ/p1659630403947179?thread_ts=1659541477.414369&cid=C02DE4ZENNQ

We need to discuss about plans for making formal the public APIs so that we do not expose everything within Quantify as a public API. This is so that any internal implementations would not break a dependent package. (quantify-scheduler#313)
- What is public (and thus breaking, in need of using deprecation scheme upon change), what is private
- Make whole modules private?

**Decision**:
- Whatever user needs is public.
- Guideline: "private, unless..."
- Process: minor changes incorporated to actual work.

### Include new checkboxes on MR? :white_check_mark: (see quantify-core!374 and quantify-scheduler!462)
- Changed functionality: public API so should we deprecate? => checkbox: n/a, done
- New functionality: should it be private? => checkbox: n/a, done
- Should be tested on hardware? => checkbox: n/a, done

**Decision**:
- Everyone is welcome to improve template by sending an MR, but probably this will be done by maintainers.
- "Manual test" checkbox is needed.

### Line lengths (No follow up yet since 2022-08-4) [Owner: @damazdejong]
Requested by Damaz - A proposal to improve the way we work with Quantify styles.

Damaz: Codacy is complaining when Black fails to reformat a string to 88 chars.
Zhihao: Docstrings are not formatted at all.
**Decision**: Move the discussion online.

### Intermediate representation (No follow up yet since 2022-08-4) [Owner: @gtaifu]
Xiang: we are interested in discussion on intermediate representation, especially in the context of Quingo compiler (https://dl.acm.org/doi/10.1145/3483528).
**Decision**: Xiang will make slides about Quingo and share them in Slack, later we will schedule a slot for presentation.

