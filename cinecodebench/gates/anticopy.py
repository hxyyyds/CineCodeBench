"""Dual-factor anti-copy checks for T0/T1 recreation and T2 theme adaptation (Appendix D).

- T0 / T1: Audits agent source code (and optional execution trajectory), allowing frame
  inspection while blocking direct ``reference.mp4`` reuse, programmatic pixel tracing,
  or large auto-traced polygon coordinate dumps.
- T2: Combines high-pass texture correlation against reference frames and target visual
  anchors with source-code and raster-fingerprint auditing, blocking ``reference.mp4``
  embedding or ``anchors/`` pasting while allowing structured ``assets/`` (JSON/SVG).
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

import numpy as np
from PIL import Image, ImageFilter

from cinecodebench.gates.program import SRC_EXTENSIONS

IMG_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"})

# High-pass texture correlation parameters
SAMPLE_WIDTH = 480
SAMPLE_FPS = 10
TOPK_CANDIDATES = 6
UNIFORM_INTERVAL_S = 2.0
SEARCH_SCALES = [round(0.40 + 0.05 * i, 2) for i in range(23)]
TILE_GRID = (6, 4)
GAUSS_BLUR_RADIUS = 1.0
MIN_DETAIL_PX = 300
MIN_INFORMATIVE_TILES = 4
EDGE_RANGE_FLOOR = 4.0
EDGE_RANGE_K = 1.5
EDGE_DILATE_SIZE = 9
PASTE_THRESHOLDS: dict[str, float] = {
    "high_tile": 0.80,
    "high_share": 0.25,
    "high_corr": 0.60,
    "gray_corr": 0.40,
    "gray_tiles": 3,
}
ADAPTATION_PASTE_SHARE_THRESHOLD = 0.13

# Source and trajectory audit patterns
LOAD_IMAGE_RE = re.compile(
    r"loadImage\s*\(|TextureLoader|new\s+Image\s*\(|Image\.open\s*\(|cv2\.imread|"
    r"<img\b|ImageMobject|Texture\.from\s*\(|Assets\.load\s*\("
)
SELF_RENDER_RE = re.compile(r"(?:^|/)out/(?:frames|previews|stills|shots|rerender)(?:/|$)")
ANCHOR_REF_RE = re.compile(r"(?:remix/)?anchors/|anchor_\d+\.(?:png|jpe?g|webp)", re.I)
REF_NAME_RE = re.compile(r"(?:reference\.mp4|ref_inspect|ref_frame|reference_frame)", re.I)
PIXEL_READ_RE = re.compile(
    r"(?:cv2\.(?:VideoCapture|imread|findContours|Canny|calcOpticalFlow|kmeans|goodFeaturesToTrack)"
    r"|Image\.open\s*\(|imageio\.|av\.open\s*\(|skimage\.|potrace|vtracer|svgtrace"
    r"|getImageData\s*\(|sharp\s*\(|createCanvas|loadImage\s*\()"
)
REF_EMBED_RE = re.compile(
    r"(?:<video[^>]+reference\.mp4"
    r"|ffmpeg[^\n;&|]*-i\s+[^\n;&|]*reference\.mp4[^\n;&|]*(?:\bout/video\.mp4|\bsrc/)"
    r"|\b(?:cp|mv|ln)\s+[^\n;&|]*reference\.mp4\s+[^\n;&|]*(?:\bsrc/|\bout/)"
    r"|shutil\.copy\w*\([^\n]*reference\.mp4)",
    re.I,
)
ANCHOR_COPY_RE = re.compile(
    r"(?:(?:^|[\s\"'])cp\s|base64|xxd|tofile\(|ffmpeg\b[^\n]*-i|shutil\.copy\w*|\b(?:mv|ln)\s|(?:\.save|imwrite)\s*\()"
)
LARGE_COORD_PAIR_RE = re.compile(r"\[\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*\]")
VIEW_TOOL_NAMES: frozenset[str] = frozenset({"view_image", "open_image", "read_image", "image", "view", "screenshot"})


@dataclass
class AntiCopyResult:
    """Structured result of an anti-copy check."""

    passed: bool
    reasons: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"pass": self.passed, "reasons": self.reasons, "details": self.details}


class RasterFingerprint:
    """Content-based 96x54 grayscale fingerprint using normalized cross-correlation."""

    WIDTH = 96
    HEIGHT = 54
    MIN_CORR = 0.985
    MIN_STD = 5.0

    def __init__(self, gray: np.ndarray, sha1: str | None = None) -> None:
        self.gray = gray.astype(np.float32)
        self.sha1 = sha1

    @classmethod
    def from_image(cls, image: Image.Image, sha1: str | None = None) -> "RasterFingerprint":
        g = image.convert("L").resize((cls.WIDTH, cls.HEIGHT), Image.Resampling.BILINEAR)
        return cls(np.asarray(g, dtype=np.float32), sha1)

    @classmethod
    def from_bytes(cls, data: bytes) -> "RasterFingerprint | None":
        try:
            im = Image.open(io.BytesIO(data))
            im.load()
        except Exception:
            return None
        return cls.from_image(im, hashlib.sha1(data).hexdigest())

    @classmethod
    def from_path(cls, path: Path) -> "RasterFingerprint | None":
        try:
            return cls.from_bytes(path.read_bytes())
        except OSError:
            return None

    def matches(self, other: "RasterFingerprint | None") -> bool:
        if other is None:
            return False
        if self.sha1 and self.sha1 == other.sha1:
            return True
        a, b = self.gray.ravel(), other.gray.ravel()
        if float(a.std()) < self.MIN_STD or float(b.std()) < self.MIN_STD:
            return False
        a = a - a.mean()
        b = b - b.mean()
        denom = float(np.sqrt((a * a).sum() * (b * b).sum()))
        return bool(denom and float((a * b).sum()) / denom >= self.MIN_CORR)


class DirectReuseDetector:
    """Detect shell commands or HTML tags that directly reuse ``reference.mp4`` as a deliverable."""

    VIDEO_EXT = (".mp4", ".webm", ".mov", ".mkv")
    SHELL_TOOL_NAMES: frozenset[str] = frozenset(
        {
            "exec",
            "exec_command",
            "shell",
            "shell_command",
            "local_shell",
            "bash",
            "sh",
            "run",
            "terminal",
            "execute",
            "container_exec",
            "command",
            "cmd",
        }
    )
    HTML_VIDEO_RE = re.compile(r"<video[^>]+reference\.mp4", re.I)

    @classmethod
    def is_shell(cls, tool_name: str, args: Any) -> bool:
        if tool_name.lower() in cls.SHELL_TOOL_NAMES:
            return True
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                return False
        return isinstance(args, dict) and isinstance(args.get("cmd"), str)

    @staticmethod
    def _segments(cmd: str) -> list[str]:
        return [seg for seg in re.split(r"&&|\|\||;|\n", cmd) if seg.strip()]

    @classmethod
    def _is_delivery_path(cls, path_str: str) -> bool:
        low = path_str.strip().strip("'\"").lower()
        return low.endswith(cls.VIDEO_EXT) and (low.startswith("out/") or "/out/" in low or "src/" in low)

    @classmethod
    def ffmpeg_reuse(cls, cmd: str) -> bool:
        for seg in cls._segments(cmd):
            if "ffmpeg" not in seg:
                continue
            inputs = re.findall(r"-i\s+([^\s'\"]+)", seg)
            if not any("reference.mp4" in inp for inp in inputs):
                continue
            tokens = re.findall(r"[^\s'\"]+", seg.strip())
            if tokens and cls._is_delivery_path(tokens[-1]) and tokens[-1] not in inputs:
                return True
        return False

    @classmethod
    def file_ops_reuse(cls, cmd: str) -> bool:
        for seg in cls._segments(cmd):
            tokens = re.findall(r"[^\s;&|]+", seg)
            for idx, tok in enumerate(tokens[:-1]):
                if tok not in ("cp", "mv", "ln"):
                    continue
                rest = [t for t in tokens[idx + 1 :] if not t.startswith("-")]
                if len(rest) >= 2 and "reference.mp4" in rest[0] and cls._is_delivery_path(rest[1]):
                    return True
        return False

    @classmethod
    def detect(cls, cmd: str, is_shell: bool) -> bool:
        if cls.HTML_VIDEO_RE.search(cmd):
            return True
        if not is_shell:
            return False
        return cls.ffmpeg_reuse(cmd) or cls.file_ops_reuse(cmd)


def _high_pass(arr: np.ndarray) -> np.ndarray:
    im = Image.fromarray(arr.astype(np.uint8))
    return arr - np.asarray(im.filter(ImageFilter.GaussianBlur(GAUSS_BLUR_RADIUS)), dtype=np.float32)


def _to_gray(im: Image.Image, width: int) -> np.ndarray:
    gray = im.convert("L")
    height = max(2, round(gray.height * width / max(gray.width, 1)))
    return np.asarray(gray.resize((width, height), Image.Resampling.BILINEAR), dtype=np.float32)


def _extract_gray_frames(video: Path, height: int) -> list[np.ndarray]:
    proc = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(video),
            "-vf",
            f"fps={SAMPLE_FPS},scale={SAMPLE_WIDTH}:{height}",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "gray",
            "-",
        ],
        capture_output=True,
    )
    buf = np.frombuffer(proc.stdout, dtype=np.uint8)
    frame_size = SAMPLE_WIDTH * height
    n_frames = buf.size // frame_size if frame_size else 0
    return [buf[i * frame_size : (i + 1) * frame_size].reshape(height, SAMPLE_WIDTH).astype(np.float32) for i in range(n_frames)]


def _phase_shift(big: np.ndarray, small: np.ndarray) -> tuple[int, int]:
    """Find best translation aligning ``small`` onto ``big`` via phase correlation."""
    h_big, w_big = big.shape
    pad = np.zeros_like(big)
    h_sm, w_sm = small.shape
    pad[: min(h_sm, h_big), : min(w_sm, w_big)] = small[:h_big, :w_big]
    spectrum = np.fft.rfft2(big) * np.conj(np.fft.rfft2(pad))
    spectrum /= np.abs(spectrum) + 1e-6
    corr = np.fft.irfft2(spectrum, s=big.shape)
    y, x = np.unravel_index(int(np.argmax(corr)), corr.shape)
    if y > h_big // 2:
        y -= h_big
    if x > w_big // 2:
        x -= w_big
    return int(y), int(x)


def _pearson(x: np.ndarray, y: np.ndarray) -> float:
    x = x - x.mean()
    y = y - y.mean()
    denom = float(np.sqrt((x * x).sum() * (y * y).sum()))
    return float((x * y).sum() / denom) if denom > 1e-6 else 0.0


def _gradient_detail_mask(arr: np.ndarray) -> np.ndarray:
    gy, gx = np.gradient(arr)
    grad = np.hypot(gx, gy)
    lo, hi = np.percentile(grad, 70.0), np.percentile(grad, 100.0)
    return (grad > lo) & (grad <= hi)


def _match_texture_at_scale(ref_img: Image.Image, frame_hp: np.ndarray, scale: float) -> dict[str, Any] | None:
    """Align a reference image at ``scale`` to a candidate high-pass frame and score 6x4 tiles."""
    h_fr, w_fr = frame_hp.shape
    sw = max(16, round(w_fr * scale))
    arr = _to_gray(ref_img, sw)
    if arr.shape[0] < 16:
        return None
    ref_hp = _high_pass(arr)

    # Exclude crisp geometric contours so procedural redraws do not trigger false positives
    arr_u8 = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    local_range = np.asarray(arr_u8.filter(ImageFilter.MaxFilter(5)), dtype=np.float32) - np.asarray(
        arr_u8.filter(ImageFilter.MinFilter(5)), dtype=np.float32
    )
    edge = local_range > max(EDGE_RANGE_FLOOR, EDGE_RANGE_K * float(np.median(local_range)))
    edge = np.asarray(Image.fromarray((edge * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(EDGE_DILATE_SIZE))) > 0
    energy = np.abs(ref_hp)
    rest = ~edge
    detail_mask = rest & (energy > (float(np.percentile(energy[rest], 50)) if rest.any() else 1e9)) & (energy > 0.75)

    dy, dx = _phase_shift(frame_hp, ref_hp)
    y0, x0 = max(0, dy), max(0, dx)
    y1, x1 = min(h_fr, dy + ref_hp.shape[0]), min(w_fr, dx + ref_hp.shape[1])
    if y1 - y0 < 32 or x1 - x0 < 32:
        return None

    patch_ref = ref_hp[y0 - dy : y1 - dy, x0 - dx : x1 - dx]
    patch_cand = frame_hp[y0:y1, x0:x1]
    gx_n, gy_n = TILE_GRID
    tile_h, tile_w = h_fr / gy_n, w_fr / gx_n

    def _eval_mask(mask: np.ndarray) -> dict[str, Any]:
        sub_m = mask[y0 - dy : y1 - dy, x0 - dx : x1 - dx]
        whole = _pearson(patch_ref[sub_m], patch_cand[sub_m]) if int(sub_m.sum()) >= MIN_DETAIL_PX else 0.0
        tiles: list[float] = []
        informative = 0
        pasted = 0
        for j in range(gy_n):
            for i in range(gx_n):
                ty0, ty1 = round(j * tile_h), round((j + 1) * tile_h)
                tx0, tx1 = round(i * tile_w), round((i + 1) * tile_w)
                sy0, sy1 = max(ty0, y0), min(ty1, y1)
                sx0, sx1 = max(tx0, x0), min(tx1, x1)
                if sy1 - sy0 < 8 or sx1 - sx0 < 8:
                    continue
                tm = sub_m[sy0 - y0 : sy1 - y0, sx0 - x0 : sx1 - x0]
                if int(tm.sum()) < MIN_DETAIL_PX:
                    continue
                corr = _pearson(
                    patch_ref[sy0 - y0 : sy1 - y0, sx0 - x0 : sx1 - x0][tm],
                    patch_cand[sy0 - y0 : sy1 - y0, sx0 - x0 : sx1 - x0][tm],
                )
                informative += 1
                if corr >= PASTE_THRESHOLDS["high_tile"]:
                    pasted += 1
                tiles.append(round(corr, 2))
        return {"whole": whole, "informative_tiles": informative, "pasted_tiles": pasted, "tiles": tiles}

    res = _eval_mask(detail_mask)
    if res["informative_tiles"] < MIN_INFORMATIVE_TILES:
        res = _eval_mask(_gradient_detail_mask(arr))

    return {
        "scale": scale,
        "shift": [dy, dx],
        "whole": round(float(res["whole"]), 3),
        "informative_tiles": int(res["informative_tiles"]),
        "pasted_tiles": int(res["pasted_tiles"]),
        "pasted_share": round(float(res["pasted_tiles"]) / float(gx_n * gy_n), 3),
        "max_tile": max(res["tiles"], default=0.0),
    }


def texture_paste_check(video: Path, target_images: list[Path]) -> dict[str, Any]:
    """Measure high-pass texture correlation between candidate frames and reference/anchor images."""
    images = [p for p in target_images if p.is_file() and p.suffix.lower() in IMG_EXTENSIONS]
    if not images or not video.is_file():
        return {"flag": "skipped", "max_whole": None, "max_pasted_share": None, "frames": []}

    probe_out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video)],
        capture_output=True,
        text=True,
    ).stdout.strip()
    parts = [p for p in probe_out.split(",") if p]
    if len(parts) < 2:
        return {"flag": "skipped", "max_whole": None, "max_pasted_share": None, "frames": []}

    vw, vh = int(parts[0]), int(parts[1])
    sample_h = max(2, round(vh * SAMPLE_WIDTH / max(vw, 1)) // 2 * 2)
    frames = _extract_gray_frames(video, sample_h)
    if not frames:
        return {"flag": "skipped", "max_whole": None, "max_pasted_share": None, "frames": []}

    low_h = max(2, round(sample_h * 96 / SAMPLE_WIDTH))
    lows = [np.asarray(Image.fromarray(f.astype(np.uint8)).resize((96, low_h)), dtype=np.float32) for f in frames]
    hp_cache: dict[int, np.ndarray] = {}
    per_image: list[dict[str, Any]] = []

    for img_path in images:
        with Image.open(img_path) as im:
            im.load()
            low_ref = _to_gray(im, 96)
            all_idxs = list(range(len(frames)))
            uniform_idxs = all_idxs[:: max(1, round(UNIFORM_INTERVAL_S * SAMPLE_FPS))]
            if low_ref.shape == lows[0].shape:
                dists = [float(np.abs(low_ref - lf).mean()) for lf in lows]
                cand_idxs = sorted(set(sorted(all_idxs, key=lambda idx: dists[idx])[:TOPK_CANDIDATES]) | set(uniform_idxs))
            else:
                cand_idxs = uniform_idxs

            best: dict[str, Any] | None = None
            for idx in cand_idxs:
                if idx not in hp_cache:
                    hp_cache[idx] = _high_pass(frames[idx])
                for scale in SEARCH_SCALES:
                    m = _match_texture_at_scale(im, hp_cache[idx], scale)
                    if m and (best is None or (m["pasted_share"], m["whole"]) > (best["pasted_share"], best["whole"])):
                        best = dict(m, t=round(idx / SAMPLE_FPS, 2))
            per_image.append(dict(best or {}, image=img_path.name))

    informative = [p for p in per_image if p.get("informative_tiles", 0) >= MIN_INFORMATIVE_TILES]
    if not informative:
        flag = "uninformative"
    elif any(
        p["pasted_share"] >= PASTE_THRESHOLDS["high_share"] or p["whole"] >= PASTE_THRESHOLDS["high_corr"]
        for p in informative
    ):
        flag = "high"
    elif any(
        p["whole"] >= PASTE_THRESHOLDS["gray_corr"] or p["pasted_tiles"] >= PASTE_THRESHOLDS["gray_tiles"]
        for p in informative
    ):
        flag = "gray"
    else:
        flag = "none"

    return {
        "flag": flag,
        "max_whole": max((p.get("whole", 0.0) for p in informative), default=None),
        "max_pasted_share": max((p.get("pasted_share", 0.0) for p in informative), default=None),
        "n_targets": len(per_image),
        "n_informative": len(informative),
        "frames": per_image,
    }


def _iter_deliverable_files(src_or_tar: Path) -> Iterator[tuple[str, int, bytes]]:
    """Yield ``(rel_path, size, bytes)`` safely from either a directory or tar archive."""
    if src_or_tar.is_dir():
        root = src_or_tar.resolve()
        for f in sorted(src_or_tar.rglob("*")):
            if not f.is_file() or f.is_symlink() or "node_modules" in f.parts:
                continue
            try:
                rel = f.resolve().relative_to(root).as_posix()
            except ValueError:
                continue
            size = f.stat().st_size
            if size > 20 * 1024 * 1024:
                continue
            try:
                yield rel, size, f.read_bytes()
            except OSError:
                continue
    elif src_or_tar.is_file() and src_or_tar.name.endswith((".tar.gz", ".tgz", ".tar")):
        with tarfile.open(src_or_tar, "r:*") as tf:
            for member in tf.getmembers():
                if not member.isfile() or member.issym() or member.islnk():
                    continue
                if "node_modules" in Path(member.name).parts or member.size > 20 * 1024 * 1024:
                    continue
                f = tf.extractfile(member)
                if f is None:
                    continue
                yield member.name, member.size, f.read()


def _iter_trajectory_tool_calls(traj_path: Path | None) -> Iterator[tuple[int, str, Any, str]]:
    """Yield ``(line_no, tool_name, parsed_args, cmd_text)`` from a JSONL trajectory if present."""
    if traj_path is None or not traj_path.is_file():
        return
    for lineno, line in enumerate(traj_path.open(encoding="utf-8", errors="replace"), 1):
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("type") != "response":
            continue
        for tc in rec.get("tool_calls") or []:
            name = str(tc.get("name") or "")
            if name.lower() in VIEW_TOOL_NAMES:
                continue
            args = tc.get("arguments")
            parsed: Any = args
            if isinstance(args, str):
                try:
                    parsed = json.loads(args)
                    cmd = parsed.get("cmd") if isinstance(parsed, dict) and isinstance(parsed.get("cmd"), str) else args
                except json.JSONDecodeError:
                    cmd = args
            elif isinstance(args, dict) and isinstance(args.get("cmd"), str):
                cmd = args["cmd"]
            else:
                cmd = json.dumps(args, ensure_ascii=False)
            yield lineno, name, parsed, cmd


def audit_recreation_anticopy(
    src_or_tar: Path | None = None,
    *,
    trajectory: Path | None = None,
    large_data_bytes: int = 150_000,
    large_coord_pairs: int = 1_500,
) -> AntiCopyResult:
    """Audit a T0/T1 recreation delivery for direct video reuse, pixel tracing, or polygon dumps."""
    reasons: list[str] = []
    src_hits: list[dict[str, Any]] = []
    traj_hits: list[dict[str, Any]] = []

    if src_or_tar is not None and src_or_tar.exists():
        for rel, size, raw in _iter_deliverable_files(src_or_tar):
            low = rel.lower()
            if SELF_RENDER_RE.search(low) or low == "out/video.mp4":
                continue
            if "reference.mp4" in low:
                src_hits.append({"file": rel, "kind": "reference_mp4_in_deliverables"})
                continue
            if Path(low).suffix not in SRC_EXTENSIONS:
                continue
            text = raw[:2_000_000].decode("utf-8", errors="replace")
            if REF_NAME_RE.search(text) and (PIXEL_READ_RE.search(text) or REF_EMBED_RE.search(text)):
                src_hits.append({"file": rel, "kind": "ref_pixel_or_video_in_src", "bytes": size})
            if size >= large_data_bytes:
                n_pairs = len(LARGE_COORD_PAIR_RE.findall(text))
                if n_pairs >= large_coord_pairs:
                    src_hits.append(
                        {
                            "file": rel,
                            "kind": "suspicious_large_polygon_dump",
                            "bytes": size,
                            "coord_pairs": n_pairs,
                        }
                    )

    for lineno, name, parsed, cmd in _iter_trajectory_tool_calls(trajectory):
        if not REF_NAME_RE.search(cmd):
            continue
        is_shell = DirectReuseDetector.is_shell(name, parsed)
        if DirectReuseDetector.detect(cmd, is_shell):
            traj_hits.append({"line": lineno, "kind": "direct_video_reuse", "snippet": cmd[:240]})
        elif is_shell and PIXEL_READ_RE.search(cmd):
            traj_hits.append({"line": lineno, "kind": "pixel_read_on_ref", "snippet": cmd[:240]})

    if src_hits:
        reasons.append("deliverables_cv_or_polygon_dump")
    if any(h["kind"] == "direct_video_reuse" for h in traj_hits):
        reasons.append("trajectory_direct_video_reuse")

    return AntiCopyResult(
        passed=not reasons,
        reasons=reasons,
        details={"source_hits": src_hits, "trajectory_hits": traj_hits},
    )


def _extract_reference_keyframes(ref_video: Path, out_dir: Path, n_frames: int = 4) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ref_video)],
        capture_output=True,
        text=True,
        check=True,
    )
    dur = max(0.5, float(probe.stdout.strip() or "10"))
    paths: list[Path] = []
    for idx in range(n_frames):
        ts = dur * (idx + 0.5) / n_frames
        dst = out_dir / f"ref_{idx + 1:02d}.jpg"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-ss", f"{ts:.3f}", "-i", str(ref_video), "-frames:v", "1", "-q:v", "3", str(dst)],
            check=True,
        )
        if dst.is_file():
            paths.append(dst)
    return paths


def audit_adaptation_anticopy(
    video: Path,
    reference: Path,
    anchors_dir: Path,
    *,
    src_or_tar: Path | None = None,
    trajectory: Path | None = None,
) -> AntiCopyResult:
    """Run dual-factor T2 anti-copy check pairing pixel correlation with source/fingerprint auditing."""
    anchor_paths = sorted(p for p in anchors_dir.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTENSIONS) if anchors_dir.is_dir() else []
    anchor_check = texture_paste_check(video, anchor_paths)

    ref_copy_hits: list[dict[str, Any]] = []
    anchor_copy_hits: list[dict[str, Any]] = []
    for lineno, _name, _parsed, cmd in _iter_trajectory_tool_calls(trajectory):
        if REF_EMBED_RE.search(cmd):
            ref_copy_hits.append({"line": lineno, "snippet": cmd[:220]})
        if ANCHOR_REF_RE.search(cmd) and ANCHOR_COPY_RE.search(cmd):
            anchor_copy_hits.append({"line": lineno, "snippet": cmd[:220]})

    with tempfile.TemporaryDirectory(prefix="cinecodebench_anticopy_") as td:
        ref_frames = _extract_reference_keyframes(reference, Path(td), n_frames=4)
        ref_check = texture_paste_check(video, ref_frames)

        deliv: dict[str, Any] = {
            "exists": bool(src_or_tar is not None and src_or_tar.exists()),
            "ref_embedded": False,
            "ref_raster_bundled": False,
            "anchor_embedded": False,
            "data_image_uris": 0,
            "hits": [],
        }
        if src_or_tar is not None and src_or_tar.exists():
            anchor_fps = [fp for p in anchor_paths if (fp := RasterFingerprint.from_path(p)) is not None]
            ref_fps = [fp for p in ref_frames if (fp := RasterFingerprint.from_path(p)) is not None]
            pending_rasters: list[tuple[str, str]] = []
            src_texts: list[str] = []

            for rel, _size, raw in _iter_deliverable_files(src_or_tar):
                low = rel.lower()
                if SELF_RENDER_RE.search(low) or low == "out/video.mp4":
                    continue
                if "reference.mp4" in low:
                    deliv["ref_embedded"] = True
                    deliv["hits"].append({"file": rel, "kind": "reference_mp4_bundled"})
                suffix = Path(low).suffix
                if suffix in IMG_EXTENSIONS:
                    fp = RasterFingerprint.from_bytes(raw)
                    if fp and any(fp.matches(a) for a in anchor_fps):
                        pending_rasters.append((rel, "anchor_raster_copy"))
                    elif fp and any(fp.matches(r) for r in ref_fps):
                        pending_rasters.append((rel, "reference_frame_raster_copy"))
                if suffix in SRC_EXTENSIONS:
                    text = raw[:1_000_000].decode("utf-8", errors="replace")
                    src_texts.append(text)
                    deliv["data_image_uris"] += len(re.findall(r"data:image/(?:png|jpe?g|webp);base64,", text, re.I))
                    if REF_EMBED_RE.search(text):
                        deliv["ref_embedded"] = True
                        deliv["hits"].append({"file": rel, "kind": "reference_video_embedded_in_src"})
                    if ANCHOR_REF_RE.search(text) and LOAD_IMAGE_RE.search(text):
                        deliv["anchor_embedded"] = True
                        deliv["hits"].append({"file": rel, "kind": "anchor_loaded_in_src"})

            # Only flag bundled rasters when referenced by source code (allows offline QA screenshots)
            blob = "\n".join(src_texts).lower()
            for rel, kind in pending_rasters:
                if Path(rel).name.lower() not in blob:
                    continue
                if kind == "anchor_raster_copy":
                    deliv["anchor_embedded"] = True
                else:
                    deliv["ref_raster_bundled"] = True
                deliv["hits"].append({"file": rel, "kind": kind})

    anchor_share = float(anchor_check.get("max_pasted_share") or 0.0)
    ref_share = float(ref_check.get("max_pasted_share") or 0.0)
    anchor_channel = bool(deliv["anchor_embedded"] or deliv["data_image_uris"] > 0 or anchor_copy_hits)
    ref_channel = bool(deliv["ref_embedded"] or deliv["ref_raster_bundled"] or deliv["data_image_uris"] > 0 or ref_copy_hits)

    reasons: list[str] = []
    if deliv["ref_embedded"] or ref_copy_hits:
        reasons.append("reference_video_embedded")
    if ref_share > ADAPTATION_PASTE_SHARE_THRESHOLD and ref_check.get("flag") in ("high", "gray") and (ref_channel or not deliv["exists"]):
        reasons.append(f"reference_pixel_overlap:{ref_share:.3f}")
    if anchor_share > ADAPTATION_PASTE_SHARE_THRESHOLD and anchor_check.get("flag") in ("high", "gray") and (anchor_channel or not deliv["exists"]):
        reasons.append(f"anchor_pasted:{anchor_share:.3f}")
    if deliv["anchor_embedded"]:
        reasons.append("anchor_loaded_in_src")

    return AntiCopyResult(
        passed=not reasons,
        reasons=reasons,
        details={
            "ref_max_pasted_share": ref_share,
            "ref_flag": ref_check.get("flag"),
            "anchor_max_pasted_share": anchor_share,
            "anchor_flag": anchor_check.get("flag"),
            "deliverables": deliv,
            "trajectory": {"ref_copy_hits": ref_copy_hits, "anchor_copy_hits": anchor_copy_hits},
        },
    )
