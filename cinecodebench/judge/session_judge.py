"""Unified single-session judge orchestrating VFX -> Cam -> Cut -> Sem -> Eng."""
from __future__ import annotations

import json
import os
import re
import resource
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from cinecodebench import PROMPTS_DIR, SESSION_DIM_ORDER
from cinecodebench.dataset import BenchmarkDataset, PackRecord
from cinecodebench.judge.llm_client import JudgeClient, encode_image_b64
from cinecodebench.judge.vis_judge import snap_quality_tier
from cinecodebench.sanitize import sanitize_checklist_items

DIM_DISPLAY_NAMES: dict[str, dict[str, str]] = {
    "VFX": {"recreation": "Visual Effects", "adaptation": "Visual Effects"},
    "Cam": {"recreation": "Camera Motion & Shot Dynamics", "adaptation": "Camera Motion & Shot Dynamics"},
    "Cut": {"recreation": "Shot Transitions", "adaptation": "Shot Transitions"},
    "Sem": {"recreation": "Semantic Fidelity", "adaptation": "Controlled Adaptation & Semantic Fidelity"},
    "Eng": {"recreation": "Engineering Quality", "adaptation": "Engineering Quality"},
}

ENG_DIAGNOSTIC_KEYS: tuple[str, ...] = (
    "render_artifacts",
    "layout_clipping",
    "static_slideshow",
    "temporal_stability",
    "cut_hygiene",
)

TASK_LEAD_RECREATION = (
    "You are a video evaluator. A candidate model has programmatically reproduced a real video using code. "
    "Inspect the reproduced video against the checklist below, judging each item strictly as `pass` "
    "(satisfied) or `fail` (not satisfied)."
)

TASK_LEAD_ADAPTATION = (
    "You are a video evaluator. A candidate model has completed a **Controlled Theme Adaptation** task based on "
    "a reference video — inheriting the reference video's art style, shot structure, camera movements, "
    "transitions, visual effects dynamics, and natural motion mechanics purely in code, while replacing the "
    "theme, subjects, props, scenes, color palette, visual effects carriers, and on-screen copy with the "
    "specified new content. Inspect the adapted candidate video strictly against the checklist and "
    "dimension-specific rules below, judging each item strictly as `pass` (satisfied) or `fail` (not satisfied)."
)

SESSION_SYSTEM_PROMPT = (
    "You are a strict, visually grounded video evaluation agent. "
    "You have four tools operating inside the current evaluation workspace: `read_file`, `run_bash`, "
    "`view_images`, and `write_file`. Always inspect actual frames extracted from `reference.mp4` and "
    "`video.mp4` before judging any visual item; never guess. "
    "A fast single-pass helper `extract_pairs.py` is installed in the workspace: "
    "`python3 extract_pairs.py --out scratch/pairs.jpg t1 t2 t3 ...` produces labeled side-by-side "
    "(`REF | CAND`) contact sheets. Follow the dimension order strictly, read `eng_materials/` ONLY "
    "when evaluating Eng, and write validated JSON to each required `result_<DIM>.json` file."
)

AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a UTF-8 text, JSON, or Markdown file inside the evaluation workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path inside the workspace"},
                    "start_line": {"type": "integer", "description": "Optional 1-indexed start line"},
                    "end_line": {"type": "integer", "description": "Optional 1-indexed end line (inclusive)"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_bash",
            "description": "Run a shell command (ffmpeg, ffprobe, python3, etc.) with cwd set to the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to run"},
                    "timeout_s": {"type": "integer", "description": "Timeout in seconds (default 60, max 120)"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "view_images",
            "description": "Inspect one or more JPG/PNG images in the workspace visually (up to 12 per call).",
            "parameters": {
                "type": "object",
                "properties": {
                    "paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Relative paths to images inside the workspace",
                    }
                },
                "required": ["paths"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write a JSON output file (e.g. result_VFX.json) in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path to write"},
                    "content": {"type": "string", "description": "Full UTF-8 file content"},
                },
                "required": ["path", "content"],
            },
        },
    },
]


def _strip_title_line(md_text: str) -> str:
    lines = md_text.strip().splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    return "\n".join(lines).strip()


