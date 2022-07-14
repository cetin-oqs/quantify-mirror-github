## Announcement
- Please take note that due to the recent gitlab subscription fiasco external contributors who were given access to the project will need to be removed temporarily until we can find a solution together with gitlab to recognize us as officially an open source project. You will then be re-added again to the project.

## Highlights
- Quantify is now using OSI approved BSD-3 clause license. (https://gitlab.com/quantify-os/quantify-core/-/merge_requests/356, https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/429)

## Breaking changes
_None_

## Quantify-scheduler
_None_

#### Merged MRs (highlights)
- Qblox backend - distortion corrections parameters can now be numpy arrays (quantify-scheduler!426)

## Quantify-core
_None_

#### Merged MRs (highlights)
_None_


## Requested discussions / Any other business

- **Adriaan: On the structure of the hardware configs**
https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests/421

  - limitations to the existing configs:
    - mostly in how it hard-codes certain mappings that should not be fixed in the config
    - and that it does many other things besides only the hardware mapping

  - Goals
    - information sharing/alignment of developments. 
      - Ensure we are all aware of what is going on 
      - Ensure everyone is aware of what is already there and what previous considerations were. 
      - Avoid double work. 
  - give some kuddos

- **Robert / Kelvin: On the use of lists vs numpy arrays**
  - enforce the use of numpy arrays?
  - might need to think of a way to use [`quantify_core.data.handling.DecodeToNumpy`](https://gitlab.com/quantify-os/quantify-core/blob/main/quantify_core/data/handling.py#L35-35) more effectively

- **Robert / Edgar: Why determine abs timing under device_compile, move up to qcompile?**
  - https://gitlab.com/quantify-os/quantify-scheduler/blob/f4812c794d230ea1c80ea2af4c82106b43aeba2e/quantify_scheduler/compilation.py#L491-491



## Pending topics (for next DMs)
_None_


