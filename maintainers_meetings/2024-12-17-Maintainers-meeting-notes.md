## Epics

quantify - https://gitlab.com/groups/quantify-os/-/epics

## Issues

quantify-scheduler - https://gitlab.com/quantify-os/quantify-scheduler/-/issues
quantify-core - https://gitlab.com/quantify-os/quantify-core/-/issues
    
## Milestones

## Cleaning up/Deprecations

## Relationship between Orange Quantum Systems and Qblox

1. As maintainers, we (OrangeQS) feel disrespected on our knowledge - we are asked our opinions/reviews and when we do give them, these are never considered. This is no longer a collaboration if OrangeQS is needed merely as a checkmark and this goes against the founding principles of Quantify and our initial agreements. 
2. Currently quantify-scheduler is being developed purely out of requirements for qblox specific things that is bloating up the repository. With Quantify supposed to be a generic interface, OrangeQS is not happy with the way things are progressing.  
3. Making a new feature backwards compatible does not solve all the new features being added in the common interface. Making changes to the common interface (mapping to the frontend as Qblox names it) is not something that can be decided by a singular party. Many recent changes to the common interface (the frontend as referred to by Qblox) has been happening without OrangeQS's knowledge. That is unsatisfactory from the side of OrangeQS.
4. Releases on quantify-scheduler are now scheduled according to qblox-instruments release. And these are scheduled without any notice to OrangeQS. This does not speak of collaboration. 
5. There is very less communication between Qblox and OrangeQS on how we develop quantify. Everyone is isolated in their perspective and it is frustrating when generic interface changes are shoved under the rug of backend specific additions. 
6. We agree on an issue in meetings but implement things not agreed upon in practice. This reduces the trust built between us and we (OrangeQS) are uncomfortable with how this is going.
7. OrangeQS would like to start discussions on backend split as a solution to the problem of making qblox driven changes to the generic interface (frontend as referred by Qblox). 

### Feedback from discussion

1. Maintainers responsibility - issues spawned out of requirements and any common interface changed is discussed with both parties.
2. We start discussions on backend split off. 
3. We add meeting notes and refer to it whenever there is a comment that goes against this. 
4. Make regular meetings when there is new MR and make a note book with how the work flow goes, explain their implementation. 
   Maintainers pick MRs to discuss in detail where the person does the above. An example test run -> Gabor makes an example notebook explaining
   his implementation of !1110.  
   
## Discussion points
1. Robert prepares the release of Scheduler.
2. Data aquisition MR !1110 would be nice to have some developers guide which explains what is it doing, how datastructures implemented, how architecture functions.
Gabor will add some explanation to MR after finishing developers documentation.
3. Epic 14 needs to have requirements.

## Backlog
1. Issue #481 need to check who will pick up implementation. 
It is not urgent.
2. MR !1111 need to check if something important will be removed - checked, its ok
3. Data aquisition MR !1093 need to have a new quantify core release to work. Done
5. Scheduler release planned. Done



