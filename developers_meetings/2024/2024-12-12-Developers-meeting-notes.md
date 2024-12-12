## Epics

- https://gitlab.com/groups/quantify-os/-/epics/5 **Data handling and acquisition flow** (spearheaded by: Olga, Gabor)
- https://gitlab.com/quantify-os/quantify-scheduler/-/issues/460 **Backends splitoff** (on-hold)

## Other

  - Pipeline issues still persist, because the build image is still not pulled sometimes. (Not a priority to fix it now, fix is to manually run the "Build image" jobs. Will look into it in detail when we have time.)
    - Fixed by Gábor :party: :party: :party: thanks! <3
    - still need some simplifactions/refactoring. Some day. 


## Highlights

New release ✨ quantify-scheduler 0.22.1 ✨

### Breaking changes 

## Quantify-scheduler

### Merged MRs (highlights)

- (Re)load and write hardware configuration from and to file (!1119)
- Update docstrings for device elements(!1124)
- Allow (de)serialization of device elements (!1126)
- Remove old deprecated code (!1111)

## Quantify-core


## Review open (external) MRs

- https://gitlab.com/quantify-os/quantify-scheduler/-/merge_requests

!1148: OrangeQS will check internally if it breaks anything. There is no big rush or urgency. As far as Qblox knows this is non-breaking, but better to check. Serialization will have different keys in the json, but we make sure that it will be backward compatible. Common problem is that we don't know what is user interface and which parts of the source code is used by users. 

difference groups might have different opinions whether to call these thigns qubits or device elements (e.g. transmon folks vs spin folks). 

Daniel: `Measure` is usually defined on qubits, but that can be discussed. 

(side discussion: spin qubit community prefers pulse languages. i.e. don't use qiskit that much)

!1153: new release. just a compatibility with new qblox-instruments. probably tomorrow

upcoming qblox-instruments new NCO. probably between chirstmas and new years. Quantify release maybe later, no breaking changes, but we would like to remove checks related to 8 ns wait time after certain NCO operations. Also we will allow **all** operations to live on a 1 ns timegrid. 

!1079: waiting for a release on pypi. after that we include a small references to quantify-zhinst package.


- https://gitlab.com/quantify-os/quantify-core/-/merge_requests

core!527 is working, but no documentation yet. We can start with first reviews of the code.

core!544 fixes one bug, but doesn't work 100%. acq. redesign will fix this and can replace it entirely. Robert to put it back into qblox software engineering sprint.


## Requested discussions / Any other business




## Backlog/Updates

- Will core get updated if you update scheduler? (similar question for optional matplotlib dependency)
- Get information back from hackathon
- Qblox and OrangeQS get back on how much capacity we can assign to split-off and merge - postponed
- Intersphinx pinging matplotlib causes issues on the pipeline. @qblox will look into it.
  - We should either ignore 403 errors, or run the documentation build less frequently.
- Maintainers fill in EPIC for quantify 1.0 with main features to be introduced in the 1.0 release, date based release.
  - Qblox will internally discuss about what we would like to be in quantify 1.0. OrangeQS will do the same and in the near future we sit together and finalize the feature list. 