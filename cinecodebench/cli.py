"""Unified CLI entry point for CineCodeBench."""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from cinecodebench import CHECKLIST_DIMS, TIERS
from cinecodebench.dataset import BenchmarkDataset
from cinecodebench.gates import (
    audit_adaptation_anticopy,
    audit_recreation_anticopy,
    reference_baseline_stats,
    run_program_gates,
)
from cinecodebench.judge import (
    JudgeClient,
    evaluate_vis,
    prepare_candidate_media,
    prepare_reference_media,
    run_session_judge,
)
from cinecodebench.runner import (
    CodexCliAdapter,
    DockerSandboxConfig,
    ShellCommandAdapter,
    prepare_candidate_workspace,
    run_in_docker_sandbox,
)
from cinecodebench.scoring import aggregate_agent, checklist_pass_rate, format_leaderboard_markdown, score_task
from cinecodebench.verify import verify_dataset


def _parse_tiers(raw: str) -> tuple[str, ...]:
    out = tuple(t.strip().upper() for t in raw.split(",") if t.strip().upper() in TIERS)
    if not out:
        raise ValueError(f"No valid tiers in {raw!r}; expected comma-separated subset of {TIERS}")
    return out


def _parse_packs(ds: BenchmarkDataset, raw: str | None) -> list[str]:
    if not raw:
        return ds.pack_ids()
    return [p.strip() for p in raw.split(",") if p.strip()]


def _find_candidate_video(run_dir: Path) -> Path | None:
    for rel in ("out/video.mp4", "video.mp4"):
        p = run_dir / rel
        if p.is_file() and p.stat().st_size > 0:
            return p
    return None


def _find_candidate_src(run_dir: Path) -> Path | None:
    for rel in ("src", "deliverables.tar.gz"):
        p = run_dir / rel
        if p.exists():
            return p
    return None


def _cmd_prepare(args: argparse.Namespace) -> int:
    ds = BenchmarkDataset(args.dataset)
    tiers = _parse_tiers(args.tiers)
    packs = _parse_packs(ds, args.packs)
    out_root = Path(args.output_dir)
    for tier in tiers:
        for pid in packs:
            pack = ds.get(pid)
            ws = out_root / pid / tier
            prepare_candidate_workspace(pack, tier, ws, copy_media=not args.symlink_media)
    print(f"Prepared {len(packs) * len(tiers)} workspaces under {out_root}")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    ds = BenchmarkDataset(args.dataset)
    tiers = _parse_tiers(args.tiers)
    packs = _parse_packs(ds, args.packs)

    if args.command:
        adapter = ShellCommandAdapter(args.command)
    elif args.codex_model:
        adapter = CodexCliAdapter(args.codex_model)
    else:
        print("Error: specify either --command or --codex-model.", file=sys.stderr)
        return 2

    cfg = DockerSandboxConfig(
        image=args.docker_image,
        cpus=args.cpus,
        memory=args.memory,
        wall_timeout_s=args.timeout_s,
        network=args.network,
    )
    out_root = Path(args.runs_dir) / args.agent
    for tier in tiers:
        for pid in packs:
            pack = ds.get(pid)
            res = run_in_docker_sandbox(pack, tier, adapter, out_root / pid / tier, config=cfg)
            print(json.dumps(res, ensure_ascii=False))
    return 0


