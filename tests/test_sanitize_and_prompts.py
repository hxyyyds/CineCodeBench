"""Unit tests for blind judge metadata sanitization, prompt rendering, and result validation."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from cinecodebench import PROMPTS_DIR
from cinecodebench.judge.session_judge import build_master_prompt, render_dimension_prompt, validate_dimension_result
from cinecodebench.judge.vis_judge import render_vis_prompt
from cinecodebench.runner.workspace import render_candidate_instruction
from cinecodebench.sanitize import FORBIDDEN_JUDGE_KEYS, assert_sanitized_items, sanitize_checklist_items


def test_sanitize_strips_all_authoring_metadata() -> None:
    raw = [
        {
            "id": "S1-01",
            "group": "S1",
            "when": "0.0-5.0 s",
            "junction": None,
            "check": "Exact title appears cleanly.",
            "how": "Inspect frame at 2.0 s.",
            "ref_at": [1.0, 3.0],
            "source_id": "S1-01",
            "origin": "base",
            "delta_source": "copy_replacements",
            "basis": "internal note",
            "req": "internal req",
            "family": "F1",
            "subtype": "composition",
        }
    ]
    san_sem = sanitize_checklist_items(raw, "Sem")
    assert set(san_sem[0].keys()) == {"id", "group", "when", "check", "how"}
    assert not (set(san_sem[0].keys()) & FORBIDDEN_JUDGE_KEYS)

    # Non-Sem dimensions must drop `group` too
    san_cam = sanitize_checklist_items(raw, "Cam")
    assert set(san_cam[0].keys()) == {"id", "when", "check", "how"}


def test_assert_sanitized_rejects_leaked_key() -> None:
    with pytest.raises(AssertionError, match="Leaked forbidden metadata"):
        assert_sanitized_items([{"id": "A-01", "when": "0-1s", "check": "x", "ref_at": 0.5}], "Cam")


def test_all_prompts_render_cleanly() -> None:
    cjk_re = re.compile(r"[\u4e00-\u9fff]")
    placeholder_re = re.compile(r"(\bTODO\b|\bTBD\b|\bFIXME\b|\[DELETE\])")

    for path in sorted(PROMPTS_DIR.rglob("*")):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        assert text.strip(), f"Empty prompt file: {path}"
        assert not cjk_re.search(text), f"Unexpected CJK in {path}"
        assert not placeholder_re.search(text), f"Placeholder in {path}: {placeholder_re.findall(text)}"

    for tier in ("T0", "T1", "T2"):
        inst = render_candidate_instruction(tier)
        assert "{{" not in inst
        vis_p = render_vis_prompt(tier, "ref_first")
        assert "{img1_desc}" not in vis_p

    sample = [{"id": "A-01", "when": "0-2s", "check": "Camera dollies in.", "how": "Compare 0.5s vs 1.5s.", "ref_at": 1.0}]
    dim_p = render_dimension_prompt("Cam", "T2", sample, has_assets=True)
    assert "{{" not in dim_p
    assert "ref_at" not in dim_p
    assert "T0" not in dim_p and "T1" not in dim_p and "T2" not in dim_p

    master = build_master_prompt(["VFX", "Cam", "Cut", "Sem", "Eng"], is_adaptation=True, has_assets=True)
    assert "{{" not in master
    assert "prompts/vfx.md" in master and "result_Eng.json" in master


def test_validate_dimension_result(tmp_path: Path) -> None:
    chk = tmp_path / "result_Cam.json"
    chk.write_text(
        json.dumps({"status": "ok", "items": [{"id": "A-01", "verdict": "pass", "t": [1.0], "note": "ok"}]}),
        encoding="utf-8",
    )
    ok, _ = validate_dimension_result("Cam", chk, ["A-01"])
    assert ok

    ok_missing, err = validate_dimension_result("Cam", chk, ["A-01", "A-02"])
    assert not ok_missing and "missing_ids" in err

    eng = tmp_path / "result_Eng.json"
    eng.write_text(
        json.dumps(
            {
                "status": "ok",
                "diagnostics": {
                    "render_artifacts": {"level": "none", "t": [], "note": "clean"},
                    "layout_clipping": {"level": "none", "t": [], "note": "clean"},
                    "static_slideshow": {"level": "none", "t": [], "note": "clean"},
                    "temporal_stability": {"level": "none", "t": [], "note": "clean"},
                    "cut_hygiene": {"level": "none", "t": [], "note": "clean"},
                },
                "engineering_tier": 1.0,
                "final_score": 1.0,
            }
        ),
        encoding="utf-8",
    )
    ok_eng, err_eng = validate_dimension_result("Eng", eng)
    assert ok_eng, err_eng
