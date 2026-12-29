"""Scoring and leaderboard aggregation matching CineCodeBench Equations (1)-(2)."""
from __future__ import annotations

import math
from typing import Any

from cinecodebench import ALL_DIMS, CHECKLIST_DIMS, COMPLEXITY_BANDS, TIERS
from cinecodebench.dataset import BenchmarkDataset


def checklist_pass_rate(result_doc: dict[str, Any]) -> float | None:
    """Compute binary pass rate ``s_d in [0, 1]`` from a validated checklist result JSON."""
    items = result_doc.get("items")
    if not isinstance(items, list) or not items:
        return None
    passed = sum(1 for it in items if str(it.get("verdict") or "").lower() == "pass")
    return passed / float(len(items))


def score_task(
    dim_scores: dict[str, float | None],
    *,
    vis: float | None,
    eng: float | None,
    valid: bool = True,
) -> dict[str, Any]:
    """Compute continuous Overall, dimension-level Strict, and full-task pass for one task (0-1 scale)."""
    if not valid:
        return {
            "valid": False,
            "Check": 0.0,
            "Check_strict": 0.0,
            "Qual": 0.0,
            "Overall": 0.0,
            "Strict": 0.0,
            "full_task_pass": False,
            "dims": {d: 0.0 for d in ALL_DIMS if d in dim_scores or d in ("Vis", "Eng")},
            "dims_strict": {d: 0.0 for d in CHECKLIST_DIMS if d in dim_scores},
        }

    applicable = [d for d in CHECKLIST_DIMS if dim_scores.get(d) is not None]
    if not applicable or vis is None or eng is None:
        raise ValueError("Valid task requires non-empty applicable checklist scores plus Vis and Eng.")

    rates = {d: float(dim_scores[d]) for d in applicable}  # type: ignore[arg-type]
    strict_flags = {d: (1.0 if rates[d] >= 1.0 - 1e-9 else 0.0) for d in applicable}

    check = sum(rates.values()) / float(len(applicable))
    check_strict = sum(strict_flags.values()) / float(len(applicable))
    qual = 0.5 * (float(vis) + float(eng))
    overall = math.sqrt(max(0.0, check) * max(0.0, qual))
    strict = math.sqrt(max(0.0, check_strict) * max(0.0, qual))

    dims_all: dict[str, float] = dict(rates)
    dims_all["Vis"] = float(vis)
    dims_all["Eng"] = float(eng)

    return {
        "valid": True,
        "Check": check,
        "Check_strict": check_strict,
        "Qual": qual,
        "Overall": overall,
        "Strict": strict,
        "full_task_pass": all(v >= 1.0 for v in strict_flags.values()),
        "dims": dims_all,
        "dims_strict": strict_flags,
    }


