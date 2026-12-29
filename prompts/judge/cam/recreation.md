# Camera Motion & Shot Dynamics Verification (Reference Recreation)

## What to Check

Against the read-only reference video `reference.mp4`, verify whether the candidate video genuinely fulfills every in-shot checklist assertion:
- Framing, shot size, camera angle, and camera stability (including dolly/push-in, pull-out, pan, tilt, truck, variable-speed camera motion, and 3D perspective parallax);
- Shot duration, opening/closing states, landing positions, and temporal pacing;
- Subject limb articulation, object trajectories, physical collisions, and interactive feedback;
- On-screen text entrance, character-by-character progression, counter increments, and exit animation synchronization.

## How to Judge

1. **Checklist defines the scope; reference video defines the execution bar**: Inspect only what is stated in the checklist. For assertions involving subject motion, object interaction, or camera movement, inspect the actual motion mechanics of the corresponding shot in `reference.mp4` first, then sample densely (8–12 fps when needed) across the matching motion interval in `video.mp4` to verify continuous execution.
2. **Align shots first**: Match the two videos shot by shot based on visual content; if the target shot cannot be found, mark `fail` immediately.
3. **State and composition assertions**: Sample multiple representative frames across the `when` interval; an assertion that barely holds on only one or two frames does not pass.
4. **Process and motion assertions (strictly reject fake execution)**:
   - Whenever the reference video exhibits multi-joint articulated motion, genuine spatial contact with physical force feedback, or true 3D perspective parallax, mark `fail` if the candidate degrades into rigid sliding/gliding, stiff stick-like swinging, air-gap fake contact or interpenetration, flat 2D scaling, or abrupt frame-jumping — and explain in `note` the specific gap between the reference mechanism and the candidate's actual execution.
   - If a subject's core locomotion has already been judged `fail` due to obvious foot-sliding or teleportation, any downstream endpoint/arrival assertion dependent on that movement must also be marked `fail`.
5. **Duration and tolerances**: Apply explicit tolerances whenever stated. Measure shot duration between actual cut boundaries using frame indices and frame rate, and record the measured start and end timestamps in `note`.
6. **Stay focused on motion and cinematography**: Entity names in the checklist serve only to identify which moving objects to track. Do not penalize minor rendering imperfections, costume details, or text typos not requested by the checklist; however, if a subject degrades so severely that its moving parts are unrecognizable and the motion mechanism cannot be verified, mark `fail`.
7. **Provide concrete evidence for every item**: Every item must report verified timestamp(s) `t` from actual extracted frames and concrete visual justification in `note`. Whenever uncertain, mark `fail`.
