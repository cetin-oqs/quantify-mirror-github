# Custom Operations

This page is a quick reference for custom-operations patterns.
Use it when you already know the feature and want the shortest path to implementation.

For a guided, step-by-step tutorial with design rationale, use
{doc}`/tutorials/Tutorial_8._Custom_Operations`.

Custom operations let you change how an operation is implemented at pulse level
while keeping the schedule-level API stable.

In practice, this means you can:

- switch between implementations of existing operations ({class}`~quantify.operations.gate_library.Reset`, {class}`~quantify.operations.gate_library.Rxy`, {class}`~quantify.operations.gate_library.Measure`);
- customize one implementation without copying full device-element code;
- add a new operation key only when behavior is truly different (for example `Rxy_12`).

Recommended mapping:

- if behavior is unchanged and only implementation differs: use selectors (`default_*`);
- if behavior is still the same operation but needs custom pulse/acquisition details: keep the gate-level key and customize the selected submodule;
- if behavior is a genuinely new operation: add a new operation key.

Why this API exists:

- avoid duplicating device-element code;
- isolated changes to device-specific behavior;
- extensibility for new hardware platforms or measurement approaches.
