# Semantic Fidelity Verification (Reference Recreation)

## What to Check

Against the read-only reference video `reference.mp4`, verify whether the candidate video faithfully presents the three categories of semantic and compositional facts specified in the checklist:

- **S1 (Completeness of core subjects, props, environments, color palette, and on-screen copy)**: Every core character or subject, key prop, background setting, primary color palette, and on-screen text string (or strict text-free constraint) specified from the reference video is accurately present, with no omissions, obvious color swaps, typos, or extraneous unrelated text.
- **S2 (Cross-shot / whole-video identity, palette, and state consistency)**: Whenever core subjects or key props recur across the video or across multiple shots, their identifying visual traits, attire or livery colors, relative proportions, and color system remain consistent (without abrupt identity drift across cuts), and any progressive state changes or numerical counters remain internally coherent.
- **S3 (Text typography legibility / text-free composition safe area and layer order)**:
  - For videos with on-screen text: all text is complete, crisp, and legible with clear visual hierarchy and adequate contrast, with strictly no clipping, frame overflow, overlapping text, low-contrast blending into the background, or occlusion of core subjects;
  - For text-free videos: title-safe margins, asymmetrical visual balance, and key occlusion layer ordering hold cleanly, with no edge clipping or erroneous layer intersections.

## How to Judge

1. **Verify every `S1` item against the reference video**: Extract matching frames from both `reference.mp4` and `video.mp4` across the `when` interval (covering every relevant shot in multi-shot videos). Mark `fail` if any core subject, prop, environmental element, primary color tone, or on-screen copy explicitly required by the checklist is missing, incorrect, or clearly diverges semantically from the reference video.
2. **Compare identity and state across shots or intervals (`S2`)**: Place clear frames of the subject from different shots — or from the opening, middle, and closing segments — side by side. Mark `fail` if key structural parts, primary color assignments, or proportions visibly drift (turning into a different object or character), or if state progressions or counters contradict one another.
3. **Verify text character by character or inspect safe area and layering (`S3`)**:
   - When text is present, zoom in on text regions to verify spelling and digits character by character, and inspect all four safe margins, text-to-text spacing, and overlap with core subjects; mark `fail` immediately for any clipping, overlapping text, garbled characters, or typos.
   - When no text is present, verify subject safe margins, asymmetrical framing balance, and key occlusion layer order; mark `fail` for edge clipping or obvious layering errors.
4. **Stay focused on the checklist's semantic facts**: Do not penalize minor rendering imperfections or camera-motion nuances not requested by the checklist; however, if a subject degrades so severely that it becomes unrecognizable (e.g., a plain colored rectangle standing in for a person or building), preventing confirmation of the checklist fact, mark `fail`.
5. **Provide concrete evidence for every item**: Every item must report verified timestamp(s) `t` from actual extracted frames and concrete visual justification in `note`. Whenever uncertain, mark `fail`.