def _reference_block(dim: str, is_adaptation: bool, has_assets: bool) -> str:
    if not is_adaptation:
        return (
            "- **Reference video**: `reference.mp4`. The source video for this task; use it as the execution, "
            "motion, transition, effects, and objective baseline according to the boundaries in "
            '"Dimension-Specific Rules".'
        )
    lines = [
        "- **Reference video**: `reference.mp4`. Read-only source video for theme adaptation; use it solely "
        "as the baseline for shot structure, camera movement, transitions, visual effects dynamics, natural "
        "motion, and zero-residual checks. Do NOT penalize because new subjects, color palette, or on-screen "
        'copy differ from the reference appearance; see "Dimension-Specific Rules" for exact boundaries.'
    ]
    if dim == "Sem":
        lines.append(
            "- **Target theme anchors and specification**: `remix_anchors/` (`anchor_01.png`, `anchor_02.png`) "
            "and `remix_spec.json`. The sole target appearance and copy specification for new subjects, palette, "
            'materials, and on-screen copy; see "Dimension-Specific Rules" for exact boundaries.'
        )
        if has_assets:
            lines.append(
                "- **Structured adaptation assets**: `remix_assets/` (e.g., `data.json`, `copy.json`, "
                "`brand_logo.svg`). Whenever a checklist item verifies structured numeric data, multi-screen "
                "copy tables, or vector brand logos, use the exact contents of files in this directory as the "
                "sole ground truth."
            )
    return "\n".join(lines)


def render_dimension_prompt(
    dim: str,
    tier: str,
    checklist_items: list[dict[str, Any]] | None,
    *,
    has_assets: bool = False,
) -> str:
    """Render the self-contained workspace prompt for one dimension with strict metadata stripping."""
    is_adaptation = tier.upper() == "T2"
    mode = "adaptation" if is_adaptation else "recreation"
    rule_path = PROMPTS_DIR / "judge" / dim.lower() / f"{mode}.md"
    rule_text = rule_path.read_text(encoding="utf-8")

    if dim == "Eng":
        return rule_text

    assert checklist_items is not None
    sanitized = sanitize_checklist_items(checklist_items, dim)
    template = (PROMPTS_DIR / "judge" / "session" / "checklist_template.md").read_text(encoding="utf-8")
    payload = json.dumps({"items": sanitized}, indent=2, ensure_ascii=False)

    rendered = template
    replacements = {
        "{{TASK_LEAD}}": TASK_LEAD_ADAPTATION if is_adaptation else TASK_LEAD_RECREATION,
        "{{VIDEO_PATH}}": "video.mp4",
        "{{REFERENCE_BLOCK}}": _reference_block(dim, is_adaptation, has_assets),
        "{{CHECKLIST_JSON}}": payload,
        "{{DIMENSION_NAME}}": DIM_DISPLAY_NAMES[dim][mode],
        "{{DIMENSION_RULES}}": _strip_title_line(rule_text),
        "{{RESULT_PATH}}": f"result_{dim}.json",
    }
    for key, val in replacements.items():
        rendered = rendered.replace(key, val)
    return rendered


def build_master_prompt(dims: list[str], *, is_adaptation: bool, has_assets: bool) -> str:
    """Render the single-session master prompt scheduling active dimensions in fixed order."""
    template = (PROMPTS_DIR / "judge" / "session" / "master.md").read_text(encoding="utf-8")
    spec_lines = [
        f"- Dimension **{d}**: read `prompts/{d.lower()}.md` -> write `result_{d}.json`" for d in dims
    ]
    materials = [
        "- `video.mp4`: candidate video",
        "- `reference.mp4`: read-only reference video",
    ]
    if is_adaptation:
        if has_assets:
            materials.append("- `remix_spec.json`, `remix_anchors/`, and `remix_assets/`: target adaptation materials")
        else:
            materials.append("- `remix_spec.json` and `remix_anchors/`: target adaptation specification and visual anchors")
    if "Eng" in dims:
        if len(dims) > 1:
            others = ", ".join(d for d in dims if d != "Eng")
            materials.append(
                f"- `eng_materials/motion_panorama.png` and `eng_materials/motion_report.json`: "
                f"for Dimension Eng only; do not read `eng_materials/` while evaluating {others}"
            )
        else:
            materials.append(
                "- `eng_materials/motion_panorama.png` and `eng_materials/motion_report.json`: "
                "motion diagnostics for Dimension Eng"
            )
    materials.append("- `scratch/`: shared working directory for extracted frames")

    rendered = template
    rendered = rendered.replace("{{DIMS_CSV}}", ", ".join(dims))
    rendered = rendered.replace("{{DIM_SPEC_LIST}}", "\n".join(spec_lines))
    rendered = rendered.replace("{{MATERIALS_BLOCK}}", "\n".join(materials))
    rendered = rendered.replace("{{DIMS_ARROW}}", " -> ".join(dims))
    return rendered


