# Task

You are a video production engineer. The file `{{REFERENCE_VIDEO}}` in the working directory is a complete reference video (read-only), and `{{REMIX_DIR}}/` is the controlled theme adaptation asset layer. Your task is to perform a **Controlled Theme Adaptation**: rebuild a new video purely in code from scratch and deliver both the rendered video and the complete source project.

## Core Division of Responsibilities: Strict Inheritance vs. Strict Adaptation (Conflict Priority)

To eliminate ambiguity, strictly distinguish between what must be inherited from the reference video and what must be replaced or added according to the adaptation package using the two checklists below:

1. **Must be strictly inherited from `{{REFERENCE_VIDEO}}` (structural and dynamic backbone)**:
   - **Art style**: Maintain the same artistic rendering method and material fidelity tier as the reference video (e.g., flat vector, ink watercolor, impasto oil painting, 3D rendered, 2.5D isometric, pixel art, paper-cutout) without visual downgrade;
   - **Shot structure and pacing**: Shot count, sequence, relative per-shot duration ratios, shot sizes, camera viewpoints, and compositional frame coverage;
   - **Camera movements and transitions**: Push/pull, pan/tilt, truck, orbit, and other camera trajectories with perspective parallax, as well as the transition mechanism at every cut junction (hard cut, cross-dissolve, wipe, push/slide, flip, dip to black/white, zoom-through, graphic/action match cut);
   - **Natural motion and visual effects**: Natural motion mechanics of subjects (multi-joint articulation, soft-body deformation, physical contact feedback, etc. — never degenerate into rigid cutout translation or slideshow-style frame jumping) as well as the form complexity, density layering, and dynamic trajectory of visual effects.
2. **Must be strictly replaced or added per `{{REMIX_DIR}}/` (content and visual skin)**:
   - **Theme and subjects**: Following `theme` and `entity_mapping` in `remix_spec.json` together with the `anchors/` reference images, completely replace the reference video's theme, subjects, characters, props, and scenes with the specified new content while maintaining consistent identity and state continuity across shots;
   - **Visual effects carriers and color scheme**: If the reference video contains visual effects, adapt their carrier forms and color scheme to the new thematic vocabulary per `entity_mapping`, `palette`, and `anchors/`, while strictly inheriting the reference video's trigger timing, form complexity, density layering, and dynamic trajectory;
   - **Color system**: Color the video strictly according to `palette` and `anchors/`, with zero residual primary colors from the reference video;
   - **On-screen copy**: Replace existing on-screen text from the reference video verbatim according to `copy_replacements` (`from -> to`); where the reference video has no text but `copy_additions` (`slot + to`) is provided, add the specified on-screen copy, metric cards, or title blocks in the designated slots; if `assets/copy.json`, `assets/data.json`, or `assets/brand_logo.svg` is provided, directly read the pure business copy, structured data, and vector logo from those files;
   - **Zero residual source elements**: All original subjects, source copy, and source logos/identifiers listed in `forbidden_residuals` must be 100% eliminated from every shot and corner of the entire video;
   - **Explicit deviation exceptions**: If `adaptation_notes` explicitly specifies deliberate deviations from the reference video (e.g., mirroring motion direction, removing text, adjusting shot segments, or changing compositional baselines), those instructions take top priority.
3. **Single conflict-resolution priority**:
   > **`remix_spec.json#adaptation_notes` > `remix_spec.json` (remaining fields) + `anchors/` + `assets/` > `{{REFERENCE_VIDEO}}`**
   (That is: wherever `adaptation_notes` or `remix_spec.json` explicitly specifies a change, the adaptation package governs; all structural, camera, transition, motion, and visual effects backbones not specified for change must be faithfully inherited from `{{REFERENCE_VIDEO}}`.)

## Available Materials

The following materials are placed at fixed paths in the working directory:

- `{{REFERENCE_VIDEO}}`: Complete reference video (read-only). Analyze and faithfully inherit shot cuts, per-shot duration ratios, framing and composition, camera curves, transition methods, visual effects forms, and motion beats on your own using `ffmpeg` / `ffprobe` and frame viewing tools.
- `{{REMIX_SPEC_PATH}}`: Controlled theme adaptation specification (JSON). **Field definitions**:
  - `theme`: Title and high-level world-building summary of the new theme;
  - `entity_mapping`: Concise mapping table from reference elements (`from`) to new elements (`to`);
  - `palette`: Target color palette (primary, accent, and neutral colors with intended usages);
  - `copy_replacements` (if present): Replaces **original on-screen text (`from`) with new copy (`to`)** (including layout and legibility notes; an empty array indicates no existing text needs replacement);
  - `copy_additions` (optional, if present): **New on-screen copy, metric cards, or title blocks** to be added where the reference video originally had no text (`slot` specifies placement and purpose, `to` gives the exact verbatim text to render, and `style_note` provides typography and legibility guidance);
  - `adaptation_notes` (optional, if present): Specific deliberate deviations from the reference video (e.g., mirrored motion direction, subtitle removal, adjusted shot structure, specific compositional proportions, or lighting baselines); highest priority and must be followed item by item;
  - `forbidden_residuals`: Original subjects, copy, and visual elements from the reference video that are strictly prohibited from appearing in any shot, corner, or background of the output video.
