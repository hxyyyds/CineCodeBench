<div align="center">

<h1>🎬 CineCodeBench</h1>

<h3><em>A Fine-Grained, Checklist-Grounded Benchmark for Programmatic Video Recreation and Controlled Adaptation</em></h3>

<p>
  <a href="https://arxiv.org/abs/2612.44383"><img src="https://img.shields.io/badge/arXiv-2612.44383-b31b1b?style=for-the-badge&logo=arxiv&logoColor=white" alt="arXiv Paper" /></a>
  <a href="https://huggingface.co/datasets/hxy666/CineCodeBench"><img src="https://img.shields.io/badge/HuggingFace-Dataset-ffd21e?style=for-the-badge&logo=huggingface&logoColor=black" alt="HuggingFace Dataset" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-2ea44f?style=for-the-badge" alt="Apache-2.0 License" /></a>
  <img src="https://img.shields.io/badge/Python-3.10+-3776ab?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Sandbox-Offline%20CPU%20Docker-2496ed?style=for-the-badge&logo=docker&logoColor=white" alt="Offline CPU Docker Sandbox" />
</p>

<p>
  <a href="#-benchmark-overview">Overview</a> •
  <a href="#-official-leaderboard">Leaderboard</a> •
  <a href="#-key-diagnostic-findings">Key Findings</a> •
  <a href="#-quickstart">Quickstart</a> •
  <a href="#-citation">Citation</a>
</p>

<br/>

<img src="assets/fig1_teaser.png" width="98%" alt="CineCodeBench Overview" />
<p><sub><b>Figure 1:</b> Overview of <b>CineCodeBench</b> — 137 multi-style reference clips, three aligned diagnostic tiers (<b>T0</b> Prompt-Guided Recreation, <b>T1</b> Pure-Video Recreation, <b>T2</b> Controlled Theme Adaptation), and six complementary evaluation dimensions grounded in 16,923 verifiable checks.</sub></p>

</div>

---

## 🔥 News