def validate_dimension_result(
    dim: str,
    result_path: Path,
    expected_ids: list[str] | None = None,
) -> tuple[bool, str]:
    """Validate a written ``result_<DIM>.json`` output file."""
    if not result_path.is_file():
        return False, "missing_file"
    try:
        doc = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return False, f"invalid_json:{exc}"
    if not isinstance(doc, dict):
        return False, "root_not_object"
    if doc.get("status") != "ok":
        return False, f"status={doc.get('status')!r}"

    if dim == "Eng":
        score = snap_quality_tier(doc.get("final_score"))
        if score is None:
            return False, f"invalid_final_score:{doc.get('final_score')!r}"
        diags = doc.get("diagnostics")
        if not isinstance(diags, dict):
            return False, "missing_diagnostics"
        missing = [k for k in ENG_DIAGNOSTIC_KEYS if not isinstance(diags.get(k), dict)]
        if missing:
            return False, f"missing_diagnostics:{missing}"
        return True, "ok"

    items = doc.get("items")
    if not isinstance(items, list) or not items:
        return False, "empty_items"
    seen: dict[str, str] = {}
    for entry in items:
        if not isinstance(entry, dict):
            return False, "non_object_item"
        cid = str(entry.get("id") or "")
        verdict = str(entry.get("verdict") or "").lower()
        if not cid or verdict not in ("pass", "fail"):
            return False, f"bad_item:{cid}:{verdict}"
        seen[cid] = verdict
    if expected_ids is not None:
        missing = [cid for cid in expected_ids if cid not in seen]
        if missing:
            return False, f"missing_ids:{missing[:5]}"
    return True, "ok"


def _safe_ws_path(ws: Path, rel: str, *, allow_symlink_read: bool = True) -> Path:
    if not rel or rel.startswith("/") or ".." in Path(rel).parts:
        raise ValueError(f"Path must be relative inside workspace: {rel!r}")
    target = ws / rel
    if not allow_symlink_read and target.is_symlink():
        raise ValueError(f"Cannot write to read-only symlink: {rel!r}")
    return target


def _prune_old_images(messages: list[dict[str, Any]], max_images: int = 44, keep_recent: int = 22) -> None:
    img_locs: list[tuple[int, int]] = []
    for mi, msg in enumerate(messages):
        content = msg.get("content")
        if isinstance(content, list):
            for pi, part in enumerate(content):
                if isinstance(part, dict) and part.get("type") == "image_url":
                    img_locs.append((mi, pi))
    if len(img_locs) <= max_images:
        return
    for mi, pi in img_locs[: len(img_locs) - keep_recent]:
        messages[mi]["content"][pi] = {"type": "text", "text": "[earlier inspected frame omitted to stay within context budget]"}


def _prepare_session_workspace(
    dataset: BenchmarkDataset,
    pack: PackRecord,
    tier: str,
    cand_video: Path,
    media_paths: dict[str, Path],
    ws: Path,
) -> tuple[list[str], dict[str, list[str]], str]:
    """Assemble the blind read-only workspace for single-session judging."""
    if ws.exists():
        shutil.rmtree(ws)
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "prompts").mkdir()
    (ws / "scratch").mkdir()
    (ws / "eng_materials").mkdir()

    (ws / "video.mp4").symlink_to(cand_video.resolve())
    (ws / "reference.mp4").symlink_to(pack.reference_video.resolve())
    shutil.copy2(Path(__file__).with_name("extract_pairs.py"), ws / "extract_pairs.py")
    (ws / "eng_materials" / "motion_report.json").symlink_to(media_paths["motion_report"].resolve())
    (ws / "eng_materials" / "motion_panorama.png").symlink_to(media_paths["motion_panorama"].resolve())

    is_adaptation = tier.upper() == "T2"
    has_assets = is_adaptation and pack.assets_dir().is_dir() and any(pack.assets_dir().iterdir())
    if is_adaptation:
        (ws / "remix_spec.json").symlink_to(pack.remix_spec_path().resolve())
        (ws / "remix_anchors").symlink_to(pack.anchors_dir().resolve())
        if has_assets:
            (ws / "remix_assets").symlink_to(pack.assets_dir().resolve())

    active_dims: list[str] = []
    expected_ids: dict[str, list[str]] = {}
    for dim in SESSION_DIM_ORDER:
        if dim == "Eng":
            prompt_text = render_dimension_prompt("Eng", tier, None, has_assets=has_assets)
            (ws / "prompts" / "eng.md").write_text(prompt_text, encoding="utf-8")
            active_dims.append("Eng")
            continue
        raw_items = dataset.load_checklist(pack.pack_id, tier, dim)
        if not raw_items:
            continue
        prompt_text = render_dimension_prompt(dim, tier, raw_items, has_assets=has_assets)
        (ws / "prompts" / f"{dim.lower()}.md").write_text(prompt_text, encoding="utf-8")
        active_dims.append(dim)
        expected_ids[dim] = [str(it["id"]) for it in raw_items]

    master_prompt = build_master_prompt(active_dims, is_adaptation=is_adaptation, has_assets=has_assets)
    return active_dims, expected_ids, master_prompt


