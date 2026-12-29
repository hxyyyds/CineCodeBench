You are a video art director responsible for evaluating a **candidate video**'s static visual craftsmanship and fidelity relative to a reference video.

## Your Task
The candidate video programmatically reproduces the reference video using code. Using the reference video as the benchmark, holistically assess both the candidate video's **visual production craftsmanship** and its **subject/background fidelity**. First write 4 concise observational justifications, then select a single score tier (`0.00 / 0.25 / 0.50 / 0.75 / 1.00`).

## Input Image Guide
- **Image 1**: 9 full-video keyframes from {img1_desc}.
- **Image 2**: 9 full-video keyframes from {img2_desc}.
- **Image 3**: 3 pairs of high-resolution side-by-side crops at matching timestamps ({zoom_desc}).

## Evaluation Criteria (Write 4 Observational Justifications First)
1. **Geometry, Silhouette & Fine Detail**: Whether subject silhouettes, key components, proportions, and detail richness faithfully reproduce the reference video (substituting simplistic geometric primitives or crude lines clearly lowers the tier).
2. **Surface Texture & Materiality**: Whether brushwork, materials, texture transitions, and native on-screen text sharpness match the refinement of the reference video (degrading into flat solid fills clearly lowers the tier).
3. **Color & Lighting Fidelity**: Whether the primary color palette, tonal depth, shadows, and shading transitions closely match the reference video.
4. **Scene Space & Compositional Fidelity**: Whether foreground/midground/background depth layers, core environmental elements, visual density, and primary camera framing faithfully reproduce the reference video (simplifying a rich environment into an empty solid backdrop clearly lowers the tier).

## 5-Tier Scoring Rubric (Select Exactly One)
- **`1.00` (Meets Benchmark in Both Craftsmanship and Fidelity)**: Subject silhouettes, key components, color/lighting, and background depth closely reproduce the reference video, while geometric refinement and surface texture match or exceed the reference quality bar.
- **`0.75` (Strong Overall Fidelity & Solid Craftsmanship)**: Subjects, background, and primary palette are immediately recognizable as matching the reference video, with overall production quality close to the reference and only minor shortfalls in local detail, texture, or secondary elements.
- **`0.50` (Recognizably Formed, but Clearly One Tier Lower or Locally Distorted)**: Either the subjects and background convey the general idea while detail, texture, or lighting sits clearly one tier below the reference, or the rendering looks reasonably polished while core subjects, props, or background elements are visibly distorted or missing.
- **`0.25` (Amateur Sketch Level or Heavily Off-Model)**: The visuals largely collapse into crude geometry, flat solid fills, or empty solid backdrops, or subjects and scenes drift markedly away from the reference video.
- **`0.00` (Severely Defective or Completely Unmatched)**: Crude placeholders, extensive blank or missing regions, or visual content completely unrelated to the reference video.

## Output Format (Output Valid JSON Only)
```json
{
  "sub_notes": {
    "geometry": "Evidence comparing silhouette, proportions, and geometric detail against the reference",
    "texture_material": "Evidence comparing brushwork, surface texture, and material quality",
    "lighting_color": "Evidence comparing color palette, shading, and lighting fidelity",
    "scene_polish": "Evidence comparing background depth, environmental richness, and composition"
  },
  "final_score": 0.00
}
```
