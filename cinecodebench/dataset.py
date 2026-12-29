"""Dataset loading, path resolution, and objective structural complexity calculation."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cinecodebench import CHECKLIST_DIMS, TIERS

STRUCT_BASE_SCORE: dict[str, float] = {
    "shot": 14.0,
    "sequence": 28.0,
    "vfx": 40.0,
}

DIM_FILENAMES: dict[str, str] = {
    "Cam": "cam.json",
    "Cut": "cut.json",
    "VFX": "vfx.json",
    "Sem": "sem.json",
}


def compute_complexity_score(
    struct_type: str,
    n_shots: int,
    n_cam: int,
    n_vfx: int,
    duration_s: float,
) -> int:
    """Compute the deterministic 0-100 structural complexity score (Appendix A, Eq. 3)."""
    if struct_type not in STRUCT_BASE_SCORE:
        raise ValueError(f"Unknown structural type: {struct_type!r}")
    raw = (
        STRUCT_BASE_SCORE[struct_type]
        + min(22.0, 1.7 * float(n_shots))
        + min(18.0, 0.52 * float(n_cam))
        + min(12.0, 0.95 * float(n_vfx))
        + min(8.0, float(duration_s) / 7.5)
    )
    return int(round(min(100.0, raw)))


def complexity_band(score: int | float) -> str:
    """Map an integer complexity score onto Low (<65), Medium (65-79), or High (>=80)."""
    if score < 65:
        return "Low"
    if score < 80:
        return "Medium"
    return "High"


@dataclass(frozen=True)
class PackRecord:
    """Canonical metadata record for one CineCodeBench clip."""

    pack_id: str
    struct_type: str
    style: str
    scene: str
    shots: int
    duration_s: float
    complexity_score: int
    complexity_band: str
    has_assets: bool
    applicable_dims: tuple[str, ...]
    spec: dict[str, Any]
    source: dict[str, Any]
    pack_dir: Path

    @property
    def reference_video(self) -> Path:
        return self.pack_dir / "reference.mp4"

    @property
    def spec_path(self) -> Path:
        return self.pack_dir / "spec.json"

    def t0_prompt_path(self) -> Path:
        return self.pack_dir / "T0" / "prompt.txt"

    def t1_readme_path(self) -> Path:
        return self.pack_dir / "T1" / "README.md"

    def remix_dir(self) -> Path:
        return self.pack_dir / "T2" / "remix"

    def remix_spec_path(self) -> Path:
        return self.remix_dir() / "remix_spec.json"

    def anchors_dir(self) -> Path:
        return self.remix_dir() / "anchors"

    def assets_dir(self) -> Path:
        return self.remix_dir() / "assets"

    def checklist_dir(self, tier: str) -> Path:
        mode = "adaptation" if tier.upper() == "T2" else "recreation"
        return self.pack_dir / "checklists" / mode

    def checklist_path(self, tier: str, dim: str) -> Path:
        if dim not in DIM_FILENAMES:
            raise ValueError(f"Unknown checklist dimension: {dim!r}")
        return self.checklist_dir(tier) / DIM_FILENAMES[dim]


class BenchmarkDataset:
    """Reader for the released CineCodeBench dataset directory."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()
        self.manifest_path = self.root / "manifest.jsonl"
        self.packs_dir = self.root / "packs"
        if not self.manifest_path.is_file():
            raise FileNotFoundError(f"Dataset manifest not found: {self.manifest_path}")
        self._records: dict[str, PackRecord] = {}
        self._order: list[str] = []
        self._load_manifest()

    def _load_manifest(self) -> None:
        for line in self.manifest_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            pid = str(row["pack_id"])
            rec = PackRecord(
                pack_id=pid,
                struct_type=str(row["struct_type"]),
                style=str(row["style"]),
                scene=str(row["scene"]),
                shots=int(row["shots"]),
                duration_s=float(row["duration_s"]),
                complexity_score=int(row["complexity_score"]),
                complexity_band=str(row["complexity_band"]),
                has_assets=bool(row["has_assets"]),
                applicable_dims=tuple(row["applicable_dims"]),
                spec=dict(row["spec"]),
                source=dict(row.get("source") or {}),
                pack_dir=self.packs_dir / pid,
            )
            self._records[pid] = rec
            self._order.append(pid)

    def __len__(self) -> int:
        return len(self._order)

    def pack_ids(self) -> list[str]:
        return list(self._order)

    def get(self, pack_id: str) -> PackRecord:
        if pack_id not in self._records:
            raise KeyError(f"Unknown pack_id: {pack_id!r}")
        return self._records[pack_id]

    def iter_packs(self, pack_ids: list[str] | None = None) -> list[PackRecord]:
        ids = pack_ids if pack_ids is not None else self._order
        return [self.get(pid) for pid in ids]

    def load_checklist(self, pack_id: str, tier: str, dim: str) -> list[dict[str, Any]]:
        """Load raw checklist items for a (pack_id, tier, dim) triple."""
        fp = self.get(pack_id).checklist_path(tier, dim)
        if not fp.is_file():
            return []
        doc = json.loads(fp.read_text(encoding="utf-8"))
        return list(doc.get("checks") or [])

    def applicable_dims(self, pack_id: str, tier: str) -> list[str]:
        """Return applicable checklist dimensions present on disk for a (pack_id, tier)."""
        rec = self.get(pack_id)
        return [d for d in CHECKLIST_DIMS if rec.checklist_path(tier, d).is_file()]

    def list_tasks(
        self,
        tiers: tuple[str, ...] = TIERS,
        pack_ids: list[str] | None = None,
    ) -> list[tuple[str, str]]:
        """Return ordered (tier, pack_id) task tuples."""
        ids = pack_ids if pack_ids is not None else self._order
        return [(tier, pid) for tier in tiers for pid in ids]