- **[2026.12]** 🚀 Released the official **CineCodeBench** evaluation harness, offline CPU Docker sandbox, deterministic G1–G8 + anti-copy gates, and six-dimension automated judging suite.
- **[2026.12]** 📄 Released our technical report on [arXiv (2612.44383)](https://arxiv.org/abs/2612.44383).
- **[2026.12]** 🤗 Released the evaluation dataset (137 reference clips, 411 aligned tasks, 16,923 checks, visual anchors & structured assets) on [Hugging Face](https://huggingface.co/datasets/hxy666/CineCodeBench).

---

## 🎯 Benchmark Overview

Coding agents can now write executable Canvas, SVG, Three.js, Manim, or Blender code to render playable videos—yet **do they master dynamic visual direction, or merely assemble animated slideshows?**

**CineCodeBench** rigorously diagnoses programmatic video synthesis across **137 multi-style clips**, **411 aligned tasks**, and **16,923 verifiable checks** backed by dual-model cross-audit, human adjudication, and **95.9% human blind-audit agreement**.

| Clips | Aligned Tasks | Verifiable Checks | Dimensions | Visual Diversity | Judge–Human Agreement |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **137** *(81.7 min)* | **411** *(T0 / T1 / T2)* | **16,923** *(11,374 unique)* | **6** *(4 Check + 2 Qual)* | **12** Styles × **10** Scenarios | **95.9%** *(40-clip blind audit)* |

<div align="center">
  <img src="assets/fig_stats.png" width="96%" alt="CineCodeBench Dataset Statistics" />
  <p><sub><b>Figure 2:</b> Dataset composition across 12 visual styles and 10 application scenarios, three-tier assertion totals (16,923 checks), and clip duration and structural-type distribution (77 VFX-Intensive / 55 Multi-Shot / 5 Single-Shot).</sub></p>
</div>

### Three Aligned Diagnostic Tiers

- **T0 — Prompt-Guided Recreation**: Replicate the reference clip with `reference.mp4`, `spec.json`, and a shot-by-shot textual prompt (`prompt.txt`).
- **T1 — Pure-Video Recreation**: Replicate the identical clip **without `prompt.txt`**, isolating native video-to-code visual parsing and motion modeling.
- **T2 — Controlled Theme Adaptation**: Preserve the reference clip's camera choreography, transitions, timing, and VFX while replacing visual theme, entities, and copy according to `remix_spec.json`, two visual anchors (`anchor_01.png`, `anchor_02.png`), and optional structured assets (31 clips).

### Six Complementary Dimensions & Geometric Scoring

- **Verifiable Checklists (`Check`)**: Camera Motion & Shot Dynamics (`Cam`, 137/137 clips), Shot Transitions (`Cut`, 130/137 clips with shot transitions), Visual Effects (`VFX`, 87/137 clips with dynamic effects), and Semantic Fidelity (`Sem`, 137/137 clips). Missing `cut.json` or `vfx.json` files in a clip pack indicate `N/A` and are omitted from that clip's dimension average.
- **Perceptual & Engineering Quality (`Qual`)**: Visual Craft (`Vis`, position-swapped 5-level comparison) and Engineering Quality (`Eng`, full-frame CPU motion/freeze/optical-flow diagnostics + 5-level audit).

$$\mathrm{Check} = \frac{1}{|D|}\sum_{d \in D} s_d, \qquad \mathrm{Qual} = \frac{\mathrm{Vis} + \mathrm{Eng}}{2}, \qquad \mathrm{Overall} = \sqrt{\mathrm{Check} \times \mathrm{Qual}}, \qquad \mathrm{Strict} = \sqrt{\mathrm{Check}_{0/1} \times \mathrm{Qual}}$$

<div align="center">
  <img src="assets/fig2_pipeline.png" width="96%" alt="Human-AI Construction and Verification Pipeline" />
  <p><sub><b>Figure 3:</b> Multi-agent synthesis, dual-model blind cross-audit, human adjudication, and six deterministic verification checks ensure 1:1 tier alignment and zero metadata leakage.</sub></p>
</div>

---

## 🏆 Official Leaderboard

<div align="center">
  <img src="assets/fig0_headline.png" width="96%" alt="Headline Results across Seven Frontier Agents" />
  <p><sub><b>Figure 4:</b> Three-tier macro capability profiles across seven frontier agents (left) and Continuous Overall vs. Dimension-Level Strict scores (right).</sub></p>
</div>

All scores are on a **0–100** scale across **411 tasks** (137 clips × 3 tiers), using fixed applicable denominators (`Cam`/`Sem`/`Vis`/`Eng`: 137, `Cut`: 130, `VFX`: 87 per tier; undelivered or gate-failed runs receive `0.0`):

| Rank | Agent | Valid | Cam | Cut | VFX | Sem | Vis | Eng | T0 | T1 | T2 | Overall | Strict |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 🥇 | **GPT-6.2-Sol (Codex)** | **410** | **84.7** | **94.4** | **76.9** | **91.9** | **73.7** | **84.0** | **87.0** | **83.0** | **79.4** | **83.1** | **59.1** |
| 🥈 | **Gemini 4 Neon (Antigravity)** | **410** | 79.5 | 91.7 | 74.1 | 91.7 | 64.4 | 77.8 | 81.3 | 76.8 | 74.9 | 77.7 | 50.3 |
| 🥉 | **Kimi-K3.1-Pro (Codex)** | 399 | 45.3 | 62.6 | 31.9 | 62.3 | 48.5 | 46.6 | 64.6 | 37.9 | 44.2 | 48.9 | 16.4 |
| 4 | DeepSeek-V4.1-Flash-1017 (Codex) | 362 | 39.3 | 60.5 | 29.4 | 53.5 | 40.3 | 40.9 | 56.3 | 30.1 | 42.3 | 42.9 | 12.7 |
| 5 | Step-5-Preview (Codex) | 383 | 21.8 | 44.0 | 11.5 | 26.9 | 27.1 | 28.6 | 33.8 | 18.6 | 24.7 | 25.7 | 4.5 |
| 6 | GLM-5.3-Flash (Codex) | 400 | 20.5 | 40.9 | 11.0 | 25.3 | 26.4 | 30.0 | 32.2 | 20.3 | 23.1 | 25.2 | 3.4 |
| 7 | MiMo-V2.6-Pro (Codex) | 408 | 17.7 | 37.2 | 9.8 | 24.4 | 23.5 | 29.1 | 34.3 | 9.6 | 22.3 | 22.0 | 4.0 |

---

## 🔍 Key Diagnostic Findings

1. **Universal Ceilings in VFX & Strict Reliability**: Even the strongest frontier agent reaches only **59.1** under dimension-level strict scoring and passes every check simultaneously on just **20.9%** of tasks (while four open-weight agents pass **0.0%**). Across continuous scoring, **VFX** remains the hardest checklist dimension for every evaluated system (verified under atomic single-condition decomposition), while **Visual Craft** constrains proprietary leaders.
2. **Heavy Open-Weight Reliance on Text Guidance**: Removing shot-by-shot text prompts in **T1** causes sharp drops across all open-weight models (`−11.9` to `−26.7` points). In **T2**, open-weight models follow explicit textual replacement rules well yet remain weak on visual alignment, safe-zone layout, and continuous motion from frames.
3. **Inspection & 3D Library Choice Are Not the Bottleneck — Visual Self-Repair & Craft Are**: Auditing all **2,772 verified runs** shows open-weight agents inspect rendered frames on **99.5%–100%** of runs and actively invoke 3D engines (Three.js / Blender) on 3D styles, yet still retain **28%–87%** render flaws, layout clipping, or static slideshows. Deterministically replaying 42 open-weight trajectories from their first playable render confirms that post-render revisions clear only **19.1%** of initial major engineering defects, leaving spatial clipping, render flaws, and pseudo-animation largely unresolved.

<div align="center">
  <img src="assets/fig6_gap_anatomy.png" width="96%" alt="Anatomy of the Open-Closed Gap" />
  <p><sub><b>Figure 5:</b> Anatomy of the open–closed gap across 2,772 verified runs — self-inspection cycles vs. dominant residual defects (left) and static-to-dynamic / rules-vs-visual pass rates (right).</sub></p>
</div>

<div align="center">
  <img src="assets/fig_qualitative.png" width="96%" alt="Qualitative Cross-Model Output Comparisons on T2" />
  <p><sub><b>Figure 6:</b> Qualitative cross-model output comparisons on controlled theme adaptation (<b>T2</b>) across 3D Render (<i>Cosmetics Showcase → Verdant Botanicals</i>) and Cel Cartoon (<i>Mars Rover Control → Deep-Sea Six-Legged Crawler</i>), contrasting proprietary craft against persistent open-weight shading, geometry, and layout defects.</sub></p>
</div>

---

## 🚀 Quickstart

### 1. Installation & Offline Docker Sandbox

Python 3.10+ and `ffmpeg` / `ffprobe` are required on the host:

```bash
git clone https://github.com/hxyyyds/CineCodeBench.git
cd CineCodeBench
pip install -e ".[dev]"
```

Build the standardized offline 8-core CPU sandbox container (optional if you only evaluate externally generated videos):

```bash
docker build -t cinecodebench-sandbox:latest docker/
```

### 2. Dataset Setup & Verification

Download the CineCodeBench evaluation dataset from [Hugging Face](https://huggingface.co/datasets/hxy666/CineCodeBench) into `./data/cinecodebench_eval_dataset` and verify all 6 deterministic integrity checks:

```bash
huggingface-cli download hxy666/CineCodeBench \
  --repo-type dataset \
  --local-dir ./data/cinecodebench_eval_dataset

cinecodebench verify --dataset ./data/cinecodebench_eval_dataset
```

### 3. Run Agent, Deterministic Gates, and Six-Dimension Judge

**Run a coding agent inside the standardized offline Docker sandbox** (`{instruction}` resolves to `/workspace/INSTRUCTION.md`):

```bash
cinecodebench run \
  --dataset ./data/cinecodebench_eval_dataset \
  --runs-dir ./runs \
  --agent my-agent \
  --command "python3 /opt/my_agent/solve.py --prompt {instruction}" \
  --tiers T0,T1,T2
```

> For custom harnesses, either subclass `cinecodebench.runner.AgentAdapter` (see `CodexCliAdapter` and `ShellCommandAdapter` in [`cinecodebench/runner/docker_runner.py`](cinecodebench/runner/docker_runner.py)) or prepare clean read-only workspaces via `cinecodebench prepare` and place deliverables at `<runs_dir>/<agent>/<pack_id>/<tier>/{out/video.mp4,src/}`.

**Run deterministic validity (G1–G8) and dual-factor anti-copy checks:**

```bash
cinecodebench gate \
  --dataset ./data/cinecodebench_eval_dataset \
  --runs-dir ./runs \
  --agent my-agent
```

**Run Vis position-swapped audit + single-session (`VFX → Cam → Cut → Sem → Eng`) judging:**

```bash
export OPENAI_BASE_URL="https://your-openai-compatible-endpoint/v1"
export OPENAI_API_KEY="your-api-key"

cinecodebench judge \
  --dataset ./data/cinecodebench_eval_dataset \
  --runs-dir ./runs \
  --output-dir ./judge_outputs \
  --agent my-agent \
  --judge-model gemini-4-neon \
  --workers 8 \
  --resume
```

*(Before any judge call, [`cinecodebench.sanitize`](cinecodebench/sanitize.py) strips all taxonomy and authoring metadata and asserts zero residual leakage.)*

### 4. Aggregate Official Scores

```bash
cinecodebench score \
  --dataset ./data/cinecodebench_eval_dataset \
  --judge-dir ./judge_outputs \
  --output-json ./results/leaderboard.json
```

<details>
<summary><b>📁 Repository Layout</b></summary>

```text
cinecodebench/
├── assets/                     # README visual figures
├── docker/                     # Standardized offline 8-core CPU sandbox image
│   ├── Dockerfile
│   └── package.json
├── prompts/
│   ├── taxonomy.json           # Controlled vocabulary (6 Cam families, 12 transitions, 13 VFX, 12 styles, 10 scenarios)
│   ├── candidate/              # Agent task instructions for T0, T1, and T2
│   └── judge/
│       ├── session/            # Single-session orchestration (VFX -> Cam -> Cut -> Sem -> Eng)
│       ├── cam/                # Camera Motion & Shot Dynamics rubrics
│       ├── cut/                # Shot Transitions rubrics
│       ├── vfx/                # Visual Effects rubrics
│       ├── sem/                # Semantic Fidelity & Controlled Adaptation rubrics
│       ├── vis/                # Visual Craft position-swapped rubrics
│       └── eng/                # Engineering Quality rubrics
├── cinecodebench/
│   ├── cli.py                  # Unified CLI (`prepare`, `run`, `gate`, `judge`, `score`, `verify`)
│   ├── dataset.py              # Dataset loader & deterministic complexity score Eq. (3)
│   ├── sanitize.py             # Blind judge allowlist sanitizer & zero-leak assertions
│   ├── gates/                  # Program checks G1-G8 and dual-factor anti-copy checks
│   ├── judge/                  # Media preparation, Vis audit, and single-session judge
│   ├── runner/                 # Workspace builder, offline Docker runner & pluggable AgentAdapter
│   ├── scoring.py              # Continuous, dimension-level strict, full-task, and complexity aggregation
│   └── verify.py               # Six-check dataset integrity verifier
└── tests/                      # Unit and verification test suite
```

</details>

---

## 📝 Citation

If you find **CineCodeBench** useful in your research, please consider citing our paper:

```bibtex
@article{he2026cinecodebench,
  title   = {CineCodeBench: A Fine-Grained, Checklist-Grounded Benchmark for Programmatic Video Recreation and Controlled Adaptation},
  author  = {Xingyang He and Pengyu Wang and Changtai Zhu and Jie Liu and Pengfei Wang and Jijun Cheng and Jie Liu and Xipeng Qiu},
  journal = {arXiv preprint arXiv:2612.44383},
  year    = {2026}
}
```

## 📄 License & Ethics

- **Code & Evaluation Prompts**: Released under the [Apache License 2.0](LICENSE).
- **Dataset**: Released separately on [Hugging Face](https://huggingface.co/datasets/hxy666/CineCodeBench) strictly for **non-commercial academic research** under **CC BY-NC 4.0**, with full source attribution metadata (`manifest.jsonl`). Original copyrights remain with the respective rights holders, and takedown requests are promptly honored.