def aggregate_agent(
    dataset: BenchmarkDataset,
    task_results: dict[tuple[str, str], dict[str, Any]],
    *,
    tiers: tuple[str, ...] = TIERS,
) -> dict[str, Any]:
    """Aggregate per-task scores into tier, 3-tier macro, 6-dimension, and complexity-band metrics (0-100 scale).

    Per-dimension averages use the fixed-applicable denominator (counting undelivered or gate-failed
    tasks as 0.0), matching the official CineCodeBench leaderboard protocol.
    """
    pack_ids = dataset.pack_ids()
    n_clips = len(pack_ids)
    tier_summaries: dict[str, Any] = {}
    valid_total = 0

    for tier in tiers:
        ov_vals: list[float] = []
        st_vals: list[float] = []
        full_pass = 0
        valid_tier = 0
        dim_fixed_vals: dict[str, list[float]] = {d: [] for d in ALL_DIMS}
        dim_strict_vals: dict[str, list[float]] = {d: [] for d in CHECKLIST_DIMS}

        for pid in pack_ids:
            app_dims = dataset.applicable_dims(pid, tier)
            rec = task_results.get((tier, pid))
            if rec is None or not rec.get("valid"):
                ov_vals.append(0.0)
                st_vals.append(0.0)
                for d in app_dims:
                    dim_fixed_vals[d].append(0.0)
                    dim_strict_vals[d].append(0.0)
                dim_fixed_vals["Vis"].append(0.0)
                dim_fixed_vals["Eng"].append(0.0)
                continue

            valid_tier += 1
            ov_vals.append(float(rec["Overall"]) * 100.0)
            st_vals.append(float(rec["Strict"]) * 100.0)
            if rec.get("full_task_pass"):
                full_pass += 1
            for d in app_dims:
                dim_fixed_vals[d].append(float(rec["dims"][d]) * 100.0)
                dim_strict_vals[d].append(float(rec["dims_strict"][d]) * 100.0)
            dim_fixed_vals["Vis"].append(float(rec["dims"]["Vis"]) * 100.0)
            dim_fixed_vals["Eng"].append(float(rec["dims"]["Eng"]) * 100.0)

        valid_total += valid_tier
        tier_summaries[tier] = {
            "valid": valid_tier,
            "total": n_clips,
            "Overall": sum(ov_vals) / max(n_clips, 1),
            "Strict": sum(st_vals) / max(n_clips, 1),
            "full_task_pass_pct": 100.0 * full_pass / max(n_clips, 1),
            "full_task_pass_count": full_pass,
            "dims": {d: (sum(v) / len(v) if v else 0.0) for d, v in dim_fixed_vals.items()},
            "dims_strict": {d: (sum(v) / len(v) if v else 0.0) for d, v in dim_strict_vals.items()},
        }

    n_tiers = max(len(tiers), 1)
    macro = {
        "valid": valid_total,
        "total": n_clips * len(tiers),
        "Overall": sum(tier_summaries[t]["Overall"] for t in tiers) / n_tiers,
        "Strict": sum(tier_summaries[t]["Strict"] for t in tiers) / n_tiers,
        "full_task_pass_pct": sum(tier_summaries[t]["full_task_pass_pct"] for t in tiers) / n_tiers,
        "full_task_pass_count": sum(tier_summaries[t]["full_task_pass_count"] for t in tiers),
        "dims": {
            d: sum(tier_summaries[t]["dims"][d] for t in tiers) / n_tiers for d in ALL_DIMS
        },
        "dims_strict": {
            d: sum(tier_summaries[t]["dims_strict"][d] for t in tiers) / n_tiers for d in CHECKLIST_DIMS
        },
    }

    # Structural complexity bands (Low / Medium / High)
    by_band: dict[str, dict[str, float]] = {}
    for band in COMPLEXITY_BANDS:
        band_pids = [pid for pid in pack_ids if dataset.get(pid).complexity_band == band]
        if not band_pids:
            continue
        ov_b = [
            float((task_results.get((t, pid)) or {}).get("Overall", 0.0)) * 100.0
            for t in tiers
            for pid in band_pids
        ]
        st_b = [
            float((task_results.get((t, pid)) or {}).get("Strict", 0.0)) * 100.0
            for t in tiers
            for pid in band_pids
        ]
        by_band[band] = {
            "n_clips": len(band_pids),
            "Overall": sum(ov_b) / len(ov_b),
            "Strict": sum(st_b) / len(st_b),
        }

    return {"tiers": tier_summaries, "macro": macro, "complexity_bands": by_band}


def format_leaderboard_markdown(agent_summaries: dict[str, dict[str, Any]]) -> str:
    """Format continuous and strict leaderboards as Markdown tables."""
    ranked = sorted(agent_summaries.items(), key=lambda kv: kv[1]["macro"]["Overall"], reverse=True)
    lines = [
        "### Continuous Scoring (0-100)",
        "",
        "| Agent | Valid | Cam | Cut | VFX | Sem | Vis | Eng | T0 | T1 | T2 | Overall |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, s in ranked:
        m = s["macro"]
        d = m["dims"]
        t = s["tiers"]
        t0 = t.get("T0", {}).get("Overall", 0.0)
        t1 = t.get("T1", {}).get("Overall", 0.0)
        t2 = t.get("T2", {}).get("Overall", 0.0)
        lines.append(
            f"| {name} | {m['valid']} | {d['Cam']:.1f} | {d['Cut']:.1f} | {d['VFX']:.1f} | "
            f"{d['Sem']:.1f} | {d['Vis']:.1f} | {d['Eng']:.1f} | {t0:.1f} | {t1:.1f} | {t2:.1f} | **{m['Overall']:.1f}** |"
        )

    lines.extend(
        [
            "",
            "### Dimension-Level Strict Scoring (0-100)",
            "",
            "| Agent | Valid | Cam_0/1 | Cut_0/1 | VFX_0/1 | Sem_0/1 | Vis | Eng | T0 | T1 | T2 | Strict | Full-Task |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name, s in ranked:
        m = s["macro"]
        ds = m["dims_strict"]
        d = m["dims"]
        t = s["tiers"]
        t0 = t.get("T0", {}).get("Strict", 0.0)
        t1 = t.get("T1", {}).get("Strict", 0.0)
        t2 = t.get("T2", {}).get("Strict", 0.0)
        lines.append(
            f"| {name} | {m['valid']} | {ds['Cam']:.1f} | {ds['Cut']:.1f} | {ds['VFX']:.1f} | "
            f"{ds['Sem']:.1f} | {d['Vis']:.1f} | {d['Eng']:.1f} | {t0:.1f} | {t1:.1f} | {t2:.1f} | "
            f"**{m['Strict']:.1f}** | {m['full_task_pass_pct']:.1f}% |"
        )
    return "\n".join(lines) + "\n"
