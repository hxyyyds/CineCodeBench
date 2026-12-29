"""Visual contact-sheet builder for Vis and full-frame CPU motion diagnostics for Eng."""
from __future__ import annotations

import json
import math
import os
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def ffprobe_meta(video: Path) -> dict[str, Any]:
    """Return basic stream width, height, fps, and duration for a video."""
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate,nb_frames",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(video),
        ],
        text=True,
    )
    doc = json.loads(out)
    stream = (doc.get("streams") or [{}])[0]
    dur = float((doc.get("format") or {}).get("duration") or 0.0)
    fr = stream.get("r_frame_rate", "24/1")
    num, den = (fr.split("/") + ["1"])[:2]
    fps = float(num) / max(float(den), 1.0)
    return {
        "width": int(stream.get("width") or 0),
        "height": int(stream.get("height") or 0),
        "fps": round(fps, 2),
        "duration": round(dur, 2),
    }


def extract_frame_pil(video: Path, t_sec: float, target_w: int = 440, target_h: int = 248) -> Image.Image:
    """Extract a single frame at ``t_sec`` letterboxed into ``(target_w, target_h)``."""
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1)
    idx = max(0, min(total - 1, int(round(t_sec * fps))))
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, frame = cap.read()
    if not ok:
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, total - 1))
        ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        return Image.new("RGB", (target_w, target_h), (24, 24, 24))
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    im = Image.fromarray(rgb)
    im.thumbnail((target_w, target_h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (target_w, target_h), (16, 18, 24))
    canvas.paste(im, ((target_w - im.width) // 2, (target_h - im.height) // 2))
    return canvas


def uniform_contact_timestamps(duration_s: float, count: int = 9) -> list[tuple[str, float]]:
    """Return ``count`` evenly spaced midpoint timestamps across ``duration_s``."""
    dur = max(float(duration_s), 0.1)
    return [(f"F{i + 1}", round((i + 0.5) * dur / count, 2)) for i in range(count)]


def build_contact_sheet(
    video: Path,
    timestamps: list[tuple[str, float]],
    out_jpg: Path,
    header: str,
    *,
    cols: int = 3,
    tile_w: int = 440,
    tile_h: int = 248,
) -> None:
    """Render a 9-frame contact sheet with timestamp overlays."""
    rows = max(1, math.ceil(len(timestamps) / cols))
    pad = 8
    top_h = 34
    width = cols * tile_w + (cols + 1) * pad
    height = top_h + rows * tile_h + (rows + 1) * pad
    canvas = Image.new("RGB", (width, height), (248, 248, 246))
    draw = ImageDraw.Draw(canvas)
    f_hdr = _load_font(16)
    f_lbl = _load_font(12)
    draw.text((pad + 2, 8), header, fill=(24, 28, 36), font=f_hdr)
    for idx, (_tag, t_sec) in enumerate(timestamps):
        r, c = divmod(idx, cols)
        x = pad + c * (tile_w + pad)
        y = top_h + pad + r * (tile_h + pad)
        canvas.paste(extract_frame_pil(video, t_sec, tile_w, tile_h), (x, y))
        draw.rectangle([x, y, x + 96, y + 20], fill=(18, 22, 30))
        draw.text((x + 6, y + 3), f"#{idx + 1}  {t_sec:.1f}s", fill=(255, 255, 255), font=f_lbl)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_jpg, "JPEG", quality=86, optimize=True)


def build_side_by_side_crops(
    ref_video: Path,
    cand_video: Path,
    pairs: list[tuple[str, float, float]],
    out_jpg: Path,
    *,
    order: str = "ref_left",
) -> None:
    """Render 3 paired high-resolution comparison crops in either ``ref_left`` or ``cand_left`` order."""
    tw, th = 560, 315
    pad = 10
    top_h = 34
    width = tw * 2 + pad * 3
    height = top_h + len(pairs) * (th + pad) + pad
    canvas = Image.new("RGB", (width, height), (248, 248, 246))
    draw = ImageDraw.Draw(canvas)
    f_hdr = _load_font(15)
    f_lbl = _load_font(12)
    left_lbl = "Left: Reference" if order == "ref_left" else "Left: Candidate"
    right_lbl = "Right: Candidate" if order == "ref_left" else "Right: Reference"
    draw.text((pad, 8), left_lbl, fill=(24, 82, 165) if order == "ref_left" else (180, 78, 12), font=f_hdr)
    draw.text((tw + pad * 2, 8), right_lbl, fill=(180, 78, 12) if order == "ref_left" else (24, 82, 165), font=f_hdr)

    for idx, (_tag, tr, tc) in enumerate(pairs):
        y = top_h + idx * (th + pad)
        im_r = extract_frame_pil(ref_video, tr, tw, th)
        im_c = extract_frame_pil(cand_video, tc, tw, th)
        im_l, tl = (im_r, tr) if order == "ref_left" else (im_c, tc)
        im_ri, tri = (im_c, tc) if order == "ref_left" else (im_r, tr)
        canvas.paste(im_l, (pad, y))
        canvas.paste(im_ri, (tw + pad * 2, y))
        draw.rectangle([pad, y, pad + 72, y + 20], fill=(18, 22, 30))
        draw.text((pad + 6, y + 3), f"{tl:.1f}s", fill=(255, 255, 255), font=f_lbl)
        draw.rectangle([tw + pad * 2, y, tw + pad * 2 + 72, y + 20], fill=(18, 22, 30))
        draw.text((tw + pad * 2 + 6, y + 3), f"{tri:.1f}s", fill=(255, 255, 255), font=f_lbl)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_jpg, "JPEG", quality=86, optimize=True)


def _nonrigid_flow_mag(flow: np.ndarray) -> tuple[float, float]:
    """Return ``(total_active_mag, nonrigid_active_mag)`` after stripping global affine pan/zoom."""
    mag = np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)
    p75 = float(np.percentile(mag, 75))
    total_active = float(np.mean(mag[mag >= p75])) if mag.size else 0.0

    h, w = flow.shape[:2]
    ys = np.linspace(0, h - 1, 9).astype(int)
    xs = np.linspace(0, w - 1, 16).astype(int)
    gx, gy = np.meshgrid(xs, ys)
    design = np.stack([gx.ravel() / max(w, 1), gy.ravel() / max(h, 1), np.ones(gx.size)], axis=1)
    bx = flow[gy, gx, 0].ravel()
    by = flow[gy, gx, 1].ravel()
    try:
        cx, _, _, _ = np.linalg.lstsq(design, bx, rcond=None)
        cy, _, _, _ = np.linalg.lstsq(design, by, rcond=None)
        yy, xx = np.mgrid[0:h, 0:w]
        xn = xx / max(w, 1)
        yn = yy / max(h, 1)
        res_x = flow[..., 0] - (cx[0] * xn + cx[1] * yn + cx[2])
        res_y = flow[..., 1] - (cy[0] * xn + cy[1] * yn + cy[2])
        rmag = np.sqrt(res_x**2 + res_y**2)
        rp75 = float(np.percentile(rmag, 75))
        nonrigid_active = float(np.mean(rmag[rmag >= rp75])) if rmag.size else 0.0
    except Exception:
        nonrigid_active = total_active
    return total_active, nonrigid_active


