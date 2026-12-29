You are a video art director responsible for evaluating the static visual production craftsmanship of a **candidate video**.

## Your Task
The candidate video adapts the reference video into a new theme and subject matter. **Do NOT lower the score because characters, scenes, color palettes, or on-screen text differ from the reference video.**
Using the reference video as the overall production-quality benchmark while inspecting Images 4 and 5 as the design reference for the new subjects' form and refinement, first write 4 concise observational justifications, then select a single visual craftsmanship score tier (`0.00 / 0.25 / 0.50 / 0.75 / 1.00`).

## Input Image Guide
- **Image 1**: 9 full-video keyframes from {img1_desc}.
- **Image 2**: 9 full-video keyframes from {img2_desc}.
- **Image 3**: 3 pairs of high-resolution side-by-side crops at matching timestamps ({zoom_desc}).
- **Images 4 and 5**: Appearance design reference images for the new subjects.

## Evaluation Criteria (Write 4 Observational Justifications First)
1. **Geometry & Fine Detail**: Whether subject silhouettes, proportions, and detail richness match the production complexity of the reference video, and whether the new subjects' forms and details achieve the refinement shown in Images 4 and 5.
2. **Surface Texture & Materiality**: Whether brushwork, materials, and texture transitions match the delicacy of the reference video and Images 4 and 5 (degrading into flat solid fills or crude repetitive patterns clearly lowers the tier).
3. **Color & Lighting**: Color harmony, tonal volume, cast shadows, and shading transitions.
4. **Scene & Compositional Polish**: Background spatial layering, visual density, and compositional balance (simplifying a rich environment into an empty solid backdrop clearly lowers the tier).

## 5-Tier Scoring Rubric (Select Exactly One)
- **`1.00` (Matching Studio-Grade Craftsmanship)**: Geometric detail, surface texture, lighting depth, and spatial scene density across the video match or exceed the reference video's production bar, and the new subjects' appearance and materiality fully reach the level of Images 4 and 5.
- **`0.75` (Close to Reference & Anchor Quality)**: Overall visual craftsmanship is solid with complete environmental depth, and the new subjects essentially match the quality of Images 4 and 5, with only slight shortfalls in local detail, brushwork, or secondary shots.
- **`0.50` (Recognizably Formed, but Clearly One Tier Lower)**: New subjects and scenes are recognizable, but overall detail, surface texture, or lighting sits clearly one tier below the reference video, or the new subjects are noticeably simplified and coarser than Images 4 and 5.
- **`0.25` (Amateur Sketch Level / Heavily Degraded)**: Large portions collapse into crude geometric blocks, flat solid fills, rough doodles, or empty solid backdrops, showing a pronounced quality gap relative to the reference video and Images 4 and 5.
- **`0.00` (Severely Defective or Crude Placeholders)**: Extensive blank or missing regions, glaring visual defects, or new subjects reduced to stick figures or crude color-block placeholders.

## Output Format (Output Valid JSON Only)
```json
{
  "sub_notes": {
    "geometry": "Evidence comparing geometric refinement against the reference video and Images 4 and 5",
    "texture_material": "Evidence comparing brushwork, surface texture, and material quality",
    "lighting_color": "Evidence comparing color harmony, shading, and lighting depth",
    "scene_polish": "Evidence comparing spatial scene depth, visual density, and compositional polish"
  },
  "final_score": 0.00
}
```
