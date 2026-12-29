"""Automated validity (G1-G8) and dual-factor anti-copy checks."""
from cinecodebench.gates.anticopy import (
    AntiCopyResult,
    DirectReuseDetector,
    RasterFingerprint,
    audit_adaptation_anticopy,
    audit_recreation_anticopy,
    texture_paste_check,
)
from cinecodebench.gates.program import (
    DEFAULT_THRESHOLDS,
    ffprobe_video,
    reference_baseline_stats,
    run_program_gates,
)

__all__ = [
    "AntiCopyResult",
    "DEFAULT_THRESHOLDS",
    "DirectReuseDetector",
    "RasterFingerprint",
    "audit_adaptation_anticopy",
    "audit_recreation_anticopy",
    "ffprobe_video",
    "reference_baseline_stats",
    "run_program_gates",
    "texture_paste_check",
]