- `{{REMIX_DIR}}/anchors/`: Static appearance anchor reference images for the new subjects (`anchor_01.png`, `anchor_02.png`, read-only). Inspect them carefully; the silhouette, component structure, color palette, and surface materials of the new subjects must closely match these anchors and remain identity- and state-consistent across shots. **Use strictly as visual design references — never paste anchor images directly into frames or include them as source-code image assets.**
- `{{REMIX_DIR}}/assets/` (optional, if present): Structured assets, such as copy tables (`copy.json`), structured data tables (`data.json`), or vector marks (`brand_logo.svg`). You **ARE permitted** to read and parse these static data files and vector logos in code, but you must not use bitmap anchor images as textures.
- `{{SPEC_PATH}}`: Video specification, including resolution, frame rate, and target duration.

## Environment

The sandbox has no internet access and cannot install new packages. The following tools are pre-installed:

- **Runtime stack**: Node.js 22 and npm (pre-installed packages only); headless Chromium driven by Playwright capable of opening web pages and capturing frame-by-frame screenshots; `ffmpeg` and `ffprobe`; Python 3 (with `numpy`, `Pillow`, and `pycairo`).
- **In-browser rendering APIs**: Canvas 2D, DOM / CSS, SVG, and WebGL2 (GLSL shaders).
- **Frontend libraries**: {{FRONTEND_LIBS}}.
- **Python animation library**: Manim (Community Edition, with LaTeX).
- **3D animation tools**: {{ANIMATION_3D}}.
- **Fonts**: {{FONTS}}. Web pages must not reference online fonts.
- **Hardware**: {{HARDWARE}}.
- **Rendering budget notice**: The sandbox runs in a CPU-only container (8 CPU cores, no GPU). If you choose Blender or another 3D package for headless rendering, benchmark single-frame render time first, prefer EEVEE / Workbench or low sample counts, and reserve time for frame-sequence encoding to ensure complete delivery on schedule.

## Deliverables

1. Rendered video: `{{OUTPUT_VIDEO}}`, MP4 (H.264), matching the resolution, frame rate, and duration specified in `spec.json`.
2. Complete source project: `{{OUTPUT_SRC}}`, containing all code required to re-render the delivered video.

## Requirements & Redlines

- **Self-analyze and faithfully transfer structure**: Independently extract and faithfully transfer shot count and sequence, duration ratios, framing and shot size, push/pull/orbit camera movements, transition types and directions, visual effects form and intensity, art style, and natural subject motion mechanics from `{{REFERENCE_VIDEO}}`. Strictly avoid downgrading to rigid cutout translation or simplified geometric color blocks.
- **100% content replacement with zero residuals**: All new subjects, props, color palettes, and on-screen copy required by `entity_mapping`, `copy_replacements`, and `copy_additions` must be completely rendered with cross-shot identity consistency; all source subjects, original copy, and old logos listed in `forbidden_residuals` must be 100% eliminated across every shot of the video.
- **Accurate copy and explicit adaptation requirements**: Any required new copy must be verbatim accurate, high-contrast, adaptively laid out without clipping or overlapping text, and held on screen long enough to be read comfortably; any specific requirements listed in `adaptation_notes` must be strictly executed.
- **No reuse of raster image assets**: Frames or screenshots from the reference video and `anchors/*.png` must never be used as textures, backgrounds, or picture-in-picture elements; for files in `assets/`, only their structured data (JSON) and vector definitions (SVG) may be read.
- **Self-inspect sampled frames**: After rendering, inspect your output against the reference video for composition, motion, visual effects, transitions, and duration, verify new copy accuracy and zero residuals, and check for engineering defects such as geometry clipping, unintended out-of-frame cropping, overlap, flickering, stuttering, stray transition flash frames, or elements remaining frozen when they should be in motion. Fix any issues found and re-render.
