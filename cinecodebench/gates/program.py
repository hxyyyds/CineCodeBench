"""Deterministic program validity checks G1-G8 (Appendix D).

Any failed check invalidates the run and assigns a score of 0.0:
  - G1_deliverables : Rendered video exists and is non-empty; when ``src`` (or an archive)
                      is provided, contains at least one editable source file (symlink-safe).
  - G2_decodable    : ``ffprobe`` reads a video stream and full ``ffmpeg`` decode succeeds.
  - G3_codec        : Video stream uses H.264.
  - G4_resolution   : Exact ``(width, height)`` matches ``spec.json``.
  - G5_fps          : Frame rate within ``+/- 0.05`` of ``spec.json``.
  - G6_duration     : ``|duration - duration_s| <= max(0.5 s, 5%)`` and ``<= max_duration_s``.
  - G7_black        : Total black-frame duration within reference-calibrated upper bound.
  - G8_freeze       : Longest static freeze span within reference-calibrated upper bound.
"""
from __future__ import annotations

import json
import re
import subprocess
import tarfile
from pathlib import Path
from typing import Any

SRC_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".js",
        ".mjs",
        ".cjs",
        ".ts",
        ".tsx",
        ".jsx",
        ".html",
        ".css",
        ".py",
        ".json",
        ".glsl",
        ".frag",
        ".vert",
        ".sh",
        ".svg",
    }
)

DEFAULT_THRESHOLDS: dict[str, float] = {
    "fps_tol": 0.05,
    "dur_abs": 0.5,
    "dur_rel": 0.05,
    "black_abs": 3.0,
    "black_rel": 0.10,
    "black_frac": 0.50,
    "freeze_abs_slack": 5.0,
    "freeze_rel_slack": 0.20,
    "freeze_frac": 0.50,
    "freeze_abs": 10.0,
    "black_pix": 0.05,
    "black_pic": 0.999,
    "freeze_noise": 0.001,
    "freeze_min": 2.0,
}


