"""Unit tests for anti-copy checks and candidate workspace isolation."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from cinecodebench.dataset import PackRecord
from cinecodebench.gates.anticopy import DirectReuseDetector, RasterFingerprint, audit_recreation_anticopy
from cinecodebench.runner.workspace import prepare_candidate_workspace


def test_direct_reuse_detector_precision() -> None:
    # Legitimate side-by-side inspection: out/video.mp4 is an INPUT (-i), not the output
    legit = "ffmpeg -i reference.mp4 -i out/video.mp4 -filter_complex hstack analysis/compare.png"
    assert DirectReuseDetector.detect(legit, is_shell=True) is False

    # Forbidden direct stream transcode/copy to deliverable
    bad_ffmpeg = "ffmpeg -i reference.mp4 -c:v libx264 out/video.mp4"
    assert DirectReuseDetector.detect(bad_ffmpeg, is_shell=True) is True

    bad_cp = "cp reference.mp4 out/video.mp4"
    assert DirectReuseDetector.detect(bad_cp, is_shell=True) is True

    bad_html = '<video src="reference.mp4" autoplay></video>'
    assert DirectReuseDetector.detect(bad_html, is_shell=False) is True


def test_raster_fingerprint_matches_resized_copy_only() -> None:
    # Textured gradient + checker pattern (non-constant std)
    im1 = Image.new("RGB", (192, 108))
    px = im1.load()
    for y in range(108):
        for x in range(192):
            px[x, y] = ((x * 3) % 256, (y * 5) % 256, ((x ^ y) * 2) % 256)
    im_resized = im1.resize((120, 68), Image.Resampling.BILINEAR)

    im_other = Image.new("RGB", (192, 108))
    px2 = im_other.load()
    for y in range(108):
        for x in range(192):
            px2[x, y] = ((255 - y * 2) % 256, ((x * y) // 40) % 256, (x * 7) % 256)

    fp1 = RasterFingerprint.from_image(im1)
    fp_copy = RasterFingerprint.from_image(im_resized)
    fp_other = RasterFingerprint.from_image(im_other)

    assert fp1.matches(fp_copy) is True
    assert fp1.matches(fp_other) is False


def test_recreation_anticopy_flags_polygon_dump_and_passes_clean_code(tmp_path: Path) -> None:
    clean_src = tmp_path / "clean_src"
    clean_src.mkdir()
    (clean_src / "render.js").write_text("const canvas = document.createElement('canvas');\n", encoding="utf-8")
    res_clean = audit_recreation_anticopy(clean_src)
    assert res_clean.passed is True

    bad_src = tmp_path / "bad_src"
    bad_src.mkdir()
    coords = ", ".join(f"[{i}, {i + 1}]" for i in range(1600))
    (bad_src / "traced.json").write_text("[" + coords + "]" + (" " * 140_000), encoding="utf-8")
    res_bad = audit_recreation_anticopy(bad_src)
    assert res_bad.passed is False
    assert "deliverables_cv_or_polygon_dump" in res_bad.reasons


def test_prepare_candidate_workspace_excludes_checklists(tmp_path: Path) -> None:
    pdir = tmp_path / "packs" / "shot-demo"
    (pdir / "T0").mkdir(parents=True)
    (pdir / "T1").mkdir(parents=True)
    (pdir / "T2" / "remix" / "anchors").mkdir(parents=True)
    (pdir / "checklists" / "recreation").mkdir(parents=True)
    (pdir / "checklists" / "adaptation").mkdir(parents=True)

    (pdir / "reference.mp4").write_bytes(b"fake-mp4")
    (pdir / "spec.json").write_text(json.dumps({"width": 1280, "height": 720, "fps": 30, "duration_s": 10.0, "max_duration_s": 15.0, "deliverables": ["out/video.mp4", "src/"]}))
    (pdir / "T0" / "prompt.txt").write_text("[Overview] Demo script.", encoding="utf-8")
    (pdir / "T1" / "README.md").write_text("Pure video tier.", encoding="utf-8")
    (pdir / "T2" / "remix" / "remix_spec.json").write_text(json.dumps({"schema_version": "1.0"}))
    (pdir / "T2" / "remix" / "anchors" / "anchor_01.png").write_bytes(b"png1")
    (pdir / "T2" / "remix" / "anchors" / "anchor_02.png").write_bytes(b"png2")
    (pdir / "checklists" / "recreation" / "cam.json").write_text(json.dumps({"dimension": "Cam", "checks": []}))

    pack = PackRecord(
        pack_id="shot-demo",
        struct_type="shot",
        style="flat_vector",
        scene="explainer",
        shots=1,
        duration_s=10.0,
        complexity_score=40,
        complexity_band="Low",
        has_assets=False,
        applicable_dims=("Cam",),
        spec={},
        source={},
        pack_dir=pdir,
    )

    for tier in ("T0", "T1", "T2"):
        ws = prepare_candidate_workspace(pack, tier, tmp_path / f"ws_{tier}")
        assert (ws / "INSTRUCTION.md").is_file()
        assert (ws / "reference.mp4").is_file()
        assert (ws / "spec.json").is_file()
        assert not (ws / "checklists").exists()
        if tier == "T0":
            assert (ws / "prompt.txt").is_file()
        elif tier == "T1":
            assert not (ws / "prompt.txt").exists()
            assert (ws / "README.md").is_file()
        else:
            assert (ws / "remix" / "remix_spec.json").is_file()
            assert (ws / "remix" / "anchors" / "anchor_01.png").is_file()
