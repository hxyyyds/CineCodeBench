"""Unit tests for CineCodeBench scoring Equations (1)-(2) and complexity Equation (3)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from cinecodebench.dataset import BenchmarkDataset, complexity_band, compute_complexity_score
from cinecodebench.scoring import aggregate_agent, checklist_pass_rate, format_leaderboard_markdown, score_task


def test_score_task_continuous_and_strict() -> None:
    res = score_task(
        {"Cam": 1.0, "Cut": 0.5, "VFX": 1.0, "Sem": 1.0},
        vis=0.75,
        eng=1.0,
        valid=True,
    )
    assert math.isclose(res["Check"], 0.875)
    assert math.isclose(res["Check_strict"], 0.75)
    assert math.isclose(res["Qual"], 0.875)
    assert math.isclose(res["Overall"], math.sqrt(0.875 * 0.875))
    assert math.isclose(res["Strict"], math.sqrt(0.75 * 0.875))
    assert res["full_task_pass"] is False


def test_score_task_full_pass_and_invalid() -> None:
    full = score_task({"Cam": 1.0, "Sem": 1.0}, vis=1.0, eng=0.75, valid=True)
    assert full["full_task_pass"] is True
    assert math.isclose(full["Overall"], math.sqrt(0.875))
    assert math.isclose(full["Strict"], math.sqrt(0.875))

    failed = score_task({"Cam": 1.0, "Sem": 1.0}, vis=1.0, eng=1.0, valid=False)
    assert failed["valid"] is False
    assert failed["Overall"] == 0.0
    assert failed["Strict"] == 0.0
    assert failed["full_task_pass"] is False


def test_checklist_pass_rate() -> None:
    doc = {
        "status": "ok",
        "items": [
            {"id": "A-01", "verdict": "pass"},
            {"id": "A-02", "verdict": "fail"},
            {"id": "A-03", "verdict": "pass"},
            {"id": "A-04", "verdict": "pass"},
        ],
    }
    assert math.isclose(checklist_pass_rate(doc) or 0.0, 0.75)


def test_complexity_equation_and_bands() -> None:
    low_c = compute_complexity_score("shot", n_shots=1, n_cam=10, n_vfx=0, duration_s=15.0)
    assert low_c == round(14.0 + 1.7 + 5.2 + 0.0 + 2.0)
    assert complexity_band(low_c) == "Low"

    high_c = compute_complexity_score("vfx", n_shots=20, n_cam=50, n_vfx=20, duration_s=60.0)
    assert high_c == 100
    assert complexity_band(high_c) == "High"
    assert complexity_band(64) == "Low"
    assert complexity_band(65) == "Medium"
    assert complexity_band(79) == "Medium"
    assert complexity_band(80) == "High"


def _make_mini_dataset(tmp_path: Path) -> BenchmarkDataset:
    packs = [
        ("shot-001", "shot", "Low", 40, ["Cam", "Sem"]),
        ("vfx-002", "vfx", "High", 85, ["Cam", "Cut", "VFX", "Sem"]),
    ]
    rows = []
    for pid, stype, band, score, dims in packs:
        pdir = tmp_path / "packs" / pid
        for mode in ("recreation", "adaptation"):
            cdir = pdir / "checklists" / mode
            cdir.mkdir(parents=True)
            for d in dims:
                (cdir / f"{d.lower()}.json").write_text(
                    json.dumps({"dimension": d, "checks": [{"id": f"{d}-01", "when": "0-5s", "check": "x", "how": "y"}]}),
                    encoding="utf-8",
                )
        rows.append(
            {
                "pack_id": pid,
                "struct_type": stype,
                "style": "flat_vector",
                "scene": "explainer",
                "shots": 1 if stype == "shot" else 10,
                "duration_s": 20.0,
                "complexity_score": score,
                "complexity_band": band,
                "has_assets": False,
                "applicable_dims": dims,
                "spec": {"width": 1280, "height": 720, "fps": 30, "duration_s": 20.0, "max_duration_s": 25.0, "deliverables": ["out/video.mp4", "src/"]},
                "source": {},
            }
        )
    (tmp_path / "manifest.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return BenchmarkDataset(tmp_path)


def test_aggregate_agent_fixed_denominator(tmp_path: Path) -> None:
    ds = _make_mini_dataset(tmp_path)
    results = {
        ("T0", "shot-001"): score_task({"Cam": 1.0, "Sem": 1.0}, vis=1.0, eng=1.0, valid=True),
        ("T0", "vfx-002"): score_task({}, vis=None, eng=None, valid=False),
    }
    agg = aggregate_agent(ds, results, tiers=("T0",))
    # Fixed denominator over 2 clips for Cam/Sem/Vis/Eng (avg = 50.0) and 1 applicable clip for Cut/VFX (0.0)
    assert agg["macro"]["valid"] == 1
    assert math.isclose(agg["macro"]["Overall"], 50.0)
    assert math.isclose(agg["macro"]["dims"]["Cam"], 50.0)
    assert math.isclose(agg["macro"]["dims"]["VFX"], 0.0)
    assert math.isclose(agg["complexity_bands"]["Low"]["Overall"], 100.0)
    assert math.isclose(agg["complexity_bands"]["High"]["Overall"], 0.0)
    md = format_leaderboard_markdown({"TestAgent": agg})
    assert "TestAgent" in md and "50.0" in md
