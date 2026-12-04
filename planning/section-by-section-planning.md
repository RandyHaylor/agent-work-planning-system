# Section-by-section planning (replaces the 7 levels)

APPROVED by the user 2026-12-04 ("Approve"). Each point carries the user's words.

## The core idea
User: "this idea of building out the entire structure all the way down to the beginning doesn't quite make sense" … "rather than just having the planner gather top of requirements and then decide everything on its own splattering it all out into the no[de] tree we need to be much more regimented much more you know figuring out just what you need to get started".

The 7 fixed levels are replaced. User: "It replaces".

## The pattern
1. **Top node: what we're doing.** User: "build the top level of what are we doing".
2. **Next layer: the big steps, kept general.**
   - User: "the next layer down of like here are the big steps we can identify and it's just very general".
   - User: "we use that to answer some questions and they don't have to be fully flushed out but we do answer enough questions among them so that the plan can be made".
3. **Detail one section at a time, down to sprint size.**
   - User: "then we break out the first sections to make in more detail and we plan those no[de]s out and depending on the scope in size of the project we follow this pattern of building out the nodes for the major steps or modules or components or whatever".
   - User: "we only start planning … tasks that workers will do until it gets to like a sprint size amount of work if it's programming or lower".
4. **Define the work before workers start.** User: "when you defined the work you find the interface you define the types right before worker start … that's what you do with the planner".
5. **Then go back up and do the next section.** User: "once that's done for the first deep … section then you can pause there and wait or you can move on to pla[n] the next section when you'll move back up … and fill out the details and branch it back down in that pattern".

## Sprint, feature, task
The language must stay sprint → feature → task, never "one PR" or "one session".
- User: "It's actually very important to keep the sprint … feature … task language there cause that will keep the models from hallucinating and having no idea on scope so roughly one PR probably isn't good to use one session isn't good to use etc. those things cause hallucinations on scope stick to the sprint feature … task breakdown but not requiring it".
- Typical sizes are a suggestion, not a rule. User: "sprint could be one … task if it was … small but typically sprints don't go above three or four features and those features could be one to … [a few] tasks maybe … that's just what comes out of the logic … not saying we're dictating that but we certainly can suggest it".

## Research and tech spikes: their own tree
- **A separate top-level tree.** User: "while we are planning we can have a separate … top level node of that research and [tech spikes] that's like a separate tree where we just request [tech spikes] and research and it can breakdown if it needs multiple things … research X and will breakdown into [tech spikes] and research and whatever so those will be their own sort of mini projects effectively that happened in parallel to the planning phase".
- **Results come back by citation.** The planner cites a finding as evidence wherever it's needed; nothing flows anywhere by default. User's answer: "Planner cites results".
- **They run only with the user's approval.** User's answer: "Your approval first".

## Approvals (the default)
- The user approves each section, starting with the big steps and then each section's breakdown, before the planner goes deeper.
- No worker, spike or research runs without the user's explicit permission.
- User: "Default should be each section and don't start work without permission". Confirmed with "Yes".
- This replaces the 2026-12-01 pacing rule ("keep going unless blocked") and generalises the old skeleton approval.

## Not decided yet
- How this maps onto the 09b3226 baseline code: node levels, labels, the gate.
- The agent unit tests for each step of this pattern.
