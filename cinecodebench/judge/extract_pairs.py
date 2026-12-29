#!/usr/bin/env python3
"""Fast sequential-scan side-by-side (REF | CAND) contact-sheet extractor for judge workspaces.

Uses sorted target frame indices with single-pass ``cap.grab()`` / ``cap.retrieve()`` to avoid
repeated H.264 keyframe seeks, capping OpenCV/FFmpeg/BLAS threads to 1 for parallel safety.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["NUMEXPR_NUM_THREADS"] = "1"
os.environ["OPENCV_FOR_THREADS_NUM"] = "1"
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "threads;1"

import cv2
from PIL import Image, ImageDraw

cv2.setNumThreads(1)


def _probe_and_grab(video_path: Path, times: list[float]) -> tuple[dict, list[tuple[float, Image.Image]]]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    nframes = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    dur = (nframes / fps) if (fps > 0 and nframes > 0) else 0.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    meta = {"fps": round(fps, 3), "frames": nframes, "duration": round(dur, 3), "w": w, "h": h}

    req_clamped: list[tuple[float, int]] = []
    for t in times:
        tc = max(0.0, min(t, max(0.0, dur - 0.04))) if dur > 0 else max(0.0, t)
        idx = int(round(tc * fps)) if fps > 0 else 0
        if nframes > 0:
            idx = max(0, min(nframes - 1, idx))
        req_clamped.append((tc, idx))

    unique_idxs = sorted({idx for _, idx in req_clamped})
    grabbed: dict[int, Image.Image] = {}
    cur_pos = 0
    last_good: Image.Image | None = None

    for target in unique_idxs:
        if target < cur_pos or (target - cur_pos) > 180:
            cap.set(cv2.CAP_PROP_POS_FRAMES, target)
            cur_pos = target
        while cur_pos < target:
            if not cap.grab():
                break
            cur_pos += 1
        ok, bgr = cap.read()
        if ok and bgr is not None:
            cur_pos += 1
            im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
            grabbed[target] = im
            last_good = im
        else:
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, target - 1))
            ok2, bgr2 = cap.read()
            if ok2 and bgr2 is not None:
                cur_pos = target
                im = Image.fromarray(cv2.cvtColor(bgr2, cv2.COLOR_BGR2RGB))
                grabbed[target] = im
                last_good = im
            elif last_good is not None:
                grabbed[target] = last_good
            else:
                grabbed[target] = Image.new("RGB", (640, 360), (20, 20, 20))

    cap.release()
    return meta, [(tc, grabbed[idx]) for tc, idx in req_clamped]


def _fit_panel(im: Image.Image, target_w: int) -> Image.Image:
    w, h = im.size
    if w <= 0 or h <= 0:
        return Image.new("RGB", (target_w, int(target_w * 9 / 16)), (20, 20, 20))
    th = max(1, int(round(h * (target_w / float(w)))))
    return im.resize((target_w, th), Image.Resampling.BILINEAR)


def _save_pairs_sheets(
    ref_frames: list[tuple[float, Image.Image]],
    cand_frames: list[tuple[float, Image.Image]],
    out_path: Path,
    per_sheet: int,
    panel_w: int,
) -> list[str]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    n = len(ref_frames)
    chunks = [range(i, min(n, i + per_sheet)) for i in range(0, n, per_sheet)]
    for ci, rng in enumerate(chunks):
        rows = []
        for idx in rng:
            rt, rim = ref_frames[idx]
            ct, cim = cand_frames[idx]
            rp = _fit_panel(rim, panel_w)
            cp = _fit_panel(cim, panel_w)
            rh = max(rp.height, cp.height)
            hdr = 22
            row = Image.new("RGB", (panel_w * 2 + 8, rh + hdr), (18, 18, 22))
            draw = ImageDraw.Draw(row)
            draw.text((8, 4), f"REF  t={rt:.2f}s", fill=(120, 230, 255))
            draw.text((panel_w + 16, 4), f"CAND t={ct:.2f}s", fill=(255, 220, 120))
            row.paste(rp, (0, hdr))
            row.paste(cp, (panel_w + 8, hdr))
            rows.append(row)
        total_h = sum(r.height for r in rows) + 4 * max(0, len(rows) - 1)
        sheet = Image.new("RGB", (panel_w * 2 + 8, total_h), (10, 10, 12))
        y = 0
        for r in rows:
            sheet.paste(r, (0, y))
            y += r.height + 4
        dst = out_path if len(chunks) == 1 else out_path.with_name(f"{out_path.stem}_{ci + 1:02d}{out_path.suffix}")
        sheet.save(dst, format="JPEG", quality=82, optimize=False)
        saved.append(str(dst))
    return saved


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Extract paired REF | CAND frame contact sheets.")
    ap.add_argument("--out", required=True, help="Output JPG path (or base path when > per-sheet rows)")
    ap.add_argument("--per-sheet", type=int, default=6, help="Rows per contact sheet (default: 6)")
    ap.add_argument("--panel-w", type=int, default=560, help="Panel width per side in pixels (default: 560)")
    ap.add_argument("--scale-cand", action="store_true", help="Scale candidate timestamps by cand_dur / ref_dur")
    ap.add_argument("--ref", default="reference.mp4", help="Reference video path")
    ap.add_argument("--cand", default="video.mp4", help="Candidate video path")
    ap.add_argument("times", nargs="+", type=float, help="Target timestamps in seconds")
    args = ap.parse_args(argv)

    ref_meta, ref_frames = _probe_and_grab(Path(args.ref), args.times)
    if args.scale_cand and ref_meta["duration"] > 0:
        cap = cv2.VideoCapture(str(args.cand))
        cfps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
        cn = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        cdur = (cn / cfps) if (cfps > 0 and cn > 0) else ref_meta["duration"]
        cap.release()
        scale = cdur / ref_meta["duration"]
        ctimes = [t * scale for t in args.times]
    else:
        ctimes = list(args.times)
    cand_meta, cand_frames = _probe_and_grab(Path(args.cand), ctimes)
    saved = _save_pairs_sheets(ref_frames, cand_frames, Path(args.out), max(1, args.per_sheet), max(320, args.panel_w))
    print(f"REF={ref_meta} CAND={cand_meta} SAVED={saved}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
