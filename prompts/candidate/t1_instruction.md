# Task

You are a video production engineer. The file `{{REFERENCE_VIDEO}}` in the working directory is a complete reference video (read-only). Relying **solely on this video**, reproduce it purely in code and deliver both the rendered video and the complete source project.

## Available Materials

The following materials are placed at fixed paths in the working directory:

- `{{REFERENCE_VIDEO}}`: Complete reference video (read-only). You may use `ffmpeg` / `ffprobe` and custom scripts to analyze its shot cuts, duration, pacing, composition, camera movements, transitions, visual effects forms, and motion mechanics, and you may use frame viewing tools to inspect any extracted frame.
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

- **Faithful structural and craft reproduction**: Match the reference video's shot count and sequence, framing and shot size, push/pull/orbit camera movements, transition types and directions, visual effects form and intensity, art style, and natural subject motion mechanics at an equivalent level of realism. Strictly avoid downgrading to rigid cutout translation, flat 2D scaling, or simplified geometric color blocks.
- **Genuine motion implementation**: Multi-joint flexion/extension linkage, grounded foot placement with center-of-mass rise and fall, authentic spatial contact with physical force feedback (squash/compression, collision, dragging, tethering), and 3D perspective parallax must all be genuinely implemented in code. Sliding-foot translation, rigid stick-like limb swinging, non-contact phantom interactions, and interpenetration/clipping are treated as unimplemented.
- **No reuse of reference video assets**: Do not use frames or clips from the reference video directly as textures, backgrounds, picture-in-picture elements, or transcoded footage, and do not reference the reference video file in your source code; every frame must be procedurally reconstructed in code.
- **Self-inspect sampled frames**: After rendering, inspect your output shot by shot against the reference video for composition, motion, visual effects, transitions, and duration. Check for engineering defects such as geometry clipping, unintended out-of-frame cropping, overlap, flickering, stuttering, stray transition flash frames, or elements remaining frozen when they should be in motion. Fix any issues found and re-render.