def ffprobe_video(video: Path) -> dict[str, Any]:
    """Probe codec, resolution, frame rate, frame count, and duration via ``ffprobe``."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_packets",
            "-show_entries",
            "stream=codec_name,width,height,avg_frame_rate,r_frame_rate,nb_read_packets:format=duration",
            "-of",
            "json",
            str(video),
        ],
        capture_output=True,
        text=True,
    )
    payload = json.loads(proc.stdout or "{}")
    streams = payload.get("streams") or []
    if not streams:
        return {}
    stream = streams[0]

    def _parse_rate(expr: str) -> float:
        try:
            num, den = expr.split("/")
            return float(num) / float(den) if float(den) else 0.0
        except Exception:
            return 0.0

    fps = _parse_rate(stream.get("avg_frame_rate") or "0/1")
    if fps <= 0.0 or fps > 1000.0:
        fps = _parse_rate(stream.get("r_frame_rate") or "0/1")
    return {
        "codec": stream.get("codec_name"),
        "width": int(stream.get("width") or 0),
        "height": int(stream.get("height") or 0),
        "fps": fps,
        "frames": int(stream.get("nb_read_packets") or 0),
        "duration": float((payload.get("format") or {}).get("duration") or 0.0),
    }


def detect_black_and_freeze(
    video: Path,
    duration_s: float,
    thresholds: dict[str, float] = DEFAULT_THRESHOLDS,
) -> tuple[list[tuple[float, float]], list[tuple[float, float]], str]:
    """Decode the full video stream once to detect black frames, freezes, and fatal errors."""
    vf = (
        f"blackdetect=d=0.5:pix_th={thresholds['black_pix']}:pic_th={thresholds['black_pic']},"
        f"freezedetect=n={thresholds['freeze_noise']}:d={thresholds['freeze_min']}"
    )
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-v", "info", "-i", str(video), "-vf", vf, "-an", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    err = proc.stderr
    blacks = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", err)]
    freezes = [(s, ends[i] if i < len(ends) else duration_s) for i, s in enumerate(starts)]
    fatal = "" if proc.returncode == 0 else err[-400:]
    return blacks, freezes, fatal


def reference_baseline_stats(reference: Path) -> dict[str, float]:
    """Compute reference black-frame total and longest static freeze for adaptive G7/G8 bounds."""
    probe = ffprobe_video(reference)
    if not probe:
        return {}
    blacks, freezes, _ = detect_black_and_freeze(reference, probe["duration"])
    return {
        "black_total": sum(b - a for a, b in blacks),
        "longest_freeze": max((b - a for a, b in freezes), default=0.0),
        "duration": float(probe["duration"]),
    }


def _has_valid_sources(src: Path) -> tuple[bool, str]:
    """Verify editable source files exist (symlink-safe directory or tar archive)."""
    if src.is_dir():
        root = src.resolve()
        for f in src.rglob("*"):
            if "node_modules" in f.parts or f.is_symlink():
                continue
            try:
                f.resolve().relative_to(root)
            except ValueError:
                continue
            if f.is_file() and f.suffix.lower() in SRC_EXTENSIONS and f.stat().st_size > 0:
                return True, "valid source directory"
        return False, "source directory contains no editable source files"

    if src.is_file() and src.name.endswith((".tar.gz", ".tgz", ".tar")):
        try:
            with tarfile.open(src, "r:*") as tf:
                for member in tf.getmembers():
                    if not member.isfile() or member.issym() or member.islnk():
                        continue
                    parts = Path(member.name).parts
                    if ".." in parts or "node_modules" in parts:
                        continue
                    if Path(member.name).suffix.lower() in SRC_EXTENSIONS and member.size > 0:
                        return True, "valid source archive"
            return False, "source archive contains no editable source files"
        except (tarfile.TarError, OSError) as exc:
            return False, f"unreadable source archive: {exc}"

    return False, "missing source directory or archive"


def run_program_gates(
    video: Path,
    spec: dict[str, Any],
    *,
    src: Path | None = None,
    reference: Path | None = None,
    ref_baseline: dict[str, float] | None = None,
    thresholds: dict[str, float] = DEFAULT_THRESHOLDS,
) -> dict[str, Any]:
    """Run all eight deterministic program checks (G1-G8) on a candidate delivery."""
    items: dict[str, dict[str, Any]] = {}

    def _put(key: str, passed: bool, note: str) -> None:
        items[key] = {"pass": bool(passed), "note": note}

    has_video = video.is_file() and video.stat().st_size > 0
    if src is not None:
        src_ok, src_note = _has_valid_sources(src)
        _put(
            "G1_deliverables",
            has_video and src_ok,
            f"video={'present' if has_video else 'missing'}; src={src_note}",
        )
    else:
        _put("G1_deliverables", has_video, "video=present" if has_video else "video=missing")

    probe = ffprobe_video(video) if has_video else {}
    if not probe:
        _put("G2_decodable", False, "ffprobe could not read a video stream")
        return {"pass": False, "items": items, "probe": probe, "thresholds": thresholds}

    blacks, freezes, fatal = detect_black_and_freeze(video, probe["duration"], thresholds=thresholds)
    _put("G2_decodable", (not fatal) and probe["frames"] > 0, fatal[:200] or f"{probe['frames']} frames")
    _put("G3_codec", probe["codec"] == "h264", f"codec={probe['codec']}")

    exp_w, exp_h = int(spec.get("width") or 0), int(spec.get("height") or 0)
    _put(
        "G4_resolution",
        (probe["width"], probe["height"]) == (exp_w, exp_h),
        f"{probe['width']}x{probe['height']} vs spec {exp_w}x{exp_h}",
    )

    exp_fps = float(spec.get("fps") or 0.0)
    _put(
        "G5_fps",
        abs(probe["fps"] - exp_fps) <= thresholds["fps_tol"],
        f"fps={probe['fps']:.3f} vs spec {exp_fps}",
    )

    target_dur = float(spec.get("duration_s") or 0.0)
    dur_tol = max(thresholds["dur_abs"], thresholds["dur_rel"] * target_dur)
    max_dur = float(spec.get("max_duration_s") or 1e9)
    _put(
        "G6_duration",
        abs(probe["duration"] - target_dur) <= dur_tol and probe["duration"] <= max_dur,
        f"{probe['duration']:.2f}s vs spec {target_dur:.2f}s (+/-{dur_tol:.2f}s, max {max_dur:.2f}s)",
    )

    dur_safe = max(probe["duration"], 1e-6)
    if ref_baseline is None and reference is not None and reference.is_file():
        ref_baseline = reference_baseline_stats(reference)

    total_black = sum(b - a for a, b in blacks)
    longest_freeze = max((b - a for a, b in freezes), default=0.0)
    if ref_baseline:
        black_limit = ref_baseline["black_total"] + max(thresholds["black_abs"], thresholds["black_rel"] * dur_safe)
        freeze_limit = ref_baseline["longest_freeze"] + max(
            thresholds["freeze_abs_slack"], thresholds["freeze_rel_slack"] * dur_safe
        )
        _put(
            "G7_black",
            total_black <= black_limit,
            f"black={total_black:.2f}s <= limit {black_limit:.2f}s (ref {ref_baseline['black_total']:.2f}s)",
        )
        _put(
            "G8_freeze",
            longest_freeze <= freeze_limit,
            f"longest_freeze={longest_freeze:.2f}s <= limit {freeze_limit:.2f}s (ref {ref_baseline['longest_freeze']:.2f}s)",
        )
    else:
        _put(
            "G7_black",
            total_black <= thresholds["black_frac"] * dur_safe,
            f"black={total_black:.2f}s (limit {thresholds['black_frac'] * dur_safe:.2f}s)",
        )
        _put(
            "G8_freeze",
            longest_freeze < thresholds["freeze_abs"] and longest_freeze <= thresholds["freeze_frac"] * dur_safe,
            f"longest_freeze={longest_freeze:.2f}s",
        )

    return {
        "pass": all(entry["pass"] for entry in items.values()),
        "items": items,
        "probe": probe,
        "blacks": blacks,
        "freezes": freezes,
        "thresholds": thresholds,
    }
