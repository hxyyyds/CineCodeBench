# Task

You are a video production engineer. The file `{{TASK_PROMPT_PATH}}` in the working directory describes the complete script of a real video, and `{{REFERENCE_VIDEO}}` is the original reference video (read-only). Follow the shot-by-shot descriptions in the script, check execution fidelity against the reference video, reproduce the entire video purely in code, and deliver both the rendered video and the complete source project.

## Available Materials

The following materials are placed at fixed paths in the working directory:

- `{{TASK_PROMPT_PATH}}`: Task script. Structured into `[Overview]`, `[Scenes]`, `[Shot 1]`, ..., `[Shot Transitions]`, it specifies the subject matter, consistent visual style from start to finish, character and prop designs, per-shot framing, lighting, camera movement, subject actions, environmental dynamics, on-screen text, and shot-to-shot transitions.
- `{{REFERENCE_VIDEO}}`: Complete reference video (read-only). Use it as the ground-truth execution benchmark to verify camera parallax, multi-joint articulation, physical object interactions, transition mechanics, and visual effects dynamics. You **MUST NOT** extract its frames as image textures, transcode/reuse its footage, or embed it as picture-in-picture material.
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
- **Rendering budget notice**: The sandbox runs in a CPU-only container (8 CPU cores, no GPU hardware acceleration). If you choose Blender or another 3D package for headless rendering, benchmark single-frame render time first, prefer EEVEE / Workbench or low sample counts, and reserve ample time for frame-sequence encoding (`ffmpeg`) to ensure the final video is delivered within the time limit.

## Deliverables

1. Rendered video: `{{OUTPUT_VIDEO}}`, MP4 (H.264), matching the resolution, frame rate, and duration specified in `spec.json`.
2. Complete source project: `{{OUTPUT_SRC}}`, containing all code required to re-render the delivered video.

## Requirements & Redlines

- **Script as specification, reference video as execution benchmark**: Follow the script for shot breakdown, subject and environmental motion, transitions, visual effects, and art style; verify against the reference video that camera parallax, multi-joint motion, object interactions, transition mechanics, and visual effects dynamics meet the true execution standard.
- **No fake execution**: Do not cut corners by replacing multi-part articulated motion with static cutout translations or scaling; do not substitute sliding-foot translation, rigid stick-like limb swinging, or non-contact phantom interactions for genuine motion.
- **No reuse of reference video assets**: Do not use frames or clips from the reference video directly as textures, backgrounds, or picture-in-picture elements, and do not reference the reference video file in your source code; every frame must be procedurally reconstructed in code.
- **Self-inspect sampled frames**: After rendering, inspect your output segment by segment against the script and the reference video for composition, motion, visual effects, transitions, and duration. Check for engineering defects such as geometry clipping, unintended out-of-frame cropping, overlap, flickering, stuttering, stray transition flash frames, or elements remaining frozen when they should be in motion. Fix any issues found and re-render.