def analyze_video_full(video: Path, flow_fps: float = 4.0) -> dict[str, Any]:
    """Run 100% per-frame scan for active-pixel freezes, single-frame glitches, cuts, and optical flow."""
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    step = max(1, int(round(fps / flow_fps)))

    lumas: list[float] = []
    diffs_mean: list[float] = []
    diffs_p95: list[float] = []
    diffs2_mean: list[float] = []
    flow_times: list[float] = []
    total_flows: list[float] = []
    nonrigid_flows: list[float] = []

    prev1: np.ndarray | None = None
    prev2: np.ndarray | None = None
    prev_flow: np.ndarray | None = None
    idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        tiny = cv2.cvtColor(cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
        lumas.append(float(np.mean(tiny)))
        if prev1 is not None:
            ad = np.abs(tiny - prev1)
            diffs_mean.append(float(np.mean(ad)))
            diffs_p95.append(float(np.percentile(ad, 95)))
        else:
            diffs_mean.append(0.0)
            diffs_p95.append(0.0)
        diffs2_mean.append(float(np.mean(np.abs(tiny - prev2))) if prev2 is not None else 0.0)
        prev2 = prev1
        prev1 = tiny

        if idx % step == 0:
            fg = cv2.cvtColor(cv2.resize(frame, (256, 144), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            t = idx / max(fps, 1.0)
            if prev_flow is not None:
                flow = cv2.calcOpticalFlowFarneback(prev_flow, fg, None, 0.5, 2, 11, 2, 5, 1.1, 0)
                tmag, nrmag = _nonrigid_flow_mag(flow)
                flow_times.append(round(t, 3))
                total_flows.append(round(tmag, 4))
                nonrigid_flows.append(round(nrmag, 4))
            prev_flow = fg
        idx += 1
    cap.release()

    n_frames = max(idx, 1)
    dur = n_frames / max(fps, 1.0)

    static_mask = [False] + [(p95 < 3.0 and dm < 0.8) for p95, dm in zip(diffs_p95[1:], diffs_mean[1:])]
    freeze_runs: list[dict[str, float]] = []
    cur_start: int | None = None
    for i, is_st in enumerate(static_mask):
        if i > 0 and is_st:
            if cur_start is None:
                cur_start = i - 1
        elif cur_start is not None:
            fdur = (i - cur_start) / max(fps, 1.0)
            if fdur >= 1.2:
                freeze_runs.append(
                    {"start_s": round(cur_start / fps, 2), "end_s": round(i / fps, 2), "dur_s": round(fdur, 2)}
                )
            cur_start = None
    if cur_start is not None:
        fdur = (n_frames - cur_start) / max(fps, 1.0)
        if fdur >= 1.2:
            freeze_runs.append(
                {"start_s": round(cur_start / fps, 2), "end_s": round(n_frames / fps, 2), "dur_s": round(fdur, 2)}
            )

    glitches: list[dict[str, Any]] = []
    i = 2
    while i < n_frames - 1:
        d_in, d_out, d_skip = diffs_mean[i - 1], diffs_mean[i], diffs2_mean[i]
        if d_in > 10.0 and d_out > 10.0 and d_skip < 0.35 * min(d_in, d_out):
            glitches.append({"t": round((i - 1) / fps, 2), "severity": round(min(d_in, d_out), 1), "type": "single_frame_spike_return"})
            i += 3
            continue
        i += 1
    glitches.sort(key=lambda x: x["severity"], reverse=True)

    med_d = float(np.median(diffs_mean[1:])) if len(diffs_mean) > 1 else 0.0
    cut_thr = max(20.0, 5.0 * med_d)
    raw_cuts: list[int] = []
    for k in range(2, n_frames - 2):
        if diffs_mean[k] >= cut_thr:
            if not raw_cuts or k - raw_cuts[-1] > 5:
                raw_cuts.append(k)
            elif diffs_mean[k] > diffs_mean[raw_cuts[-1]]:
                raw_cuts[-1] = k

    dirty_cuts: list[dict[str, Any]] = []
    for c in raw_cuts:
        l_pre, l_post = lumas[max(0, c - 2)], lumas[min(n_frames - 1, c + 2)]
        reason: str | None = None
        sev = 0.0
        for k in range(max(1, c - 1), min(n_frames - 1, c + 2)):
            if lumas[k] < 8.0 and l_pre > 20.0 and l_post > 20.0:
                reason = "black_frame_in_cut"
                sev = max(sev, 30.0 + (20.0 - lumas[k]))
            elif lumas[k] > 246.0 and l_pre < 225.0 and l_post < 225.0:
                reason = "white_flash_in_cut"
                sev = max(sev, 25.0 + (lumas[k] - 225.0))
        if reason is None and c + 1 < n_frames and diffs_mean[c] > 18.0 and diffs_mean[c + 1] > 18.0:
            reason = "sandwiched_frame_in_cut"
            sev = min(diffs_mean[c], diffs_mean[c + 1])
        if reason is not None:
            dirty_cuts.append({"t": round(c / fps, 2), "severity": round(sev, 1), "type": reason})
    dirty_cuts.sort(key=lambda x: x["severity"], reverse=True)

    return {
        "duration": round(dur, 2),
        "fps": round(fps, 2),
        "n_frames": n_frames,
        "times": flow_times,
        "flow": total_flows,
        "nonrigid": nonrigid_flows,
        "med_flow": round(float(np.median(total_flows)) if total_flows else 0.0, 2),
        "med_nonrigid": round(float(np.median(nonrigid_flows)) if nonrigid_flows else 0.0, 2),
        "static_pct": round(100.0 * sum(static_mask[1:]) / max(n_frames - 1, 1), 1),
        "max_freeze_s": round(max((r["dur_s"] for r in freeze_runs), default=0.0), 2),
        "freeze_runs": freeze_runs,
        "glitches": glitches,
        "total_cuts": len(raw_cuts),
        "cut_times": [round(c / fps, 2) for c in raw_cuts],
        "dirty_cuts": dirty_cuts,
        "_static_mask": static_mask,
    }


def compute_segment_table(ref_dyn: dict[str, Any], cand_dyn: dict[str, Any], n_segs: int = 8) -> list[dict[str, Any]]:
    """Compare 8 normalized-time segments with reference-calibrated motion alerts."""
    rows: list[dict[str, Any]] = []
    rdur = max(float(ref_dyn["duration"]), 0.1)
    cdur = max(float(cand_dyn["duration"]), 0.1)
    r_mask = ref_dyn["_static_mask"]
    c_mask = cand_dyn["_static_mask"]
    rn, cn = max(len(r_mask), 1), max(len(c_mask), 1)

    for k in range(n_segs):
        lo, hi = k / n_segs, (k + 1) / n_segs
        rf = [f for t, f in zip(ref_dyn["times"], ref_dyn["flow"]) if lo <= t / rdur < hi]
        cf = [f for t, f in zip(cand_dyn["times"], cand_dyn["flow"]) if lo <= t / cdur < hi]
        rnr = [f for t, f in zip(ref_dyn["times"], ref_dyn["nonrigid"]) if lo <= t / rdur < hi]
        cnr = [f for t, f in zip(cand_dyn["times"], cand_dyn["nonrigid"]) if lo <= t / cdur < hi]

        rm = float(np.median(rf)) if rf else 0.0
        cm = float(np.median(cf)) if cf else 0.0
        rnm = float(np.median(rnr)) if rnr else 0.0
        cnm = float(np.median(cnr)) if cnr else 0.0

        rs_slice = r_mask[int(lo * rn) : max(int(lo * rn) + 1, int(hi * rn))]
        cs_slice = c_mask[int(lo * cn) : max(int(lo * cn) + 1, int(hi * cn))]
        r_spct = int(round(100.0 * sum(rs_slice) / max(len(rs_slice), 1)))
        c_spct = int(round(100.0 * sum(cs_slice) / max(len(cs_slice), 1)))

        ratio = (cm / rm) if rm > 0.25 else (1.0 if cm <= 0.5 else 1.5)
        nr_ratio = (cnm / rnm) if rnm > 0.25 else (1.0 if cnm <= 0.5 else 1.5)
        eff_ratio = min(ratio, nr_ratio)
        excess_static = c_spct - r_spct

        flag = "OK"
        if (c_spct >= 80 and excess_static >= 20) or (rm >= 1.0 and eff_ratio < 0.22 and excess_static >= 15):
            flag = "LOW_DYN"
        elif (c_spct >= 65 and excess_static >= 15) or (rm >= 1.0 and eff_ratio < 0.40 and excess_static >= 10):
            flag = "WEAK_DYN"
        elif rm >= 1.0 and ratio >= 0.55 and nr_ratio < 0.22 and c_spct < 65:
            flag = "RIGID_SLIDE"

        rows.append(
            {
                "seg": f"S{k + 1}",
                "ref_span": f"{lo * rdur:.1f}-{hi * rdur:.1f}s",
                "cand_span": f"{lo * cdur:.1f}-{hi * cdur:.1f}s",
                "cand_mid": round(((lo + hi) / 2.0) * cdur, 2),
                "ref_mid": round(((lo + hi) / 2.0) * rdur, 2),
                "ref_flow": round(rm, 2),
                "cand_flow": round(cm, 2),
                "eff_ratio": round(eff_ratio, 2),
                "ref_static_pct": r_spct,
                "cand_static_pct": c_spct,
                "flag": flag,
            }
        )
    return rows


def build_motion_report(
    ref_meta: dict[str, Any],
    cand_meta: dict[str, Any],
    ref_dyn: dict[str, Any],
    cand_dyn: dict[str, Any],
    segs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build ``motion_report.json`` mounted read-only into the Eng judge workspace."""
    return {
        "reference": {
            "resolution": f"{ref_meta['width']}x{ref_meta['height']}",
            "fps": ref_meta["fps"],
            "duration_s": ref_meta["duration"],
            "active_static_pct": ref_dyn["static_pct"],
            "max_freeze_s": ref_dyn["max_freeze_s"],
            "freeze_runs": ref_dyn["freeze_runs"][:10],
            "total_cuts": ref_dyn["total_cuts"],
            "cut_times_s": ref_dyn["cut_times"][:20],
            "glitch_spikes_count": len(ref_dyn["glitches"]),
            "glitch_spikes": ref_dyn["glitches"][:6],
            "dirty_cut_alerts_count": len(ref_dyn["dirty_cuts"]),
            "dirty_cut_alerts": ref_dyn["dirty_cuts"][:6],
        },
        "candidate": {
            "resolution": f"{cand_meta['width']}x{cand_meta['height']}",
            "fps": cand_meta["fps"],
            "duration_s": cand_meta["duration"],
            "active_static_pct": cand_dyn["static_pct"],
            "max_freeze_s": cand_dyn["max_freeze_s"],
            "freeze_runs": cand_dyn["freeze_runs"][:10],
            "total_cuts": cand_dyn["total_cuts"],
            "cut_times_s": cand_dyn["cut_times"][:20],
            "glitch_spikes_count": len(cand_dyn["glitches"]),
            "glitch_spikes": cand_dyn["glitches"][:8],
            "dirty_cut_alerts_count": len(cand_dyn["dirty_cuts"]),
            "dirty_cut_alerts": cand_dyn["dirty_cuts"][:8],
        },
        "segments_8": [
            {
                "seg": s["seg"],
                "ref_span": s["ref_span"],
                "cand_span": s["cand_span"],
                "eff_motion_ratio": s["eff_ratio"],
                "ref_static_pct": s["ref_static_pct"],
                "cand_static_pct": s["cand_static_pct"],
                "alert": s["flag"],
            }
            for s in segs
        ],
    }


def render_motion_panorama(
    ref_dyn: dict[str, Any],
    cand_dyn: dict[str, Any],
    segs: list[dict[str, Any]],
    out_png: Path,
) -> None:
    """Render ``motion_panorama.png`` displaying non-rigid motion curves and freeze intervals."""
    width, height = 1100, 415
    im = Image.new("RGB", (width, height), (252, 252, 251))
    draw = ImageDraw.Draw(im)
    f_hdr = _load_font(15)
    f_sm = _load_font(12)

    draw.text((16, 8), "Motion & Freeze Panorama (Non-Rigid Local Motion · Active-Pixel Freeze)", fill=(15, 23, 42), font=f_hdr)
    draw.rectangle([16, 32, 30, 44], fill=(37, 106, 191))
    draw.text(
        (36, 30),
        f"Reference (static {ref_dyn['static_pct']:.0f}%, glitch {len(ref_dyn['glitches'])}, dirty_cut {len(ref_dyn['dirty_cuts'])})",
        fill=(28, 92, 171),
        font=f_sm,
    )
    draw.rectangle([420, 32, 434, 44], fill=(224, 108, 20))
    draw.text(
        (440, 30),
        f"Candidate (static {cand_dyn['static_pct']:.0f}%, glitch {len(cand_dyn['glitches'])}, dirty_cut {len(cand_dyn['dirty_cuts'])})",
        fill=(166, 75, 0),
        font=f_sm,
    )

    x0, y0, x1, y1 = 68, 56, width - 24, height - 102
    pw, ph = x1 - x0, y1 - y0
    draw.rectangle([x0, y0, x1, y1], fill=(255, 255, 255))

    n_segs = max(len(segs), 1)
    for k, s in enumerate(segs):
        sx0 = int(x0 + k * pw / n_segs)
        sx1 = int(x0 + (k + 1) * pw / n_segs)
        if s["flag"] in ("LOW_DYN", "RIGID_SLIDE"):
            draw.rectangle([sx0, y0, sx1, y1], fill=(253, 234, 234))
        elif s["flag"] == "WEAK_DYN":
            draw.rectangle([sx0, y0, sx1, y1], fill=(254, 245, 222))
        draw.line([(sx0, y0), (sx0, y1)], fill=(230, 229, 224), width=1)
        col = (180, 36, 36) if s["flag"] in ("LOW_DYN", "RIGID_SLIDE") else ((150, 92, 0) if s["flag"] == "WEAK_DYN" else (65, 70, 78))
        draw.text((sx0 + 6, y1 + 54), f"{s['seg']} ({s['eff_ratio']:.2f}x)", fill=col, font=f_sm)
        draw.text((sx0 + 6, y1 + 70), f"{s['ref_static_pct']}%->{s['cand_static_pct']}%", fill=(115, 118, 124), font=f_sm)
    draw.rectangle([x0, y0, x1, y1], outline=(205, 204, 198), width=1)

    all_vals = ref_dyn["nonrigid"] + cand_dyn["nonrigid"]
    p98 = float(np.percentile(all_vals, 98)) if all_vals else 2.0
    max_v = max(2.0, p98 * 1.25)
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        yy = int(y1 - frac * ph)
        draw.line([(x0, yy), (x1, yy)], fill=(238, 237, 233), width=1)
        draw.text((16, yy - 7), f"{max_v * frac:4.1f}", fill=(100, 99, 94), font=f_sm)

    def _plot(times: list[float], vals: list[float], dur: float, color: tuple[int, int, int]) -> None:
        if len(times) < 2:
            return
        pts = [
            (
                int(x0 + min(1.0, max(0.0, t / max(dur, 0.1))) * pw),
                int(y1 - min(1.0, max(0.0, v / max_v)) * ph),
            )
            for t, v in zip(times, vals)
        ]
        draw.line(pts, fill=color, width=2)

    _plot(ref_dyn["times"], ref_dyn["nonrigid"], ref_dyn["duration"], (37, 106, 191))
    _plot(cand_dyn["times"], cand_dyn["nonrigid"], cand_dyn["duration"], (224, 108, 20))

    t1y0, t1y1 = y1 + 8, y1 + 24
    draw.rectangle([x0, t1y0, x1, t1y1], fill=(242, 244, 248), outline=(215, 217, 220), width=1)
    draw.text((6, t1y0 + 1), "Ref Frz", fill=(48, 86, 148), font=f_sm)
    rdur = max(float(ref_dyn["duration"]), 0.1)
    for fr in ref_dyn["freeze_runs"]:
        fx0 = int(x0 + min(1.0, max(0.0, fr["start_s"] / rdur)) * pw)
        fx1 = int(x0 + min(1.0, max(0.0, fr["end_s"] / rdur)) * pw)
        draw.rectangle([fx0, t1y0 + 2, max(fx0 + 3, fx1), t1y1 - 2], fill=(120, 158, 212))

    t2y0, t2y1 = y1 + 29, y1 + 45
    draw.rectangle([x0, t2y0, x1, t2y1], fill=(246, 243, 243), outline=(215, 217, 220), width=1)
    draw.text((6, t2y0 + 1), "Cnd Frz", fill=(165, 38, 38), font=f_sm)
    cdur = max(float(cand_dyn["duration"]), 0.1)
    for fr in cand_dyn["freeze_runs"]:
        fx0 = int(x0 + min(1.0, max(0.0, fr["start_s"] / cdur)) * pw)
        fx1 = int(x0 + min(1.0, max(0.0, fr["end_s"] / cdur)) * pw)
        draw.rectangle([fx0, t2y0 + 2, max(fx0 + 3, fx1), t2y1 - 2], fill=(215, 58, 58))
    for ev in cand_dyn["glitches"] + cand_dyn["dirty_cuts"]:
        ex = int(x0 + min(1.0, max(0.0, ev["t"] / cdur)) * pw)
        draw.line([(ex, y0), (ex, t2y1)], fill=(124, 58, 237), width=2)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_png, "PNG")


def prepare_reference_media(ref_video: Path, cache_dir: Path) -> dict[str, Any]:
    """Compute and cache the reference 9-frame contact sheet and full-frame motion diagnostics."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "ref_cache.json"
    ref_grid = cache_dir / "ref_grid.jpg"

    if cache_file.is_file() and ref_grid.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if "_static_mask" in cached.get("ref_dyn", {}):
                return {
                    "ref_video": ref_video,
                    "ref_meta": cached["ref_meta"],
                    "ref_dyn": cached["ref_dyn"],
                    "chosen_ref_ts": [(str(tag), float(t)) for tag, t in cached["chosen_ref_ts"]],
                    "ref_grid": ref_grid,
                }
        except (ValueError, KeyError):
            pass

    ref_meta = ffprobe_meta(ref_video)
    ref_dyn = analyze_video_full(ref_video)
    chosen_ref_ts = uniform_contact_timestamps(ref_meta["duration"], count=9)
    build_contact_sheet(
        ref_video,
        chosen_ref_ts,
        ref_grid,
        f"Reference ({ref_meta['duration']}s, {ref_meta['fps']}fps)",
        cols=3,
    )
    cache_file.write_text(
        json.dumps({"ref_meta": ref_meta, "ref_dyn": ref_dyn, "chosen_ref_ts": chosen_ref_ts}, ensure_ascii=False),
        encoding="utf-8",
    )
    return {
        "ref_video": ref_video,
        "ref_meta": ref_meta,
        "ref_dyn": ref_dyn,
        "chosen_ref_ts": chosen_ref_ts,
        "ref_grid": ref_grid,
    }


def prepare_candidate_media(ref_info: dict[str, Any], cand_video: Path, out_dir: Path) -> dict[str, Path]:
    """Generate Vis contact sheets/crops (both orders) and Eng motion report/panorama for one candidate."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cand_grid = out_dir / "cand_grid.jpg"
    zoom_ref_left = out_dir / "zoom_ref_left.jpg"
    zoom_cand_left = out_dir / "zoom_cand_left.jpg"
    motion_report = out_dir / "motion_report.json"
    motion_panorama = out_dir / "motion_panorama.png"

    ref_meta = ref_info["ref_meta"]
    ref_dyn = ref_info["ref_dyn"]
    chosen_ref_ts: list[tuple[str, float]] = ref_info["chosen_ref_ts"]

    cand_meta = ffprobe_meta(cand_video)
    cand_dyn = analyze_video_full(cand_video)
    scale = cand_meta["duration"] / max(float(ref_meta["duration"]), 0.1)
    cand_ts = [(tag, round(min(cand_meta["duration"] - 0.05, max(0.0, t * scale)), 2)) for tag, t in chosen_ref_ts]

    build_contact_sheet(
        cand_video,
        cand_ts,
        cand_grid,
        f"Candidate ({cand_meta['duration']}s, {cand_meta['fps']}fps)",
        cols=3,
    )

    n_ts = len(chosen_ref_ts)
    pick_idxs = sorted({0, n_ts // 2, max(0, n_ts - 1)})
    crop_pairs = [(chosen_ref_ts[i][0], chosen_ref_ts[i][1], cand_ts[i][1]) for i in pick_idxs]
    build_side_by_side_crops(ref_info["ref_video"], cand_video, crop_pairs, zoom_ref_left, order="ref_left")
    build_side_by_side_crops(ref_info["ref_video"], cand_video, crop_pairs, zoom_cand_left, order="cand_left")

    segs = compute_segment_table(ref_dyn, cand_dyn, n_segs=8)
    report = build_motion_report(ref_meta, cand_meta, ref_dyn, cand_dyn, segs)
    motion_report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    render_motion_panorama(ref_dyn, cand_dyn, segs, motion_panorama)

    return {
        "ref_grid": ref_info["ref_grid"],
        "cand_grid": cand_grid,
        "zoom_ref_left": zoom_ref_left,
        "zoom_cand_left": zoom_cand_left,
        "motion_report": motion_report,
        "motion_panorama": motion_panorama,
    }
