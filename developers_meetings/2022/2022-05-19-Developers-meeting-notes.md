
## Highlights
_None_
  

## Breaking changes
_None_


## Quantify-scheduler
- Dynamic sequencer allocation is added for the Qblox backend. (quantify-scheduler!328)
- Measurement with optimal readout via numerical integration weights has a design and a draft MR has started (quantify-scheduler!391, quantify-scheduler#295)
  

#### Merged MRs (highlights)
- Fix jupyter-execute in QASMProgram (quantify-scheduler!396)
- Moved MockLocalOscillator definition from tests to `helpers.mock_instruments.MockLocalOscillator` (quantify-scheduler!392)
- Fix for supplying negative NCO phase when using the Qblox backend. (quantify-scheduler!393)
   

## Quantify-core
- `load_snapshot` should now support decoding from list to numpy arrays. Use the argument `list_to_ndarray=True` when using the `load_snapshot` function. (quantify-core!343)
  
#### Merged MRs (highlights)
- Adds a numpy decoder for the json deserialization (quantify-core!342)
  

## Requested discussions / Any other business
_None_


## Pending topics (for next DMs)
_None_

