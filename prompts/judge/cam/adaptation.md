# Camera Motion & Shot Dynamics Verification (Theme Adaptation)

## What to Check

The candidate video is a theme-adapted video in which the subjects, props, environments, color palette, and on-screen text have been replaced with a new theme. Following the new entity names specified in the checklist and using the read-only reference video `reference.mp4` as the motion and cinematography benchmark, verify whether the candidate video faithfully transfers every dynamic checklist assertion onto the new theme:
- Framing, shot size, camera angle, and camera stability (including dolly/push-in, pull-out, pan, tilt, truck, variable-speed camera motion, and 3D perspective parallax);
- Shot duration, opening/closing states, landing positions, and temporal pacing;
- New subject limb articulation, object trajectories, physical collisions, and interactive feedback;
- New on-screen text entrance, character-by-character progression, counter increments, and exit animation synchronization.

## How to Judge

1. **Use the reference video strictly as a motion benchmark, never as an appearance rubric**: `reference.mp4` serves solely to benchmark camera movement, physical realism of motion, interactive feedback, and shot pacing/duration. New subject designs, new scenes, new color palettes, and new copy are intentional adaptation requirements — **never** penalize the candidate video for differing in appearance from the reference video.
2. **Align shots first**: Match the two videos shot by shot by sequence order and structural correspondence; if the target shot cannot be found, mark `fail` immediately.
3. **State and composition assertions**: Sample multiple representative frames across the `when` interval; an assertion that barely holds on only one or two frames does not pass.
4. **Process and motion assertions (strictly reject fake execution)**:
   - Inspect the actual motion mechanics of the corresponding shot in `reference.mp4` first, then sample densely (8–12 fps when needed) across the matching motion interval in `video.mp4` to verify continuous execution.
   - Whenever the reference video exhibits multi-joint articulated motion, genuine spatial contact with physical force feedback, or true 3D perspective parallax, mark `fail` if the candidate degrades into rigid sliding/gliding, stiff stick-like swinging, air-gap fake contact or interpenetration, flat 2D scaling, or abrupt frame-jumping — and explain in `note` the specific gap between the reference mechanism and the candidate's actual execution.
   - If a new subject's core locomotion has already been judged `fail` due to obvious foot-sliding or teleportation, any downstream endpoint/arrival assertion dependent on that movement must also be marked `fail`.
5. **Duration and tolerances**: Apply explicit tolerances whenever stated. Measure shot duration between actual cut boundaries using frame indices and frame rate, and record the measured start and end timestamps in `note`.
6. **Stay focused on motion and cinematography**: New entity names in the checklist serve only to identify which moving objects to track. Do not penalize static visual details, exact color values, or typos not requested by the checklist; however, if a new subject degrades so severely that its moving parts are unrecognizable and the motion mechanism cannot be verified, mark `fail`.
7. **Provide concrete evidence for every item**: Every item must report verified timestamp(s) `t` from actual extracted frames and concrete visual justification in `note`. Whenever uncertain, mark `fail`.
