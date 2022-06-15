## Highlights
- UnitaryHack is underway. Do remember to sign up to win 100 USD bounties (for non-OrangeQS and non-Qblox members)! (https://unitaryhack.dev/projects/quantify-scheduler/) (https://unitaryhack.dev/projects/quantify-core/)

## Breaking changes
- Remove an Extra G_amp Factor From The Derivative Pulse of DRAG (quantify-scheduler!406)
- QCoDeS are pinned at < 0.34.0 due to name convention.

## Quantify-scheduler
- MR (quantify-scheduler!399) still to be reviewed.

#### Merged MRs (highlights)
- Remove an Extra G_amp Factor From The Derivative Pulse of DRAG (quantify-scheduler!406)
- Pin qcodes < 0.34.0 due to https://gitlab.com/quantify-os/quantify-scheduler/-/issues/300 (quantify-scheduler!409)
- Fix compilation of ShiftClockPhase in Qblox backend (broken by merge of !328) (quantify-scheduler!404)
- Update requirements.txt (quantify-scheduler!405)

## Quantify-core
_None_
  
#### Merged MRs (highlights)
- Pin qcodes < 0.34.0 due to https://gitlab.com/quantify-os/quantify-scheduler/-/issues/300 (quantify-core!348)
- Make BaseAnalysis.create_figures() create figures again (quantify-core!347)
  

## Requested discussions / Any other business
- (Maintainers) Convention for QCoDeS Instrument names. To comply with qcodes >= 0.34.x. Affects Edge, and port-clock mapping and possibly more.
- (Zhihao) Redundant `t0` in waveform? (https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/410#note_992861449)
- (Adriaan) Proposal to remove jupyter shpinx auto convert extension (https://gitlab.com/quantify-os/quantify-scheduler/-/issues/301)



## Pending topics (for next DMs)
_None_




