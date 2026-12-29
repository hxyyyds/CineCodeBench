"""Host-side Visual Craft (Vis) judge using position-swapped averaging (Appendix D)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from cinecodebench import PROMPTS_DIR
from cinecodebench.judge.llm_client import JudgeClient, encode_image_b64, parse_json_object

VALID_TIERS: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0)


def snap_quality_tier(value: Any, tol: float = 0.05) -> float | None:
    """Snap a numeric rating to ``{0.00, 0.25, 0.50, 0.75, 1.00}`` within tolerance."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    for tier in VALID_TIERS:
        if abs(v - tier) <= tol:
            return tier
    return None


def validate_vis_response(obj: dict[str, Any] | None) -> bool:
    """Validate a single Vis judge pass JSON response."""
    if not isinstance(obj, dict):
        return False
    if snap_quality_tier(obj.get("final_score")) is None:
        return False
    notes = obj.get("sub_notes")
    return isinstance(notes, dict) and bool(notes)


def render_vis_prompt(tier: str, order: str) -> str:
    """Load the Vis prompt for recreation (T0/T1) or adaptation (T2) and apply order wording."""
    mode = "adaptation" if tier.upper() == "T2" else "recreation"
    template_path = PROMPTS_DIR / "judge" / "vis" / f"{mode}.md"
    template = template_path.read_text(encoding="utf-8")
    if order == "ref_first":
        return (
            template.replace("{img1_desc}", "the reference video")
            .replace("{img2_desc}", "the candidate video")
            .replace("{zoom_desc}", "Left = Reference, Right = Candidate")
        )
    if order == "cand_first":
        return (
            template.replace("{img1_desc}", "the candidate video")
            .replace("{img2_desc}", "the reference video")
            .replace("{zoom_desc}", "Left = Candidate, Right = Reference")
        )
    raise ValueError(f"Unknown Vis order: {order!r}")


def _run_vis_pass(
    client: JudgeClient,
    tier: str,
    order: str,
    images: list[Path],
    *,
    max_attempts: int = 3,
) -> tuple[dict[str, Any], dict[str, Any]]:
    content: list[dict[str, Any]] = [{"type": "text", "text": render_vis_prompt(tier, order)}]
    for idx, img_path in enumerate(images, start=1):
        mime, b64 = encode_image_b64(img_path, max_side=2048, quality=88)
        content.append({"type": "text", "text": f"Image {idx}"})
        content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})

    last_raw = ""
    for att in range(max_attempts):
        msg, usage = client.chat_stream([{"role": "user", "content": content}], timeout_s=180)
        raw = str(msg.get("content") or "")
        last_raw = raw
        parsed = parse_json_object(raw)
        if parsed is not None and validate_vis_response(parsed):
            return parsed, usage
        time.sleep(2 * (att + 1))
    raise RuntimeError(f"Invalid Vis judge response after {max_attempts} attempts: {last_raw[:200]}")


def evaluate_vis(
    client: JudgeClient,
    *,
    tier: str,
    media_paths: dict[str, Path],
    anchors_dir: Path | None = None,
) -> dict[str, Any]:
    """Run both ``ref_first`` and ``cand_first`` Vis passes and return their average score."""
    imgs_ref_first = [media_paths["ref_grid"], media_paths["cand_grid"], media_paths["zoom_ref_left"]]
    imgs_cand_first = [media_paths["cand_grid"], media_paths["ref_grid"], media_paths["zoom_cand_left"]]

    if tier.upper() == "T2" and anchors_dir is not None and anchors_dir.is_dir():
        anchors = [p for name in ("anchor_01.png", "anchor_02.png") if (p := anchors_dir / name).is_file()]
        imgs_ref_first = imgs_ref_first + anchors
        imgs_cand_first = imgs_cand_first + anchors

    pass1, usage1 = _run_vis_pass(client, tier, "ref_first", imgs_ref_first)
    pass2, usage2 = _run_vis_pass(client, tier, "cand_first", imgs_cand_first)
    s1 = snap_quality_tier(pass1["final_score"])
    s2 = snap_quality_tier(pass2["final_score"])
    assert s1 is not None and s2 is not None

    return {
        "status": "ok",
        "dimension": "Vis",
        "score": round(0.5 * (s1 + s2), 4),
        "pass_ref_first": {"score": s1, "sub_notes": pass1["sub_notes"], "usage": usage1},
        "pass_cand_first": {"score": s2, "sub_notes": pass2["sub_notes"], "usage": usage2},
    }
