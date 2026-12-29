# Shot Transitions & Cut Junction Verification (Reference Recreation)

## What to Check

Against the read-only reference video `reference.mp4`, verify whether each adjacent shot junction in the candidate video faithfully implements the checklist-specified transition mechanism (hard cut, cross-dissolve, dip to black/white/solid color, wipe, slide/push, flip, occluder/object wipe, zoom-through, whip pan, glitch, slice, pixelated dissolve, etc.), motion direction, duration magnitude, and action or graphic match relationship.

## How to Judge

1. **Locate all shot junctions in both videos**: Use frame-difference analysis to detect every shot boundary in both `reference.mp4` and `video.mp4`. In the `note` of the first item, list the actual shot junctions found in the candidate video (start/end timestamps and outgoing/incoming shot content).
2. **Compare each junction frame by frame side by side**: Compare the transition frames of `reference.mp4` against consecutive frames extracted around the corresponding junction in `video.mp4`. Verify that transition type, motion direction, mask/occluder shape, and duration magnitude match both the checklist and the reference video. Mark `fail` whenever uncertain or whenever a dynamic transition is replaced by an abrupt hard cut.
3. **Verify match relationships**: Inspect the outgoing shot's final frame and the incoming shot's opening frame side by side to confirm whether action continuity, graphic/positional correspondence, or directional continuity holds.
4. **Stay focused on the transition itself**: Do not penalize in-shot duration, static rendering details, or unrelated visual appearance.
5. **Provide concrete evidence for every item**: Every item must report verified timestamp(s) `t` from actual extracted frames and concrete visual justification in `note`. Whenever uncertain, mark `fail`.
