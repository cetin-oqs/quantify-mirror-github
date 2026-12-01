# Review criteria

Each criterion is a question answered on the diff, paired with a check: something the reviewer
does. Criteria with a trigger apply only when the diff matches it; say "n/a" otherwise. Add new
ones at the end in the same shape, deliberately and before the review that uses them.

quantify-specific rules and CI facts that these refer to are in `REVIEW.md`.

## C1. Matches its claim

The diff does what the issues referenced in the MR description and the description itself say:
nothing missing, nothing different, nothing extra.

**Check:** list the claims from those issues and the description. For each,
point to the diff that satisfies it. Flag a claim with nothing in the diff, a requirement
implemented differently from the issue, and any change not traceable to a claim (drive-by
refactors included). A formatter pass is not scope.

## C2. Public API and callers

Changed public names keep their signature, return type and behaviour unless the break is
intended, marked and deprecated first.

**Check:** diff public signatures and return values (anything importable without a leading
underscore). Grep the changed names in `quantify/`, `tests/` and `docs/source/`, and confirm
each caller still works. A removal or rename goes through `quantify.utilities.deprecation.
deprecated` (or a `FutureWarning`) first, unless the MR says why not; a real break needs `!` in
the title. Confirm new public names are exported where their siblings are.

## C3. Tests that test

New or changed behaviour is covered by tests that fail when it breaks, including the issue's
edge cases, and the tests are deterministic.

**Check:**
- For each new test, name the assertion that would fail if the behaviour regressed. Flag tests
  that mostly assert on mocks or only check that the call ran.
- For a bug fix, run the new test against the pre-change code; it must fail there.
- Compare the issue's stated cases and edge cases with the tests; list the missing ones.
- Look for unseeded randomness, wall-clock time, ordering and shared state; run the new tests
  twice.

## C4. Failures and state

Errors are neither swallowed nor mistaken for success, and a failed call leaves inputs and
shared state as they were.

**Trigger:** the diff adds or changes `try`/`except`, mutates an input or shared object, opens
resources, or returns partial results.

**Check:** for each `except`, name the input that reaches it and what the caller then sees;
broad or silent catches fail. For each mutation of an input (a schedule, a dataset, a device
element), name what is left behind if a later line raises, and whether the caller expects the
input to be modified at all. Confirm files and handles are released on the failure path.

## C5. Hardware-agnostic core, units and defaults

Vendor-specific code stays in the places meant for it (see `REVIEW.md`); physical quantities
have stated units in SI; defaults are sensible and consistent with siblings.

**Check:** grep the lines the diff adds outside those places for vendor names,
instrument-specific constants and backend imports; each is a finding. Existing vendor code the
diff does not touch is not a finding. Grep for numeric literals with a physical
meaning and confirm the unit is documented and SI (seconds, hertz, volts), converted once at a
clear boundary. Compare each new default with the same argument in related functions. Check that
invalid argument combinations are rejected early with a clear message.

## C6. Docstrings and comments are accurate, necessary and short

Docstrings are true and in NumPy format; comments say what the code cannot; nothing is said
twice.

**Check:**
- Reread each new or changed docstring and comment against the code. A claim the code does not
  support, or a reference to something that no longer exists, fails.
- Types belong in hints, not repeated in the docstring.
- Delete each comment in your head: if the code is just as clear, flag it.
- Flag docstrings much longer than the function warrants or that narrate design history.
- For each "it", "this fix" or "the old way", a reader who was not in the session must be able
  to name the referent.
- For each workaround that exists because of some behaviour or bug, confirm the behaviour still
  exists; if not, the workaround goes.

## C7. Written once, simplest shape

A rule or constant lives in one place, nothing duplicates an existing helper, and no structure
does work that less code could do.

**Check:** grep each literal and count look-alike bodies; two is the limit. Search
`quantify/helpers/` and `quantify/utilities/` for an existing helper before accepting a new one.
For each new cache, flag or fallback, name the input that makes it fire or differ from the
source of truth; if none, it goes. For each new abstraction, sketch the flatter version; if it
is shorter and loses nothing the diff uses, flag it.

## C8. Dispatch and ambiguity logic

A mechanism that routes between several kinds of input (union types, `isinstance` branches,
string matching, a primary/fallback pair, dataset v1 vs v2) routes every kind correctly.

**Trigger:** the diff changes such a mechanism.

**Check:** list every input category the mechanism must distinguish. Run one example of each
against the code and state which were and were not run. The reported case working is not
enough.

## C9. Shown working

The MR description shows the change working.

**Check:** the description has a short usage snippet that matches the API in the diff. A bug
fix or behaviour change has a before/after on the same input (output, plot or schedule). A pure
refactor needs a note that behaviour is unchanged and how that was checked.

## C10. Conditional checks

Run only the ones whose trigger matches; keep findings brief.

- **Serialization.** Trigger: changes to classes that are serialized (JSON/YAML, dataset
  attributes, `to_json`/`from_json`). Check: data written by the previous release still loads,
  or the break is stated.
- **Performance.** Trigger: changes in compilation, schedule construction or loops over
  operations. Check: no new per-operation work that grows quadratically; flag anything that
  rebuilds or deep-copies a schedule inside a loop.
- **Security.** Trigger: shell execution, deserialization of untrusted input, file paths from
  input, CI changes. Check: no hardcoded tokens, no `eval`/unsafe `pickle` on user data, no
  shell strings built from input.