def _cmd_gate(args: argparse.Namespace) -> int:
    ds = BenchmarkDataset(args.dataset)
    tiers = _parse_tiers(args.tiers)
    packs = _parse_packs(ds, args.packs)
    agent_dir = Path(args.runs_dir) / args.agent
    ref_cache: dict[str, dict[str, float]] = {}

    results: dict[str, Any] = {}
    passed_count = 0
    total = 0

    for pid in packs:
        pack = ds.get(pid)
        ref_cache[pid] = reference_baseline_stats(pack.reference_video)
        for tier in tiers:
            total += 1
            run_dir = agent_dir / pid / tier
            video = _find_candidate_video(run_dir)
            src = _find_candidate_src(run_dir)
            traj = run_dir / "trajectory.jsonl"

            if video is None:
                entry = {"pass": False, "reason": "missing_video"}
            else:
                prog = run_program_gates(
                    video,
                    pack.spec,
                    src=src,
                    ref_baseline=ref_cache[pid],
                )
                if tier == "T2":
                    ac = audit_adaptation_anticopy(
                        video,
                        pack.reference_video,
                        pack.anchors_dir(),
                        src_or_tar=src,
                        trajectory=traj if traj.is_file() else None,
                    )
                else:
                    ac = audit_recreation_anticopy(
                        src,
                        trajectory=traj if traj.is_file() else None,
                    )
                ok = bool(prog["pass"] and ac.passed)
                entry = {"pass": ok, "program": prog, "anticopy": ac.to_dict()}
                if ok:
                    passed_count += 1

            out_file = run_dir / "gate_result.json"
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_text(json.dumps(entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            results[f"{tier}/{pid}"] = entry

    summary_path = agent_dir / "gate_summary.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        json.dumps({"agent": args.agent, "passed": passed_count, "total": total, "tasks": results}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Gates complete for {args.agent}: {passed_count}/{total} passed -> {summary_path}")
    return 0


def _cmd_judge(args: argparse.Namespace) -> int:
    ds = BenchmarkDataset(args.dataset)
    tiers = _parse_tiers(args.tiers)
    packs = _parse_packs(ds, args.packs)
    agent_dir = Path(args.runs_dir) / args.agent
    judge_root = Path(args.output_dir) / args.agent
    ref_cache_root = Path(args.output_dir) / "_ref_media_cache"

    client = JudgeClient(
        model=args.judge_model,
        base_url=args.base_url or "",
        api_key=args.api_key or "",
        reasoning_effort=args.reasoning_effort,
    )

    ref_media: dict[str, dict[str, Any]] = {}
    for pid in packs:
        ref_media[pid] = prepare_reference_media(ds.get(pid).reference_video, ref_cache_root / pid)

    def _eval_one(tier: str, pid: str) -> tuple[str, str]:
        pack = ds.get(pid)
        run_dir = agent_dir / pid / tier
        out_dir = judge_root / pid / tier
        summary_file = out_dir / "judge_summary.json"
        if args.resume and summary_file.is_file():
            prev = json.loads(summary_file.read_text(encoding="utf-8"))
            if prev.get("status") == "ok":
                return f"{tier}/{pid}", "cached"

        gate_file = run_dir / "gate_result.json"
        if gate_file.is_file():
            gate_doc = json.loads(gate_file.read_text(encoding="utf-8"))
            if not gate_doc.get("pass"):
                out_dir.mkdir(parents=True, exist_ok=True)
                summary_file.write_text(json.dumps({"status": "gate_failed"}, indent=2) + "\n", encoding="utf-8")
                return f"{tier}/{pid}", "gate_failed"

        video = _find_candidate_video(run_dir)
        if video is None:
            out_dir.mkdir(parents=True, exist_ok=True)
            summary_file.write_text(json.dumps({"status": "missing_video"}, indent=2) + "\n", encoding="utf-8")
            return f"{tier}/{pid}", "missing_video"

        media = prepare_candidate_media(ref_media[pid], video, out_dir / "media")
        vis_res = evaluate_vis(client, tier=tier, media_paths=media, anchors_dir=pack.anchors_dir())
        (out_dir / "result_Vis.json").write_text(json.dumps(vis_res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        sess_res = run_session_judge(
            client,
            ds,
            pack,
            tier,
            video,
            media,
            out_dir / "judge_workspace",
            max_turns=args.max_turns,
            wall_timeout_s=args.wall_timeout_s,
        )
        for dim, doc in sess_res["results"].items():
            (out_dir / f"result_{dim}.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        final = {
            "status": sess_res["status"],
            "pack_id": pid,
            "tier": tier,
            "judge_model": args.judge_model,
            "vis_score": vis_res["score"],
            "valid_dims": sess_res["valid_dims"],
            "bad_dims": sess_res["bad_dims"],
            "duration_s": sess_res["duration_s"],
            "error": sess_res["error"],
        }
        summary_file.write_text(json.dumps(final, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return f"{tier}/{pid}", final["status"]

    tasks = [(t, p) for t in tiers for p in packs]
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(_eval_one, t, p) for t, p in tasks]
        for fut in as_completed(futs):
            key, status = fut.result()
            print(f"[{args.agent}] {key}: {status}", flush=True)
    return 0


def _cmd_score(args: argparse.Namespace) -> int:
    ds = BenchmarkDataset(args.dataset)
    tiers = _parse_tiers(args.tiers)
    judge_root = Path(args.judge_dir)
    agents = (
        [a.strip() for a in args.agents.split(",") if a.strip()]
        if args.agents
        else sorted(p.name for p in judge_root.iterdir() if p.is_dir() and not p.name.startswith("_"))
    )

    summaries: dict[str, Any] = {}
    for agent in agents:
        task_scores: dict[tuple[str, str], dict[str, Any]] = {}
        for tier in tiers:
            for pid in ds.pack_ids():
                tdir = judge_root / agent / pid / tier
                sfile = tdir / "judge_summary.json"
                if not sfile.is_file():
                    task_scores[(tier, pid)] = score_task({}, vis=None, eng=None, valid=False)
                    continue
                sdoc = json.loads(sfile.read_text(encoding="utf-8"))
                if sdoc.get("status") != "ok":
                    task_scores[(tier, pid)] = score_task({}, vis=None, eng=None, valid=False)
                    continue

                vis_doc = json.loads((tdir / "result_Vis.json").read_text(encoding="utf-8"))
                eng_doc = json.loads((tdir / "result_Eng.json").read_text(encoding="utf-8"))
                dim_rates: dict[str, float | None] = {}
                for dim in ds.applicable_dims(pid, tier):
                    rfile = tdir / f"result_{dim}.json"
                    if not rfile.is_file():
                        dim_rates[dim] = None
                    else:
                        dim_rates[dim] = checklist_pass_rate(json.loads(rfile.read_text(encoding="utf-8")))
                if any(v is None for v in dim_rates.values()):
                    task_scores[(tier, pid)] = score_task({}, vis=None, eng=None, valid=False)
                else:
                    task_scores[(tier, pid)] = score_task(
                        dim_rates,
                        vis=float(vis_doc["score"]),
                        eng=float(eng_doc["final_score"]),
                        valid=True,
                    )
        summaries[agent] = aggregate_agent(ds, task_scores, tiers=tiers)

    md = format_leaderboard_markdown(summaries)
    print(md)
    if args.output_json:
        Path(args.output_json).write_text(json.dumps(summaries, indent=2) + "\n", encoding="utf-8")
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    report = verify_dataset(args.dataset, check_media=not args.skip_media)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["pass"] else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="cinecodebench", description="CineCodeBench official evaluation CLI.")
    sub = ap.add_subparsers(dest="subcommand", required=True)

    p_prep = sub.add_parser("prepare", help="Assemble clean read-only candidate task workspaces.")
    p_prep.add_argument("--dataset", required=True, help="Path to CineCodeBench dataset directory")
    p_prep.add_argument("--output-dir", required=True, help="Directory to write prepared workspaces")
    p_prep.add_argument("--tiers", default="T0,T1,T2")
    p_prep.add_argument("--packs", default=None, help="Optional comma-separated pack IDs")
    p_prep.add_argument("--symlink-media", action="store_true", help="Symlink reference.mp4 instead of copying")
    p_prep.set_defaults(func=_cmd_prepare)

    p_run = sub.add_parser("run", help="Run a coding agent inside the standardized offline Docker sandbox.")
    p_run.add_argument("--dataset", required=True)
    p_run.add_argument("--runs-dir", required=True, help="Output root for candidate runs")
    p_run.add_argument("--agent", required=True, help="Agent identifier")
    p_run.add_argument("--command", default=None, help="Shell command template inside /workspace (supports {instruction})")
    p_run.add_argument("--codex-model", default=None, help="Optional Codex CLI model name")
    p_run.add_argument("--tiers", default="T0,T1,T2")
    p_run.add_argument("--packs", default=None)
    p_run.add_argument("--docker-image", default="cinecodebench-sandbox:latest")
    p_run.add_argument("--cpus", type=int, default=8)
    p_run.add_argument("--memory", default="32g")
    p_run.add_argument("--timeout-s", type=int, default=21600)
    p_run.add_argument("--network", default="none")
    p_run.set_defaults(func=_cmd_run)

    p_gate = sub.add_parser("gate", help="Run deterministic G1-G8 program checks and dual-factor anti-copy checks.")
    p_gate.add_argument("--dataset", required=True)
    p_gate.add_argument("--runs-dir", required=True)
    p_gate.add_argument("--agent", required=True)
    p_gate.add_argument("--tiers", default="T0,T1,T2")
    p_gate.add_argument("--packs", default=None)
    p_gate.set_defaults(func=_cmd_gate)

    p_judge = sub.add_parser("judge", help="Run Vis position-swapped audit and single-session VFX->Cam->Cut->Sem->Eng judge.")
    p_judge.add_argument("--dataset", required=True)
    p_judge.add_argument("--runs-dir", required=True)
    p_judge.add_argument("--output-dir", required=True)
    p_judge.add_argument("--agent", required=True)
    p_judge.add_argument("--judge-model", required=True, help="OpenAI-compatible multimodal judge model ID")
    p_judge.add_argument("--base-url", default=None, help="API base URL (defaults to OPENAI_BASE_URL)")
    p_judge.add_argument("--api-key", default=None, help="API key (defaults to OPENAI_API_KEY)")
    p_judge.add_argument("--reasoning-effort", default=None, help="Optional reasoning effort (e.g. high)")
    p_judge.add_argument("--tiers", default="T0,T1,T2")
    p_judge.add_argument("--packs", default=None)
    p_judge.add_argument("--workers", type=int, default=4)
    p_judge.add_argument("--max-turns", type=int, default=80)
    p_judge.add_argument("--wall-timeout-s", type=int, default=1800)
    p_judge.add_argument("--resume", action="store_true")
    p_judge.set_defaults(func=_cmd_judge)

    p_score = sub.add_parser("score", help="Aggregate judge results into continuous, strict, and complexity leaderboards.")
    p_score.add_argument("--dataset", required=True)
    p_score.add_argument("--judge-dir", required=True)
    p_score.add_argument("--agents", default=None, help="Comma-separated agent names (default: all subdirs)")
    p_score.add_argument("--tiers", default="T0,T1,T2")
    p_score.add_argument("--output-json", default=None)
    p_score.set_defaults(func=_cmd_score)

    p_ver = sub.add_parser("verify", help="Run the six deterministic dataset integrity and zero-leakage checks.")
    p_ver.add_argument("--dataset", required=True)
    p_ver.add_argument("--skip-media", action="store_true", help="Skip ffprobe decoding of reference.mp4")
    p_ver.set_defaults(func=_cmd_verify)

    return ap


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
