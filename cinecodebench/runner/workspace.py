"""Candidate workspace assembly and task-instruction rendering for T0, T1, and T2."""
from __future__ import annotations

import shutil
from pathlib import Path

from cinecodebench import PROMPTS_DIR
from cinecodebench.dataset import PackRecord

DEFAULT_SANDBOX_ENV: dict[str, str] = {
    "FRONTEND_LIBS": "Three.js, PixiJS, D3, GSAP, Matter.js, p5.js, Paper.js, and simplex-noise",
    "ANIMATION_3D": "Blender (headless CLI) and Three.js / WebGL2",
    "FONTS": "Local system fonts (DejaVu, Liberation, Noto Sans, Noto CJK, Noto Color Emoji)",
    "HARDWARE": "8-core CPU Linux container, no GPU, offline (no internet)",
}


def render_candidate_instruction(tier: str, *, env_vars: dict[str, str] | None = None) -> str:
    """Render the exact agent task instruction for ``T0``, ``T1``, or ``T2``."""
    tier_u = tier.upper()
    if tier_u not in ("T0", "T1", "T2"):
        raise ValueError(f"Unsupported tier: {tier!r}")
    template = (PROMPTS_DIR / "candidate" / f"{tier_u.lower()}_instruction.md").read_text(encoding="utf-8")
    merged = dict(DEFAULT_SANDBOX_ENV)
    if env_vars:
        merged.update(env_vars)

    subs = {
        "{{TASK_PROMPT_PATH}}": "prompt.txt",
        "{{REFERENCE_VIDEO}}": "reference.mp4",
        "{{SPEC_PATH}}": "spec.json",
        "{{REMIX_DIR}}": "remix",
        "{{REMIX_SPEC_PATH}}": "remix/remix_spec.json",
        "{{OUTPUT_VIDEO}}": "out/video.mp4",
        "{{OUTPUT_SRC}}": "src/",
        "{{FRONTEND_LIBS}}": merged["FRONTEND_LIBS"],
        "{{ANIMATION_3D}}": merged["ANIMATION_3D"],
        "{{FONTS}}": merged["FONTS"],
        "{{HARDWARE}}": merged["HARDWARE"],
    }
    rendered = template
    for key, val in subs.items():
        rendered = rendered.replace(key, val)
    return rendered


def prepare_candidate_workspace(
    pack: PackRecord,
    tier: str,
    workspace_dir: Path,
    *,
    copy_media: bool = True,
) -> Path:
    """Assemble a clean candidate workspace containing ONLY agent-visible task inputs.

    Evaluation checklists are strictly excluded from the workspace.
    """
    tier_u = tier.upper()
    if workspace_dir.exists():
        shutil.rmtree(workspace_dir)
    workspace_dir.mkdir(parents=True, exist_ok=True)
    (workspace_dir / "out").mkdir()
    (workspace_dir / "src").mkdir()

    ref_dst = workspace_dir / "reference.mp4"
    if copy_media:
        shutil.copy2(pack.reference_video, ref_dst)
    else:
        ref_dst.symlink_to(pack.reference_video.resolve())

    shutil.copy2(pack.spec_path, workspace_dir / "spec.json")

    if tier_u == "T0":
        shutil.copy2(pack.t0_prompt_path(), workspace_dir / "prompt.txt")
    elif tier_u == "T1":
        shutil.copy2(pack.t1_readme_path(), workspace_dir / "README.md")
    elif tier_u == "T2":
        shutil.copytree(pack.remix_dir(), workspace_dir / "remix")
    else:
        raise ValueError(f"Unsupported tier: {tier!r}")

    (workspace_dir / "INSTRUCTION.md").write_text(render_candidate_instruction(tier_u), encoding="utf-8")
    return workspace_dir