def run_session_judge(
    client: JudgeClient,
    dataset: BenchmarkDataset,
    pack: PackRecord,
    tier: str,
    cand_video: Path,
    media_paths: dict[str, Path],
    ws: Path,
    *,
    max_turns: int = 80,
    wall_timeout_s: int = 1800,
) -> dict[str, Any]:
    """Execute the single-session VFX -> Cam -> Cut -> Sem -> Eng judge and collect validated JSON results."""
    t0 = time.time()
    active_dims, expected_ids, master_prompt = _prepare_session_workspace(
        dataset, pack, tier, cand_video, media_paths, ws
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SESSION_SYSTEM_PROMPT},
        {"role": "user", "content": master_prompt},
    ]
    usage_totals = {"prompt_tokens": 0, "completion_tokens": 0, "turns": 0, "images_viewed": 0}
    nudges = 0
    last_err = ""

    def _status() -> tuple[list[str], list[str]]:
        ok_dims, bad_dims = [], []
        for d in active_dims:
            ok, err = validate_dimension_result(d, ws / f"result_{d}.json", expected_ids.get(d))
            if ok:
                ok_dims.append(d)
            else:
                bad_dims.append(f"{d}:{err}")
        return ok_dims, bad_dims

    for turn in range(1, max_turns + 1):
        if time.time() - t0 > wall_timeout_s:
            last_err = f"wall_timeout_{wall_timeout_s}s"
            break
        _prune_old_images(messages)

        try:
            msg, usage = client.chat_stream(messages, tools=AGENT_TOOLS)
        except Exception as exc:  # noqa: BLE001
            last_err = f"turn_{turn}_api:{exc}"
            break

        usage_totals["turns"] += 1
        usage_totals["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        usage_totals["completion_tokens"] += int(usage.get("completion_tokens") or 0)
        messages.append(msg)

        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            ok_dims, bad_dims = _status()
            if not bad_dims:
                break
            nudges += 1
            if nudges > 3:
                last_err = f"incomplete_after_nudges:{bad_dims}"
                break
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Some required output files are missing or invalid: "
                        + ", ".join(bad_dims)
                        + ". Do not redo already valid files ("
                        + (", ".join(ok_dims) if ok_dims else "none")
                        + "). Write valid JSON for ONLY the remaining dimensions and reply DONE."
                    ),
                }
            )
            continue

        for tc in tool_calls:
            tc_id = tc["id"]
            fname = (tc.get("function") or {}).get("name") or ""
            raw_args = (tc.get("function") or {}).get("arguments") or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                if not isinstance(args, dict):
                    args = {}
            except ValueError as exc:
                messages.append({"role": "tool", "tool_call_id": tc_id, "content": f"ERROR: invalid JSON arguments: {exc}"})
                continue

            if fname == "read_file":
                try:
                    p = _safe_ws_path(ws, str(args.get("path") or ""))
                    if not p.is_file():
                        out_txt = f"ERROR: file not found: {args.get('path')}"
                    else:
                        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
                        sl = max(1, int(args.get("start_line") or 1))
                        el = int(args.get("end_line") or len(lines))
                        chunk = "\n".join(lines[sl - 1 : el])
                        out_txt = chunk[:36000] + ("\n...[truncated]" if len(chunk) > 36000 else "")
                except Exception as exc:  # noqa: BLE001
                    out_txt = f"ERROR: {exc}"
                messages.append({"role": "tool", "tool_call_id": tc_id, "content": out_txt})

            elif fname == "run_bash":
                cmd = str(args.get("command") or "")
                tlim = min(120, max(5, int(args.get("timeout_s") or 60)))
                try:
                    def _pre() -> None:
                        os.setsid()
                        try:
                            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
                        except Exception:
                            pass

                    sub_env = dict(os.environ)
                    sub_env.update(
                        {
                            "OMP_NUM_THREADS": "1",
                            "OPENBLAS_NUM_THREADS": "1",
                            "MKL_NUM_THREADS": "1",
                            "NUMEXPR_NUM_THREADS": "1",
                            "OPENCV_FOR_THREADS_NUM": "1",
                        }
                    )
                    proc = subprocess.run(
                        ["bash", "-lc", cmd],
                        cwd=str(ws),
                        env=sub_env,
                        capture_output=True,
                        text=True,
                        timeout=tlim,
                        preexec_fn=_pre,
                    )
                    out = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
                    if len(out) > 12000:
                        out = out[:9000] + "\n...[truncated]...\n" + out[-2500:]
                    out_txt = f"exit_code={proc.returncode}\n{out}".strip()
                except subprocess.TimeoutExpired:
                    out_txt = f"ERROR: command timed out after {tlim}s"
                except Exception as exc:  # noqa: BLE001
                    out_txt = f"ERROR: {exc}"
                messages.append({"role": "tool", "tool_call_id": tc_id, "content": out_txt})

            elif fname in ("view_images", "view_image"):
                paths = args.get("paths") or ([args["path"]] if args.get("path") else [])
                if not isinstance(paths, list) or not paths:
                    messages.append({"role": "tool", "tool_call_id": tc_id, "content": "ERROR: provide non-empty paths list"})
                    continue
                parts: list[dict[str, Any]] = []
                shown = 0
                for rel in paths[:12]:
                    try:
                        p = _safe_ws_path(ws, str(rel))
                        if not p.is_file():
                            parts.append({"type": "text", "text": f"Missing image: {rel}"})
                            continue
                        mime, b64 = encode_image_b64(p)
                        parts.append({"type": "text", "text": f"Image `{rel}`:"})
                        parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
                        shown += 1
                    except Exception as exc:  # noqa: BLE001
                        parts.append({"type": "text", "text": f"Error loading {rel}: {exc}"})
                usage_totals["images_viewed"] += shown
                messages.append({"role": "tool", "tool_call_id": tc_id, "content": parts})

            elif fname == "write_file":
                rel = str(args.get("path") or "")
                content = str(args.get("content") or "")
                try:
                    if rel.startswith(("prompts/", "eng_materials/")) or rel in ("video.mp4", "reference.mp4", "extract_pairs.py"):
                        raise ValueError(f"Cannot overwrite read-only workspace input: {rel}")
                    p = _safe_ws_path(ws, rel, allow_symlink_read=False)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    tmp = p.with_suffix(p.suffix + ".tmp")
                    tmp.write_text(content, encoding="utf-8")
                    tmp.replace(p)
                    m_res = re.fullmatch(r"result_(VFX|Cam|Cut|Sem|Eng)\.json", p.name)
                    if m_res:
                        dk = m_res.group(1)
                        ok_v, err_v = validate_dimension_result(dk, p, expected_ids.get(dk))
                        out_txt = (
                            f"OK: wrote {rel} — schema and all required IDs validated."
                            if ok_v
                            else f"WARNING: wrote {rel}, but validation failed ({err_v}). Fix and rewrite {rel}."
                        )
                    else:
                        out_txt = f"OK: wrote {rel} ({len(content)} chars)."
                except Exception as exc:  # noqa: BLE001
                    out_txt = f"ERROR: {exc}"
                messages.append({"role": "tool", "tool_call_id": tc_id, "content": out_txt})

            else:
                messages.append({"role": "tool", "tool_call_id": tc_id, "content": f"ERROR: unknown tool {fname!r}"})

        _, bad_dims = _status()
        if not bad_dims:
            break

    ok_dims, bad_dims = _status()
    results: dict[str, Any] = {}
    for d in ok_dims:
        results[d] = json.loads((ws / f"result_{d}.json").read_text(encoding="utf-8"))

    return {
        "status": "ok" if not bad_dims else "incomplete",
        "valid_dims": ok_dims,
        "bad_dims": bad_dims,
        "results": results,
        "usage": usage_totals,
        "duration_s": round(time.time() - t0, 1),
        "error": last_err,
    }
