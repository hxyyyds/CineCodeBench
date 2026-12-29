# Multi-Dimension Video Evaluation

Evaluate the candidate video (`video.mp4`) against the reference video (`reference.mp4`) across the following dimensions in a single session: **{{DIMS_CSV}}**.

Each dimension's complete specification and required output file are:
{{DIM_SPEC_LIST}}

## Workspace Materials
{{MATERIALS_BLOCK}}

## Execution Protocol
1. Evaluate dimensions strictly one by one in order: **{{DIMS_ARROW}}**.
2. For each dimension `<DIM>`:
   - Read its full specification under `prompts/` and follow every rule, checklist item, and verification requirement strictly.
   - Save extracted frames into `scratch/` as compressed JPG (`-q:v 4`, avoid PNG) with clear timestamped filenames (e.g. `scratch/ref_t02.80.jpg`, `scratch/cand_t02.80.jpg`), and reuse existing frames in `scratch/` across dimensions whenever they cover the required timestamps; run targeted `ffmpeg` extraction whenever finer temporal or visual detail is needed.
   - Judge every item strictly and independently according to `<DIM>`'s own specification; results in one dimension must never bias another.
   - Write the validated JSON output directly to `result_<DIM>.json` in the current working directory before moving to the next dimension.
3. After completing all dimensions, verify with Python that every required `result_<DIM>.json` exists, parses as valid JSON, has `"status": "ok"`, and contains all required fields/item IDs, then reply `DONE`.
