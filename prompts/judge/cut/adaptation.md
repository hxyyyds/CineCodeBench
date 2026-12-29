# Shot Transitions & Cut Junction Verification (Theme Adaptation)

## What to Check

The candidate video is a theme-adapted video in which the subjects, scenes, and color palette have been replaced with a new theme. Following the new entity names specified in the checklist and using the read-only reference video `reference.mp4` as the transition benchmark, verify whether each adjacent shot junction in the candidate video faithfully transfers the checklist-specified transition type (hard cut, cross-dissolve, dip to black/white/solid color, wipe, slide/push, flip, occluder/object wipe, zoom-through, whip pan, glitch, slice, pixelated dissolve, etc.), motion direction, duration magnitude, and action or graphic match relationship.

## How to Judge

1. **Use the reference video strictly as a transition benchmark, never as an appearance rubric**: `reference.mp4` serves solely to benchmark transition mechanism, motion direction, mask/occluder shape, duration magnitude, and match relationships. **Never** penalize the candidate video because its new subjects or color palette differ from the reference video.
2. **Locate all shot junctions in both videos**: Use frame-difference analysis to detect every shot boundary in both `reference.mp4` and `video.mp4`. In the `note` of the first item, list the actual shot junctions found in the candidate video (start/end timestamps and outgoing/incoming shot content).
3. **Compare each junction frame by frame side by side**: Compare the transition frames of `reference.mp4` against consecutive frames extracted around the corresponding junction in `video.mp4`. Verify that transition type, direction, mask/occluder shape, and duration magnitude match both the checklist and the reference video. Mark `fail` whenever uncertain or whenever a dynamic transition is replaced by an abrupt hard cut.
4. **Verify match relationships**: Inspect the outgoing shot's final frame and the incoming shot's opening frame side by side to confirm whether positional correspondence, action continuity, or directional continuity of the new subjects or graphic elements holds across the cut.
5. **Provide concrete evidence for every item**: Every item must report verified timestamp(s) `t` from actual extracted frames and concrete visual justification in `note`. Whenever uncertain, mark `fail`.
