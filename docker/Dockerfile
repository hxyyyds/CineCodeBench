# CineCodeBench Standardized Offline CPU Sandbox
#
# Reproduces the tool-agnostic 8-core CPU Linux container used to evaluate
# coding agents across T0, T1, and T2 tasks without GPU or internet access.

FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers \
    NODE_PATH=/opt/runtime/node_modules

# System packages: Python 3, FFmpeg, Cairo, LaTeX (for Manim), Blender, local fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash \
    ca-certificates \
    curl \
    ffmpeg \
    git \
    jq \
    python3 \
    python3-pip \
    python3-venv \
    libcairo2-dev \
    libpango1.0-dev \
    pkg-config \
    texlive \
    texlive-latex-extra \
    texlive-fonts-extra \
    blender \
    fonts-dejavu-core \
    fonts-liberation \
    fonts-noto-core \
    fonts-noto-cjk \
    fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/*

# Node.js 22 LTS
RUN curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# Python rendering & video analysis libraries
RUN pip3 install --no-cache-dir --break-system-packages \
    numpy \
    Pillow \
    pycairo \
    opencv-python-headless \
    scipy \
    matplotlib \
    manim

# Frontend libraries & headless Chromium via Playwright
WORKDIR /opt/runtime
COPY package.json /opt/runtime/package.json
RUN npm install --no-audit --no-fund \
    && npx playwright install --with-deps chromium

# Default task workspace mount point
WORKDIR /workspace
CMD ["/bin/bash"]
