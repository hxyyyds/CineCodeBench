"""CineCodeBench: Official Evaluation Suite for Programmatic Video Recreation and Controlled Adaptation."""
from __future__ import annotations

from pathlib import Path

__version__ = "1.0.0"

TIERS: tuple[str, ...] = ("T0", "T1", "T2")
CHECKLIST_DIMS: tuple[str, ...] = ("Cam", "Cut", "VFX", "Sem")
QUALITY_DIMS: tuple[str, ...] = ("Vis", "Eng")
ALL_DIMS: tuple[str, ...] = CHECKLIST_DIMS + QUALITY_DIMS
SESSION_DIM_ORDER: tuple[str, ...] = ("VFX", "Cam", "Cut", "Sem", "Eng")
COMPLEXITY_BANDS: tuple[str, ...] = ("Low", "Medium", "High")

PACKAGE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_ROOT.parent
PROMPTS_DIR = REPO_ROOT / "prompts"
