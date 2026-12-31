# Changelog

## Release v26.53.0 (2026-12-30)

### 🚀 Features

- Support dataset v2 in CosineAnalysis ([!314](https://gitlab.com/quantify-os/quantify/-/merge_requests/314))
- Support dataset v2 in TimeOfFlightAnalysis ([!312](https://gitlab.com/quantify-os/quantify/-/merge_requests/312))
- Support dataset v2 in ReadoutCalibrationAnalysis ([!313](https://gitlab.com/quantify-os/quantify/-/merge_requests/313))
- Add channels_of_device_element for dataset v2 ([!315](https://gitlab.com/quantify-os/quantify/-/merge_requests/315))
- Support dataset v2 in OptimizationAnalysis ([!318](https://gitlab.com/quantify-os/quantify/-/merge_requests/318))
- Support dataset v2 in InterpolationAnalysis2D ([!319](https://gitlab.com/quantify-os/quantify/-/merge_requests/319))
- Show live data of dataset v2 in Plotmon ([!320](https://gitlab.com/quantify-os/quantify/-/merge_requests/320))

### 🐛 Bug fixes

- Keep the plot info for a rerun of the same setpoints ([!322](https://gitlab.com/quantify-os/quantify/-/merge_requests/322))
- Update heatmaps in later loops and send each write once ([!325](https://gitlab.com/quantify-os/quantify/-/merge_requests/325))

### 📚 Documentation

- Fix wrong statements about CI, releases and contributing ([!323](https://gitlab.com/quantify-os/quantify/-/merge_requests/323))
- Describe the dataset v2 format ([!321](https://gitlab.com/quantify-os/quantify/-/merge_requests/321))

### 🔧 Other

- Cap linkify-it-py below 3 and fix type hints for numpy 2.6 ([!324](https://gitlab.com/quantify-os/quantify/-/merge_requests/324))

## Release v26.51.0 (2026-12-18)

### 🚀 Features

- Support dataset v2 in FluxSpectroscopy analysis ([!298](https://gitlab.com/quantify-os/quantify/-/merge_requests/298))
- Add optional smoothening to chirp waveform using WURST envelope ([!311](https://gitlab.com/quantify-os/quantify/-/merge_requests/311))
- Save temperatures in a dataset ([!305](https://gitlab.com/quantify-os/quantify/-/merge_requests/305))
- Add function to request the first TUID following another TUID ([!300](https://gitlab.com/quantify-os/quantify/-/merge_requests/300))

### 🐛 Bug fixes

- Unwrap bound plain functions in OperationCompilationConfig.factory_func ([!309](https://gitlab.com/quantify-os/quantify/-/merge_requests/309))
- Hide progress bars in batched adaptive runs unless verbose_batched is set ([!307](https://gitlab.com/quantify-os/quantify/-/merge_requests/307))

### 📚 Documentation

- Update AUTHORS.md file ([!316](https://gitlab.com/quantify-os/quantify/-/merge_requests/316))

### 🔧 Other

- Remove SessionManager ([!308](https://gitlab.com/quantify-os/quantify/-/merge_requests/308))

## Release v26.50.0 (2026-12-10)

### 🚀 Features

- Add support if dataset v2 in single qubit timedomain analysis classes ([!295](https://gitlab.com/quantify-os/quantify/-/merge_requests/295))
- Support dataset v2 in ResonatorSpectroscopyAnalysis and QubitSpectroscopyAnalysis ([!297](https://gitlab.com/quantify-os/quantify/-/merge_requests/297))

### 🐛 Bug fixes

- Don't warn when dropping a zero phase from square pulses ([!303](https://gitlab.com/quantify-os/quantify/-/merge_requests/303))
- Log non-Qblox hardware description entries at debug level ([!304](https://gitlab.com/quantify-os/quantify/-/merge_requests/304))
- Prevent double math delimiter when wrapping axis labels ([!306](https://gitlab.com/quantify-os/quantify/-/merge_requests/306))

## Release v26.49.0 (2026-12-04)

### 🚀 Features

- Active Reset Implementation ([!213](https://gitlab.com/quantify-os/quantify/-/merge_requests/213))
- Support dataset v2 in BasicAnalysis, Basic2DAnalysis and to_gridded_dataset ([!284](https://gitlab.com/quantify-os/quantify/-/merge_requests/284))

### 🐛 Bug fixes

- Stop *IDN? warnings from software instruments with qcodes 0.62 ([!296](https://gitlab.com/quantify-os/quantify/-/merge_requests/296))

### 📚 Documentation

- Update AUTHORS.md file ([!301](https://gitlab.com/quantify-os/quantify/-/merge_requests/301))

### 🔧 Other

- Add Claude skill similar to SCQT for first round review ([!289](https://gitlab.com/quantify-os/quantify/-/merge_requests/289))

## Release v26.48.0 (2026-11-27)

### 🚀 Features

- Add navigation arrows to experiment browser preview ([!278](https://gitlab.com/quantify-os/quantify/-/merge_requests/278))
- Record the device element of each acquisition channel ([!290](https://gitlab.com/quantify-os/quantify/-/merge_requests/290))

### 📚 Documentation

- Update AUTHORS.md file ([!293](https://gitlab.com/quantify-os/quantify/-/merge_requests/293))

### 🔧 Other

- Speed up deepcopy of numeric lists in operation configs ([!274](https://gitlab.com/quantify-os/quantify/-/merge_requests/274))
- Add dataset v2 examples of the test data pool ([!291](https://gitlab.com/quantify-os/quantify/-/merge_requests/291))
- Reduce deepcopy depth when extracting a parameter from snapshot ([!292](https://gitlab.com/quantify-os/quantify/-/merge_requests/292))

## Release v26.47.0 (2026-11-19)

### 🚀 Features

- Mark a dataset v2 with the attribute dataset_v2 ([!285](https://gitlab.com/quantify-os/quantify/-/merge_requests/285))
- Let QbloxSchedulerInstrumentCoordinatorComponent reuse existing cluster instruments ([!253](https://gitlab.com/quantify-os/quantify/-/merge_requests/253))
- Fill dataset v2 during runs ([!271](https://gitlab.com/quantify-os/quantify/-/merge_requests/271))

### 🐛 Bug fixes

- Fixed Juice Measurement Control memory leak of influxdb writers ([!279](https://gitlab.com/quantify-os/quantify/-/merge_requests/279))
- Same dataset v2 shape for iterative and batched runs ([!286](https://gitlab.com/quantify-os/quantify/-/merge_requests/286))
- Stop the command bridge before its sockets close at exit ([!287](https://gitlab.com/quantify-os/quantify/-/merge_requests/287))

### 🔧 Other

- Make the coverage target of the pytest-linux job a variable ([!264](https://gitlab.com/quantify-os/quantify/-/merge_requests/264))

## Release v26.46.0 (2026-11-11)

### 🚀 Features

- Add dataset v2 skeleton helpers ([!266](https://gitlab.com/quantify-os/quantify/-/merge_requests/266))
- Dropdown to select between system data dirs ([!268](https://gitlab.com/quantify-os/quantify/-/merge_requests/268))
- Configurable figure glob patterns for experiment browser preview ([!276](https://gitlab.com/quantify-os/quantify/-/merge_requests/276))
- Align backend with qbs 1.0.1 ([!270](https://gitlab.com/quantify-os/quantify/-/merge_requests/270))

### 🐛 Bug fixes

- Keep dashboard update loop alive on bad bus messages ([!275](https://gitlab.com/quantify-os/quantify/-/merge_requests/275))
- Reduce monitor cost and keep its threads running after errors ([!280](https://gitlab.com/quantify-os/quantify/-/merge_requests/280))

### 📚 Documentation

- Add missing contributor to AUTHORS.md ([!282](https://gitlab.com/quantify-os/quantify/-/merge_requests/282))

### 🔧 Other

- Send autoscale tick updates only when scale changes ([!277](https://gitlab.com/quantify-os/quantify/-/merge_requests/277))
- Update qcodes to 0.62 ([!281](https://gitlab.com/quantify-os/quantify/-/merge_requests/281))

## Release v26.43.0 (2026-10-23)

### 🚀 Features

- Allow saving figures and fit results in separate thread ([!257](https://gitlab.com/quantify-os/quantify/-/merge_requests/257))
- Add return_dataset_v2 option to run and run_adaptive ([!263](https://gitlab.com/quantify-os/quantify/-/merge_requests/263))
- Wrap long axis/colorbar labels in set_xlabel/set_ylabel/set_zlabel/set_cbarlabel ([!265](https://gitlab.com/quantify-os/quantify/-/merge_requests/265))
- Add optional model field to HardwareDescription, widen Qblox hardware_description union ([!260](https://gitlab.com/quantify-os/quantify/-/merge_requests/260))
- Enhance adaptive measurement handling and visualization ([!262](https://gitlab.com/quantify-os/quantify/-/merge_requests/262))
- Let the ScheduleGettable take static settings from the compiler ([!269](https://gitlab.com/quantify-os/quantify/-/merge_requests/269))

### 📚 Documentation

- Add missing contributors to AUTHORS.md ([!272](https://gitlab.com/quantify-os/quantify/-/merge_requests/272))

### 🔧 Other

- Add convenience functions to extract snapshot and parameters through `BaseAnalysis` ([!267](https://gitlab.com/quantify-os/quantify/-/merge_requests/267))

## Release v26.39.0 (2026-09-23)

### 🚀 Features

- Make ALAP place a schedule's unaccounted idle time ([!245](https://gitlab.com/quantify-os/quantify/-/merge_requests/245))
- Add QRC compatibility workarounds ([!256](https://gitlab.com/quantify-os/quantify/-/merge_requests/256))

### 🐛 Bug fixes

- Recompute start times instead of reusing ones from an earlier run ([!244](https://gitlab.com/quantify-os/quantify/-/merge_requests/244))
- Draw circuit diagrams with the schedule's scheduling strategy ([!247](https://gitlab.com/quantify-os/quantify/-/merge_requests/247))

### 📚 Documentation

- Describe the ASAP and ALAP scheduling strategies ([!246](https://gitlab.com/quantify-os/quantify/-/merge_requests/246))
- Fix ruff errors and broken cells in tutorial 5 ([!258](https://gitlab.com/quantify-os/quantify/-/merge_requests/258))

### 🔧 Other

- Cover ALAP anchoring and update backend docs ([!243](https://gitlab.com/quantify-os/quantify/-/merge_requests/243))

## Release v26.36.1 (2026-09-04)

### 🐛 Bug fixes

- Pin to 1.0.0b6 until quantify supports b7 breaking changes ([!254](https://gitlab.com/quantify-os/quantify/-/merge_requests/254))

## Release v26.36.0 (2026-09-02)

### 🚀 Features

- Expose the hardware agent and its clusters on the IC component ([!231](https://gitlab.com/quantify-os/quantify/-/merge_requests/231))
- Add format_complex_value_string for magnitude/phase and I/Q display ([!238](https://gitlab.com/quantify-os/quantify/-/merge_requests/238))
- Update the `ScheduleGettable` with extra argument for DC signal ([!176](https://gitlab.com/quantify-os/quantify/-/merge_requests/176))
- Add per-experiment metadata tagging ([!249](https://gitlab.com/quantify-os/quantify/-/merge_requests/249))

### 🐛 Bug fixes

- 2D heatmap crashes render ([!237](https://gitlab.com/quantify-os/quantify/-/merge_requests/237))
- Acquisition delay is not properly counted in ALAP scheduling strategy ([!232](https://gitlab.com/quantify-os/quantify/-/merge_requests/232))
- Copy template_variables before mutating in Plot Monitor dashboard ([!240](https://gitlab.com/quantify-os/quantify/-/merge_requests/240))
- Optimize heatmap lookup, updates, and re-renders ([!241](https://gitlab.com/quantify-os/quantify/-/merge_requests/241))
- Recognize SquarePulse in the automatic AWG-offset compilation pass ([!242](https://gitlab.com/quantify-os/quantify/-/merge_requests/242))
- Allow float (0.5 dB) attenuation steps for QRC modules ([!248](https://gitlab.com/quantify-os/quantify/-/merge_requests/248))
- Name the schedulables in a circular-reference error ([!250](https://gitlab.com/quantify-os/quantify/-/merge_requests/250))

### 📚 Documentation

- Fix default sigma in DRAGPulse/GaussPulse docstrings ([!251](https://gitlab.com/quantify-os/quantify/-/merge_requests/251))

## Release v26.34.0 (2026-08-18)

### 🚀 Features

- Analysis: add a `dry_run` option to `BaseAnalysis` to skip disk writes. ([!228](https://gitlab.com/quantify-os/quantify/-/merge_requests/228))
- Measurement control: link quantify TUIDs to the active juice run ID via an influxdb event. ([!223](https://gitlab.com/quantify-os/quantify/-/merge_requests/223))

### 🐛 Bug fixes

- Qblox scheduler backend: skip closing the qblox-scheduler `QuantumDevice` since it is not a qcodes instrument. ([!235](https://gitlab.com/quantify-os/quantify/-/merge_requests/235))
- Instrument monitor/Plotmon: update juice extension tab names. ([!233](https://gitlab.com/quantify-os/quantify/-/merge_requests/233), closes [#197](https://gitlab.com/quantify-os/quantify/-/issues/197))
- Qblox scheduler backend: keep the hardware agent cached when only compile settings change. ([!230](https://gitlab.com/quantify-os/quantify/-/merge_requests/230))
- Qblox scheduler backend: include the offending operation in the multi-pulse compile `ValueError`. ([!229](https://gitlab.com/quantify-os/quantify/-/merge_requests/229))
- Qblox scheduler backend: compile multiplexed operations via subschedules. ([!220](https://gitlab.com/quantify-os/quantify/-/merge_requests/220), closes [#191](https://gitlab.com/quantify-os/quantify/-/issues/191))

### 📚 Documentation

- Tutorials: clarify the required structure of the adaptive function in adaptive measurements. ([!234](https://gitlab.com/quantify-os/quantify/-/merge_requests/234))
- ScheduleGettable: document the extra argument for DC signal handling. ([!190](https://gitlab.com/quantify-os/quantify/-/merge_requests/190))
- Hardware backends: define backend API requirements for hardware providers. ([!171](https://gitlab.com/quantify-os/quantify/-/merge_requests/171))

### 🔧 Other

- Code style: upgrade ruff to 0.16.2. ([!226](https://gitlab.com/quantify-os/quantify/-/merge_requests/226))

## Release v26.31.0 (2026-07-27)

### 🚀 Features

- Measurement control: support batched mode and multi-gettable returns in `run_adaptive`. ([!207](https://gitlab.com/quantify-os/quantify/-/merge_requests/207))

### 🐛 Bug fixes

- Qblox scheduler backend: propagate instrument coordinator timeout to `HardwareAgent`. ([!217](https://gitlab.com/quantify-os/quantify/-/merge_requests/217))
- Qblox scheduler backend: close stale hardware agent instruments on replacement. ([!218](https://gitlab.com/quantify-os/quantify/-/merge_requests/218))
- Qblox scheduler backend: support multiple clusters; misc fixes. ([!215](https://gitlab.com/quantify-os/quantify/-/merge_requests/215))
- Measurement control: quiet plotmon cache budget logs. ([!219](https://gitlab.com/quantify-os/quantify/-/merge_requests/219))

### 📚 Documentation

- Qblox scheduler backend: update backend reference documentation to match the current implementation. ([!209](https://gitlab.com/quantify-os/quantify/-/merge_requests/209))
- Contributing: require Conventional Commit merge request titles. ([!224](https://gitlab.com/quantify-os/quantify/-/merge_requests/224))

## Release v26.28.0 (2026-07-10)

### 🐛 Bug fixes

- Plotmon: bound juice cache snapshot size. ([!210](https://gitlab.com/quantify-os/quantify/-/merge_requests/210), closes [#178](https://gitlab.com/quantify-os/quantify/-/issues/178))

### 🔧 Other

- Packaging: update qcodes to `>=0.56.0,<0.57.0` and migrate imports to the current qcodes module layout. ([!214](https://gitlab.com/quantify-os/quantify/-/merge_requests/214), closes [#136](https://gitlab.com/quantify-os/quantify/-/issues/136))
- Code style: modernize the codebase for Python 3.11 (ruff target py311, stdlib StrEnum). ([!212](https://gitlab.com/quantify-os/quantify/-/merge_requests/212))
- Packaging: drop support for Python 3.10; Python 3.11 or newer is now required. ([!211](https://gitlab.com/quantify-os/quantify/-/merge_requests/211))

## Release v26.27.0 (2026-07-03)

### 🚀 Features

- Qblox scheduler backend: new `quantify/backends/qblox_scheduler/` module with hardware types, backend logic, IC component, and tests. ([!161](https://gitlab.com/quantify-os/quantify/-/merge_requests/161))
- Qblox scheduler backend: support control-flow operations (`LoopOperation`). ([!206](https://gitlab.com/quantify-os/quantify/-/merge_requests/206))
- Instrument monitor: add "favorite parameters" support; mark parameters with a star to pin them to a Favorites group at the top of the current-state table, with a "favorites only" toggle. Favorites persist across restarts. ([!201](https://gitlab.com/quantify-os/quantify/-/merge_requests/201), closes [#165](https://gitlab.com/quantify-os/quantify/-/issues/165))

### 🐛 Bug fixes

- Plotmon: fix plots having an additional line from end to start caused by historical plot data. ([!184](https://gitlab.com/quantify-os/quantify/-/merge_requests/184), closes [#126](https://gitlab.com/quantify-os/quantify/-/issues/126))
- Data handling: check dataset suitability before attempting fast 2-D reshape. ([!202](https://gitlab.com/quantify-os/quantify/-/merge_requests/202), closes [#177](https://gitlab.com/quantify-os/quantify/-/issues/177))
- Packaging: depend on qblox-scheduler `>= 1.0.0b5` from PyPI instead of a direct git URL, fixing PyPI uploads. ([!208](https://gitlab.com/quantify-os/quantify/-/merge_requests/208))

### 📚 Documentation

- Juice docs: correct MeasurementControl import path. ([!197](https://gitlab.com/quantify-os/quantify/-/merge_requests/197))

### 🔧 Other

- Typing: resolve pyright issues across the codebase. ([!205](https://gitlab.com/quantify-os/quantify/-/merge_requests/205))

## Release v26.24.0 (2026-06-09)

### 🚀 Features

- Measurement control: add warning and debug logging to notify users when dataset coordinates are dropped or changed. ([!189](https://gitlab.com/quantify-os/quantify/-/merge_requests/189))
- Plot monitor: add unit-aware axis scaling with SI-prefix formatting on plot monitor axes. ([!172](https://gitlab.com/quantify-os/quantify/-/merge_requests/172), closes [#118](https://gitlab.com/quantify-os/quantify/-/issues/118))

### 📚 Documentation

- Hardware backends: add a "validating and testing a new backend" section to the reference guide. ([!191](https://gitlab.com/quantify-os/quantify/-/merge_requests/191))
- Tutorials: add a `BinMode.APPEND` section to Tutorial 5 (ScheduleGettable). ([!187](https://gitlab.com/quantify-os/quantify/-/merge_requests/187), closes [#162](https://gitlab.com/quantify-os/quantify/-/issues/162))

### 🔧 Other

- Data handling: avoid a double call to `np.unique` in `to_gridded` calculations. ([!188](https://gitlab.com/quantify-os/quantify/-/merge_requests/188))
- Data handling: improve performance of `to_gridded_dataset`. ([!182](https://gitlab.com/quantify-os/quantify/-/merge_requests/182))

## Release v26.20.0 (2026-05-15)

### 🐛 Bug Fixes and Closed Issues

- Visualization: replace deprecated `newshape` kwarg in `np.reshape` to fix compatibility with numpy ≥ 2.4. ([!186](https://gitlab.com/quantify-os/quantify/-/merge_requests/186), closes [#171](https://gitlab.com/quantify-os/quantify/-/issues/171))
- Visualization: fix `circuit_diagram` text clipping and label overflow when setting x-axis limits. ([!185](https://gitlab.com/quantify-os/quantify/-/merge_requests/185), closes [#158](https://gitlab.com/quantify-os/quantify/-/issues/158))

### 📚 Documentation

- Juice: restructure how-to guides into a unified `howto/juice/` section with expanded UI tools explanation. ([!180](https://gitlab.com/quantify-os/quantify/-/merge_requests/180))

## Release v26.19.0 (2026-05-07)
### 🚀 Features

- Migrate the Juice file browser extension into Quantify. ([!178](https://gitlab.com/quantify-os/quantify/-/merge_requests/178))
- Migrate the Juice plot monitor extension into Quantify. ([!175](https://gitlab.com/quantify-os/quantify/-/merge_requests/175))
- Migrate the Juice instrument monitor extension into Quantify. ([!177](https://gitlab.com/quantify-os/quantify/-/merge_requests/177))

### 📚 Documentation

- Remove documentation references to Juice run IDs. ([!179](https://gitlab.com/quantify-os/quantify/-/merge_requests/179))

## Release v26.18.0 (2026-04-28)

### 🐛 Bug Fixes and Closed Issues

- Instrument Monitor: skip closed instruments during discovery to avoid snapshot errors. ([!168](https://gitlab.com/quantify-os/quantify/-/merge_requests/168), closes [#164](https://gitlab.com/quantify-os/quantify/-/issues/164))
- Experiment helpers: set parameter metadata after setting value to ensure consistent state. ([!167](https://gitlab.com/quantify-os/quantify/-/merge_requests/167))
- Visualization: fix Pyright-reported import issues across Instrument Monitor and PlotMon components. ([!169](https://gitlab.com/quantify-os/quantify/-/merge_requests/169))

## Release v26.17.0 (2026-04-20)

### 🚀 Features

- Instrument coordinator: add support for retrieving searchable parameters via aliases, including parameters defined as class properties. ([!164](https://gitlab.com/quantify-os/quantify/-/merge_requests/164))
- Custom operations: introduce per-element selectors and factory classes for safe and flexible customization without changing the schedule API. ([!141](https://gitlab.com/quantify-os/quantify/-/merge_requests/141))

### 📚 Documentation

- Qblox-scheduler backend: expand reference page with a step-by-step explanation of how `build_timeable_schedule()` converts a Quantify schedule. ([!162](https://gitlab.com/quantify-os/quantify/-/merge_requests/162))
- Add a Juce app button linking to Quantify documentation when Quantify is installed. ([!163](https://gitlab.com/quantify-os/quantify/-/merge_requests/163))
- Migrate device and instrument Juce extension documentation. ([!165](https://gitlab.com/quantify-os/quantify/-/merge_requests/165))

### 🔧 Other

- Tests: improve test coverage for compilation paths. ([!158](https://gitlab.com/quantify-os/quantify/-/merge_requests/158))

## Release v26.13.0 (2026-03-27)

### 🚀 Features

- Compilation: propagate quantify-scheduler 0.28.0 features in compilation and operation flows. ([!159](https://gitlab.com/quantify-os/quantify/-/merge_requests/159), closes [#157](https://gitlab.com/quantify-os/quantify/-/issues/157))

### 📚 Documentation

- Qblox-scheduler backend: add a dedicated backend reference page and include it in the reference guide. ([!160](https://gitlab.com/quantify-os/quantify/-/merge_requests/160))

### 🔧 Other

- Tests: add backend test coverage for circuit-to-device and related compilation paths. ([!159](https://gitlab.com/quantify-os/quantify/-/merge_requests/159))

## Release v26.11.0 (2026-03-13)

### 🐛 Bug Fixes and Closed Issues

- Data handling: fix `get_tuids_containing` ignoring milliseconds in `t_start`, causing valid experiments to be silently excluded. ([!154](https://gitlab.com/quantify-os/quantify/-/merge_requests/154), closes [#95](https://gitlab.com/quantify-os/quantify/-/issues/95))
- Operations: clarify `ReferenceMagnitude` and `rxy_drag_pulse` docstrings to accurately describe the amplitude/power reference level semantics. ([!153](https://gitlab.com/quantify-os/quantify/-/merge_requests/153))

### 🔧 Other

- Tests: add regression test for the `merge_rz_gates` compilation pass. ([!155](https://gitlab.com/quantify-os/quantify/-/merge_requests/155))

## Release v26.10.0 (2026-03-06)

### 🚀 Features

- Instrument Monitor: expose `set_value_handler` on `launch_instrument_monitor(...)` so inline UI edits can be routed through custom validation or write backends. ([!149](https://gitlab.com/quantify-os/quantify/-/merge_requests/149))
- Compilation: add `merge_rz_gates` pass to merge consecutive `Rz` gates targeting the same qubit before device compilation. ([!148](https://gitlab.com/quantify-os/quantify/-/merge_requests/148))

### 🐛 Bug Fixes and Closed Issues

- Graph serialization: improve `Graph` validation compatibility across NetworkX `links`/`edges` node-link formats.

### 📚 Documentation

- Instrument Monitor: document inline parameter editing, edit logs, and custom `set_value_handler` usage alongside the UI set-value flow added in v26.9.0. ([!149](https://gitlab.com/quantify-os/quantify/-/merge_requests/149))
- Installation: migrate the user installation guide from conda-based setup to `uv`, including pre-commit setup fixes. ([!151](https://gitlab.com/quantify-os/quantify/-/merge_requests/151), closes [#154](https://gitlab.com/quantify-os/quantify/-/issues/154))

## Release v26.9.0 (2026-02-27)

### 🚀 Features

- SI utilities: add `set_zlabel` for unit-aware formatting of Z axis in 3D plots. ([!144](https://gitlab.com/quantify-os/quantify/-/merge_requests/144))
- Instrument Monitor: add parameter set flow in the UI and fix multiple UI interaction issues. ([!143](https://gitlab.com/quantify-os/quantify/-/merge_requests/143))

### 🐛 Bug Fixes and Closed Issues

- Instrument Monitor: fix GC discovery crash when `isinstance` encounters uninspectable objects. ([!146](https://gitlab.com/quantify-os/quantify/-/merge_requests/146), closes [#149](https://gitlab.com/quantify-os/quantify/-/issues/149))
- Documentation plotting: fix Matplotlib backend handling in docs builds. ([!145](https://gitlab.com/quantify-os/quantify/-/merge_requests/145))
- [#146](https://gitlab.com/quantify-os/quantify/-/issues/146) `[unitaryDESIGN 2026] Quantify 101 Visual Explainer Pack`.
- [#139](https://gitlab.com/quantify-os/quantify/-/issues/139) `[unitaryDESIGN 2026] Documentation Chatbot UX`.
- [#138](https://gitlab.com/quantify-os/quantify/-/issues/138) `[unitaryDESIGN 2026] Quantify Website Homepage Redesign`.

### 📚 Documentation

- Binder/live notebooks: simplify Binder to a minimal repo2docker setup (`binder/requirements.txt`, `binder/runtime.txt`) and update the live-notebooks guide. ([!147](https://gitlab.com/quantify-os/quantify/-/merge_requests/147), closes [#150](https://gitlab.com/quantify-os/quantify/-/issues/150))

### 🔧 Other

- CI/CD: remove the `binder-smoke` CI job after Binder configuration simplification.

## Release v26.8.0 (2026-02-20)

### 🚀 Features

- BaseAnalysis: added support for `RAISE_ON_ANALYSIS_ERROR=1` to raise analysis-step exceptions instead of continuing with partial results. ([!135](https://gitlab.com/quantify-os/quantify/-/merge_requests/135))
- Data handling: added `QUANTIFY_DATADIR` environment variable support to override the default data directory. ([!137](https://gitlab.com/quantify-os/quantify/-/merge_requests/137))

### 🐛 Bug Fixes and Closed Issues

- Data handling: fixed `~` expansion in data directory paths (`QUANTIFY_DATADIR` and `set_datadir(...)`). ([!138](https://gitlab.com/quantify-os/quantify/-/merge_requests/138))
- QuantifyExperiment: set default `compression="none"` for `save_text`, allowing calls without an explicit compression argument. ([!134](https://gitlab.com/quantify-os/quantify/-/merge_requests/134))

### 🔧 Other

- CI/CD: updated release tag rules to accept one- or two-digit major/minor components for SemVer compatibility.

## Release v26.7.1 (2026-02-11)

### 🐛 Bug Fixes and Closed Issues

- Instrument Monitor: fixed JSON serialization for snapshot payloads containing non-JSON values (for example NumPy arrays in Pydantic models), preventing publisher thread crashes.

## Release v26.7.0 (2026-02-10)

### ⚠️ Breaking changes

- Switched from **SemVer** to **[CalVer](https://calver.org/)** with the format `vYY.WW.MICRO` (for example, v26.5.0). ([!133](https://gitlab.com/quantify-os/quantify/-/merge_requests/133))

## Release v1.0.0 (2026-02-10)

### ⚠️ Breaking changes

- Starting after v1.0.0, releases use **CalVer** with the format `vYY.WW.MICRO`.

### ⚠️ Breaking changes

- Removed the legacy PyQt plot monitor modules and tests; use the new Instrument Monitor and Plotmon instead.([!130](https://gitlab.com/quantify-os/quantify/-/merge_requests/130))

### 📚 Documentation

- Added/standardized the tutorials: Running an Experiment, Schedules and Pulses, Compiling to Hardware, Operations and Qubits, Acquisitions, Building custom analyses (data analysis framework), Adaptive Measurements. ([!130](https://gitlab.com/quantify-os/quantify/-/merge_requests/130))
- Moved MeasurementControl notebooks into the User guide’s Advanced concepts section and renamed them to remove “Tutorial” from filenames and headings. ([!130](https://gitlab.com/quantify-os/quantify/-/merge_requests/130))
- Added live notebook execution for tutorials using [Binder](https://mybinder.org/v2/gl/quantify-os%2Fquantify/main?urlpath=lab/tree/docs/source/tutorials). ([!130](https://gitlab.com/quantify-os/quantify/-/merge_requests/130))
- Expanded developer guide sections (including profiling) and fixed many documentation-build warnings. ([!125](https://gitlab.com/quantify-os/quantify/-/merge_requests/125))

### 🔧 Other

- Allow compression in saving metadata and text via `QuantifyExperiment` ([!119](https://gitlab.com/quantify-os/quantify/-/merge_requests/119)).
- Warn on Python 3.10 deprecation ahead of the 2026-04-01 support drop. ([!123](https://gitlab.com/quantify-os/quantify/-/merge_requests/123))
- Remove `needs` from gitlab job templates of pre-commit/pyright/docs ([!122](https://gitlab.com/quantify-os/quantify/-/merge_requests/122))

## Release v0.0.9 (2025-12-04)

### 🐛 Bug Fixes and Closed Issues

- Compilation: Removed erroneous instance check from graph compilation ([!110](https://gitlab.com/quantify-os/quantify/-/merge_requests/110)).

### 🔧 Other

- CI: Pin Python 3.14 to 3.14.0 to avoid CPython dataclasses regression in 3.14.1 ([python/cpython#142214](https://github.com/python/cpython/issues/142214), [!112](https://gitlab.com/quantify-os/quantify/-/merge_requests/112)).

## Release v0.0.8 (2025-11-28)

### 🔧 Other

- **Dependency Updates:** Updated package versions (pydantic, and others) to ensure compatibility with proprietary packages and resolve pip dependency resolution issues.
- **CI/CD:** Automated multi-version documentation build with version switcher dropdown. The docs site now hosts `dev` (latest from main) plus the last 3 stable release tags, with the newest marked as "(stable)". Simplified GitLab Pages redirects to always point to dev docs.

## Release v0.0.7 (2025-11-20)

🐛 Bug Fixes and Closed Issues

Plot Monitor (Plotmon): Fixed an issue where the live update mechanism could get stuck, ensuring plots refresh correctly during acquisition.

📚 Documentation

Updated all tutorials to use the new Plot Monitor (Plotmon) and removed references to the deprecated plotmon.

🔧 Other

Removed the dependency on quantify-scheduler by eliminating inline Q1ASM functionality.

CI/CD: Simplified the GitLab CI/CD configuration and added clear onboarding documentation for new developers.

## Release v1.0.0b8 (2025-11-13)

### 🐛 Bug Fixes and Closed Issues

- Instrument Monitor: prevent collapse in embedded hosts via Bokeh sizing.

### 📚 Documentation

- Add Migration Guide.
- Add Reference guide to index and expand Reference section.
- Fix version number in the navbar and use a local `switcher.json`.
- Add acquisition documentation from quantify-scheduler.
- General markdown cleanups.

### 🔧 Other

- CI/CD: refactor and harden pipelines; add Python 3.13 and 3.14; fix pyright and pre-commit; update ruff ignore rules; pin quantify-scheduler commit enabling Python 3.14.
- Docs CI: split MR docs preview from Pages deploy to avoid duplicate pipelines; enable Mermaid; build docs on Merge Requests.

## Release v1.0.0b7 (2025-10-31)

### 🚀 Features

- Added an option to display **previous experiments** via a dropdown menu, with support for saving and loading experiment state.
  ([!87](https://gitlab.com/quantify-os/quantify/-/merge_requests/87) by [@Kristian Gogora](https://gitlab.com/kikigogo9-OQS))

- **Pulse-Level Rabi Schedule** — Added support for multiple pulse amplitudes, making the pulse-level Rabi schedule consistent with the regular Rabi schedule.
  ([!91](https://gitlab.com/quantify-os/quantify/-/merge_requests/91) by [@Timo van Abswoude](https://gitlab.com/Timo_van_Abswoude))

---

### 🐛 Bug Fixes and Closed Issues

- **Plot Monitor**
  - Fixed lag and blinking graphs caused by constant re-rendering.
  - Fixed missing start date on page load for short experiments (less than one second).
  - Fixed first experiment not being plotted when switching configurations.
  - Fixed duplication in Bokeh server `io_loop` startup.
  - Fixed incorrect heatmap display.
  ([!87](https://gitlab.com/quantify-os/quantify/-/merge_requests/87) by [@Kristian Gogora](https://gitlab.com/kikigogo9-OQS))

---

### 🔧 Other

- **Align Units Notation with SCQT** — Updated physical-units notation to be compatible with `superconducting-qubit-tools` (SCQT), improving interoperability between Quantify and SCQT and avoiding unit-interpretation mismatches.
  ([!88](https://gitlab.com/quantify-os/quantify/-/merge_requests/88) by [@Olga Lebiga](https://gitlab.com/olga.lebiga) and [@Mahmut Cetin](https://gitlab.com/cetin-oqs))

## Release v1.0.0b4 (2025-10-23)

### 🚀 Features

- **Instrument Monitor - OrangeQS-Juice Extension Support:** Extended instrument monitor with support hooks for the OrangeQS-Juice extension package, enabling advanced visualization capabilities ([!81](https://gitlab.com/quantify-os/quantify/-/merge_requests/81)).
- **Measurement Client Documentation:** Added comprehensive documentation for measurement client, including usage examples and API reference ([!77](https://gitlab.com/quantify-os/quantify/-/merge_requests/77)).

### 🐛 Bug Fixes and Closed Issues

- **Packaging Fix:** Added `py.typed` marker file following PEP 561 for proper type checking support in downstream packages ([!78](https://gitlab.com/quantify-os/quantify/-/merge_requests/78), closes [#104](https://gitlab.com/quantify-os/quantify/-/issues/104)).
- **Missing Init Files:** Added missing `__init__.py` files in recently added plotmon modules to ensure proper package structure ([!82](https://gitlab.com/quantify-os/quantify/-/merge_requests/82), closes [#105](https://gitlab.com/quantify-os/quantify/-/issues/105)).
- **Dependency Pin:** Pinned `h5netcdf!=1.7.0` to avoid compatibility issues with data serialization ([!79](https://gitlab.com/quantify-os/quantify/-/merge_requests/79)).
- **Plotmon Migration:** Made migration to new plotmon seamless for measurement control users with backward-compatible API.

### 📚 Documentation

- **Instrument Monitor User Documentation:** Added comprehensive user-facing documentation covering introduction, quick start, configuration, streaming API, integration patterns, and technical architecture.
- **Scheduler Concepts:** Copied basic concepts documentation from quantify-scheduler to improve user onboarding ([!83](https://gitlab.com/quantify-os/quantify/-/merge_requests/83), closes [#103](https://gitlab.com/quantify-os/quantify/-/issues/103)).

### 🔧 Other

- **Instrument Monitor Refactoring:** Migrated `InstrumentMonitorStreamHandle` to a Pydantic model with improved type safety and validation ([!81](https://gitlab.com/quantify-os/quantify/-/merge_requests/81)).
- **Testing Infrastructure:** Added comprehensive test scaffolding for all instrument monitor modules ([!81](https://gitlab.com/quantify-os/quantify/-/merge_requests/81)).
- **CI Improvements:** Added `libatomic1` to CI image for improved build support across platforms ([!80](https://gitlab.com/quantify-os/quantify/-/merge_requests/80)).

## Release v1.0.0b3 (2025-10-21)

### 🚀 Features

#### Instrument Monitor - Live QCoDeS Instruments/Parameters Tracking

Introduced **Instrument Monitor**, a lightweight Bokeh-based dashboard for live monitoring of QCoDeS instruments and parameters:

- **Automatic Discovery:** Discovers QCoDeS instruments from Station.default, instrument subclasses, or garbage collection fallback
- **Low-Latency Streaming:** Short snapshot warmup (5 passes) followed by efficient streaming via QCoDeS global parameter callbacks
- **Responsive UI:** Gated updates during user interactions (typing/scrolling) to maintain smooth performance
- **Dual View Modes:**
  - **Current State Table:** Filterable, sortable table of all parameter values with real-time updates
  - **Hierarchy Explorer:** Tree view showing instrument structure and nested submodules
- **Resource Monitoring:** Built-in panel tracking CPU, memory, and thread usage
- **Thread-Safe Architecture:** Immutable Pydantic models (`Reading`, `ChangeEvent`) for safe concurrent access
- **Extensibility Hooks:** Support for external streaming consumers via `InstrumentMonitorStreamHandle`
- **Non-Blocking API:** Background server with `MonitorHandle` for start/stop/wait control

**Technical Implementation:**

- Separation of concerns: discovery, state management, polling, and UI are fully decoupled
- `StateStore` with change detection and bounded ring buffer for recent events
- Batch-drained event queue to prevent unbounded memory growth
- Hash-based Bokeh ColumnDataSource updates to minimize DOM churn
- Configurable ingestion parameters (warmup passes, intervals, batch limits)

#### Plotmon - Real-Time Experiment Visualization

Introduced **Plotmon**, a comprehensive live data visualization tool for quantum experiments. Plotmon enables real-time monitoring of experimental results directly in the browser with the following capabilities:

- **Live Monitoring:** Instant visualization of experiment progress and results as data is collected
- **Multi-Experiment Management:** Quick switching between ongoing and completed experiments via an interactive data table
- **Flexible Plot Types:** Support for 1D line plots, 2D heatmaps, and multi-line overlays
- **Customizable Layouts:** Row-based graph arrangement with shared axis ranges for easy comparison
- **ZeroMQ Integration:** Standalone server mode for remote monitoring and integration with multiple data providers
- **Measurement Control Integration:** Seamless launch via `MeasurementControl(plotmon=True)` for instant setup
- **Modern UI:** Bokeh-based dashboard with responsive design, styled cards, and smooth animations
- **Session Management:** Per-session data isolation ensuring clean multi-user support
- **Comprehensive Documentation:** Full user guides covering setup, configuration, and communication protocols

**Technical Implementation:**

- Server wrapper with Bokeh handler for web-based rendering
- Event-driven architecture with command processing (START, STOP, UPDATE_DATA, GRAPH_CONFIG)
- In-memory caching with configurable data retention
- Pydantic models for type-safe message validation
- Graph builder with figure factory pattern for extensible plot types

#### Measurement Control Enhancements

- **Update Functionality:** Added real-time update capabilities for measurement client and measurement control
- **Plot Configuration:** Automatic plot configuration creation from measurement control for seamless Plotmon integration
- **Client Documentation:** Comprehensive documentation for measurement client API and usage patterns

### 🐛 Bug Fixes and Closed Issues

- **Type Checking:** Fixed Pyright and linter issues across the codebase for improved type safety
- **QCoDeS Compatibility:** Fixed QCoDeS version compatibility issues in CI pipeline
- **Lazy Loading:** Added lazy loading for visualization modules to reduce import overhead and avoid circular dependencies

### 🔧 Other

- **Documentation:** Added comprehensive documentation for measurement client and Plotmon, including getting started guides, API references, and technical architecture details
- **Scheduler Integration:** Synced and merged documentation from `quantify-scheduler` for consistent user experience
- **Testing:** Added unit tests for Plotmon components and instrument monitor modules
- **UI Polish:** Enhanced Plotmon styling with modern card-based layouts, shadows, and responsive design

## Release v0.0.6 (2025-09-22)

### 🐛 Bug Fixes and Closed Issues

- Fixed `ImportError` when installing in editable mode by replacing `miniver` with `setuptools_scm`, adding a fallback version detection in `__init__.py`, and removing obsolete `setup.py` ([!61](https://gitlab.com/quantify-os/quantify/-/merge_requests/61) by [@Mahmut Cetin](https://gitlab.com/cetin-oqs)).
- Updated type hint in `set_setuptitle_from_dataset` to accept `SubFigure` ([!59](https://gitlab.com/quantify-os/quantify/-/merge_requests/59) by [@Timo van Abswoude](https://gitlab.com/Timo_van_Abswoude)).

### 🚀 Features

- Added optional `load_metadata` flag to `load_settings_onto_instrument`, allowing metadata to be reloaded for database-backed parameters while maintaining backward compatibility ([!60](https://gitlab.com/quantify-os/quantify/-/merge_requests/60) by [@Timo van Abswoude](https://gitlab.com/Timo_van_Abswoude)).
- Refined type hint for `BaseAnalysis.run` to return `Self` instead of `BaseAnalysis` ([!63](https://gitlab.com/quantify-os/quantify/-/merge_requests/63) by [@Timo van Abswoude](https://gitlab.com/Timo_van_Abswoude)).

### 🔧 Other

- Improved documentation UI/UX: removed duplicate search bar, aligned logo with navbar, unified OQS-doc icon link, added theme switching, renamed "Examples and how-to guides" to "Examples", and migrated from `RELEASE_NOTES` to `CHANGELOG.md` ([!58](https://gitlab.com/quantify-os/quantify/-/merge_requests/58) by [@Kristian Gogora](https://gitlab.com/kikigogo9-OQS)).

## Release v0.0.5 (2025-09-02)

### 🐛 Bug Fixes and Closed Issues

### 🚀 Features

- Added Pytest CI jobs for Windows and macOS across multiple Python versions ([!55](https://gitlab.com/quantify-os/quantify/-/merge_requests/55) by [@Mahmut Cetin](https://gitlab.com/cetin-oqs)).
- Introduced use of a static template for generating compilation files: moved generation logic to `device_element`, enabled child-class template overrides and extensions, improved `transmon_element` to reuse base logic from quantify ([!53](https://gitlab.com/quantify-os/quantify/-/merge_requests/53) by [@Dianto Bosman](https://gitlab.com/DiantoBosman)).
- Integrated Quantify-Core changes for ongoing compatibility: ported Merge Requests 566 and 568 into the `quantify` repository ([!56](https://gitlab.com/quantify-os/quantify/-/merge_requests/56), [!57](https://gitlab.com/quantify-os/quantify/-/merge_requests/57) by [@Mahmut Cetin](https://gitlab.com/cetin-oqs)).
- Expanded CI testing to support Python 3.10, 3.11, and 3.12; added parallel testing, Qt GUI support with ‘screen use’, pip and apt caching strategies ([!51](https://gitlab.com/quantify-os/quantify/-/merge_requests/51) by [@Mahmut Cetin](https://gitlab.com/cetin-oqs)).

---

### 🔧 Other

- Synced repository with upstream core changes to maintain consistency (#core-sync-july2025) ([!48](https://gitlab.com/quantify-os/quantify/-/merge_requests/48) by [@Olga Lebiga](https://gitlab.com/OlgaLebiga)).
- Resolved type-checking issues flagged by Pyright in the SCQT codebase ([!54](https://gitlab.com/quantify-os/quantify/-/merge_requests/54) by [@Mahmut Cetin](https://gitlab.com/cetin-oqs)).
