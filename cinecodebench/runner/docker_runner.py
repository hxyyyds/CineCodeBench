"""Standardized offline Docker sandbox runner and pluggable coding-agent adapter interface."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cinecodebench.dataset import PackRecord
from cinecodebench.runner.workspace import prepare_candidate_workspace


@dataclass
class DockerSandboxConfig:
    """Resource and isolation settings for the standardized CineCodeBench container (Appendix D)."""

    image: str = "cinecodebench-sandbox:latest"
    cpus: int = 8
    memory: str = "32g"
    wall_timeout_s: int = 21600  # 6 hours
    network: str = "none"
    extra_env: dict[str, str] = field(default_factory=dict)


class AgentAdapter(ABC):
    """Pluggable interface for invoking any coding agent inside the CineCodeBench sandbox.

    Implement ``build_command`` to return the shell command executed inside ``/workspace``
    reading ``INSTRUCTION.md`` and producing ``out/video.mp4`` plus ``src/``.
    """

    @abstractmethod
    def build_command(self, instruction_path: str = "INSTRUCTION.md") -> list[str]:
        """Return the container command tokens to invoke the coding agent."""

    def extra_mounts(self) -> list[tuple[Path, str, bool]]:
        """Optional ``(host_path, container_path, read_only)`` bind mounts."""
        return []

    def extra_env(self) -> dict[str, str]:
        """Optional environment variables forwarded into the container."""
        return {}


class ShellCommandAdapter(AgentAdapter):
    """Generic adapter executing any user-supplied shell command template inside ``/workspace``.

    The template may reference ``{instruction}`` (default ``INSTRUCTION.md``).
    Example: ``python3 /opt/my_agent/run.py --prompt {instruction}``
    """

    def __init__(self, command_template: str, *, env: dict[str, str] | None = None) -> None:
        self.command_template = command_template
        self._env = dict(env or {})

    def build_command(self, instruction_path: str = "INSTRUCTION.md") -> list[str]:
        rendered = self.command_template.format(instruction=shlex.quote(instruction_path))
        return ["bash", "-lc", rendered]

    def extra_env(self) -> dict[str, str]:
        return dict(self._env)


class CodexCliAdapter(AgentAdapter):
    """Example adapter invoking an OpenAI-compatible Codex CLI inside the sandbox."""

    def __init__(self, model: str, *, api_key_env: str = "OPENAI_API_KEY", base_url_env: str = "OPENAI_BASE_URL") -> None:
        self.model = model
        self.api_key_env = api_key_env
        self.base_url_env = base_url_env

    def build_command(self, instruction_path: str = "INSTRUCTION.md") -> list[str]:
        cmd = f"codex exec --model {shlex.quote(self.model)} --full-auto - < {shlex.quote(instruction_path)}"
        return ["bash", "-lc", cmd]

    def extra_env(self) -> dict[str, str]:
        env: dict[str, str] = {}
        for key in (self.api_key_env, self.base_url_env):
            if os.environ.get(key):
                env[key] = os.environ[key]
        return env


def run_in_docker_sandbox(
    pack: PackRecord,
    tier: str,
    adapter: AgentAdapter,
    output_dir: Path,
    *,
    config: DockerSandboxConfig | None = None,
) -> dict[str, Any]:
    """Prepare a clean task workspace, execute ``adapter`` inside Docker, and archive deliverables."""
    cfg = config or DockerSandboxConfig()
    output_dir.mkdir(parents=True, exist_ok=True)
    ws_dir = output_dir / "workspace"
    prepare_candidate_workspace(pack, tier, ws_dir, copy_media=True)

    docker_cmd: list[str] = [
        "docker",
        "run",
        "--rm",
        f"--cpus={cfg.cpus}",
        f"--memory={cfg.memory}",
        f"--network={cfg.network}",
        "-v",
        f"{ws_dir.resolve()}:/workspace",
        "-w",
        "/workspace",
    ]
    for host_p, cont_p, ro in adapter.extra_mounts():
        mode = "ro" if ro else "rw"
        docker_cmd.extend(["-v", f"{host_p.resolve()}:{cont_p}:{mode}"])

    merged_env = dict(cfg.extra_env)
    merged_env.update(adapter.extra_env())
    for k, v in merged_env.items():
        docker_cmd.extend(["-e", f"{k}={v}"])

    docker_cmd.append(cfg.image)
    docker_cmd.extend(adapter.build_command("INSTRUCTION.md"))

    t0 = time.time()
    timed_out = False
    returncode = -1
    log_path = output_dir / "agent.log"
    try:
        with log_path.open("w", encoding="utf-8") as log_f:
            proc = subprocess.run(
                docker_cmd,
                stdout=log_f,
                stderr=subprocess.STDOUT,
                timeout=cfg.wall_timeout_s,
            )
            returncode = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True

    # Copy deliverables to canonical run output paths
    delivered_video = ws_dir / "out" / "video.mp4"
    delivered_src = ws_dir / "src"
    out_video = output_dir / "out" / "video.mp4"
    out_src = output_dir / "src"
    if delivered_video.is_file():
        out_video.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(delivered_video, out_video)
    if delivered_src.is_dir():
        if out_src.exists():
            shutil.rmtree(out_src)
        shutil.copytree(delivered_src, out_src, symlinks=False)

    return {
        "pack_id": pack.pack_id,
        "tier": tier.upper(),
        "returncode": returncode,
        "timed_out": timed_out,
        "duration_s": round(time.time() - t0, 1),
        "video_delivered": out_video.is_file() and out_video.stat().st_size > 0,
        "src_delivered": out_src.is_dir(),
        "output_dir": str(output_dir),
    }
