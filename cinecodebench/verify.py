"""Deterministic six-check dataset integrity verifier (Appendix E)."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from cinecodebench import CHECKLIST_DIMS
from cinecodebench.dataset import BenchmarkDataset, complexity_band, compute_complexity_score
from cinecodebench.gates.program import ffprobe_video
from cinecodebench.sanitize import sanitize_checklist_items

PLACEHOLDER_RE = re.compile(r"(\[DELETE\]|\bTODO\b|\bTBD\b|\bFIXME\b|\bN/A_PLACEHOLDER\b)")
FORBIDDEN_PUBLIC_FILENAMES = ("cam.json", "cut.json", "vfx.json", "sem.json")


def verify_dataset(dataset_root: Path | str, *, check_media: bool = True) -> dict[str, Any]:
    """Run all six deterministic verification checks across the released CineCodeBench dataset."""
    ds = BenchmarkDataset(dataset_root)
    errors: list[str] = []
    counts: Counter[str] = Counter()

    for pack in ds.iter_packs():
        pid = pack.pack_id
        counts["packs"] += 1

        # 1. Schema validation & media readability
        for req_path in (
            pack.reference_video,
            pack.spec_path,
            pack.t0_prompt_path(),
            pack.t1_readme_path(),
            pack.remix_spec_path(),
            pack.anchors_dir() / "anchor_01.png",
            pack.anchors_dir() / "anchor_02.png",
        ):
            if not req_path.is_file() or req_path.stat().st_size == 0:
                errors.append(f"[Check 1] Missing or empty file: {req_path}")

        spec = json.loads(pack.spec_path.read_text(encoding="utf-8"))
        for key in ("width", "height", "fps", "duration_s", "max_duration_s", "deliverables"):
            if key not in spec:
                errors.append(f"[Check 1] {pid} spec.json missing key {key!r}")

        # Verify Eq. (3) complexity score matches manifest
        n_cam = len(ds.load_checklist(pid, "T0", "Cam"))
        n_vfx = len(ds.load_checklist(pid, "T0", "VFX"))
        calc_c = compute_complexity_score(pack.struct_type, pack.shots, n_cam, n_vfx, pack.duration_s)
        if calc_c != pack.complexity_score or complexity_band(calc_c) != pack.complexity_band:
            errors.append(
                f"[Check 1] {pid} complexity mismatch: manifest=({pack.complexity_score},{pack.complexity_band}) "
                f"vs computed=({calc_c},{complexity_band(calc_c)})"
            )

        # 2 & 3. Falsifiability, placeholder screening, prompt integrity, and blind sanitizer check
        prompt_text = pack.t0_prompt_path().read_text(encoding="utf-8")
        if len(prompt_text.strip()) < 100:
            errors.append(f"[Check 3] {pid} T0/prompt.txt too short ({len(prompt_text)} chars)")
        if PLACEHOLDER_RE.search(prompt_text):
            errors.append(f"[Check 2] {pid} placeholder token in T0/prompt.txt")

        remix_spec = json.loads(pack.remix_spec_path().read_text(encoding="utf-8"))
        if PLACEHOLDER_RE.search(json.dumps(remix_spec, ensure_ascii=False)):
            errors.append(f"[Check 2] {pid} placeholder token in remix_spec.json")

        rec_ids: dict[str, set[str]] = {}
        for mode, tier in (("recreation", "T0"), ("adaptation", "T2")):
            for dim in CHECKLIST_DIMS:
                fp = pack.checklist_path(tier, dim)
                if not fp.is_file():
                    continue
                doc = json.loads(fp.read_text(encoding="utf-8"))
                checks = doc.get("checks") or []
                if not checks:
                    errors.append(f"[Check 1] {pid} {mode}/{dim} empty checks list")
                    continue
                if doc.get("dimension") != dim:
                    errors.append(f"[Check 1] {pid} {mode}/{dim} dimension field={doc.get('dimension')!r}")

                ids = [str(c.get("id") or "") for c in checks]
                if len(ids) != len(set(ids)):
                    errors.append(f"[Check 1] {pid} {mode}/{dim} duplicate check IDs")

                for item in checks:
                    cid = item.get("id")
                    for fld in ("when", "check", "how"):
                        val = str(item.get(fld) or "").strip()
                        if not val:
                            errors.append(f"[Check 2] {pid} {mode}/{dim}:{cid} empty {fld}")
                        if PLACEHOLDER_RE.search(val):
                            errors.append(f"[Check 2] {pid} {mode}/{dim}:{cid} placeholder in {fld}")
                    counts[f"checks_{mode}"] += 1
                    counts[f"checks_{mode}_{dim}"] += 1

                # Assert blind sanitizer succeeds with zero metadata leakage
                try:
                    sanitize_checklist_items(checks, dim)
                except AssertionError as exc:
                    errors.append(f"[Check 5] {pid} {mode}/{dim} sanitizer failed: {exc}")

                if mode == "recreation":
                    rec_ids[dim] = set(ids)
                else:
                    # 4. T2 parity validation
                    if dim in ("Cam", "Cut") and len(ids) != len(rec_ids.get(dim, set())):
                        errors.append(f"[Check 4] {pid} T2/{dim} count mismatch vs recreation")
                    if dim == "VFX" and len(ids) not in (len(rec_ids.get(dim, set())), len(rec_ids.get(dim, set())) - 1):
                        errors.append(f"[Check 4] {pid} T2/VFX count mismatch vs recreation")
                    for item in checks:
                        sid = item.get("source_id")
                        if sid and sid not in rec_ids.get(dim, set()):
                            errors.append(f"[Check 4] {pid} T2/{dim}:{item.get('id')} dangling source_id={sid}")

        # 5. Cross-tier leakage screening in agent-visible directories
        for pub_dir in (pack.pack_dir / "T0", pack.pack_dir / "T1", pack.pack_dir / "T2"):
            for f in pub_dir.rglob("*"):
                if f.is_file() and f.name.lower() in FORBIDDEN_PUBLIC_FILENAMES:
                    errors.append(f"[Check 5] Checklist file leaked into agent input dir: {f}")

        # 6. End-to-end reference media decodability & valid spec bounds
        if check_media:
            probe = ffprobe_video(pack.reference_video)
            if not probe or probe.get("frames", 0) <= 0 or probe.get("duration", 0.0) <= 0.0:
                errors.append(f"[Check 6] {pid} unreadable reference.mp4")

    return {
        "pass": not errors,
        "n_errors": len(errors),
        "errors": errors[:50],
        "counts": dict(counts),
    }
