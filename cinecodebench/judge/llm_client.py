"""Generic OpenAI-compatible Chat Completions client with SSE streaming and reasoning preservation."""
from __future__ import annotations

import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image


def encode_image_b64(path: Path, *, max_side: int = 1600, quality: int = 85) -> tuple[str, str]:
    """Encode a local image as base64, downscaling oversized inputs to crisp JPEG."""
    ext = path.suffix.lower().lstrip(".")
    raw = path.read_bytes()
    if ext in ("jpg", "jpeg") and len(raw) <= 350_000:
        return "image/jpeg", base64.b64encode(raw).decode("ascii")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            im = im.convert("RGB")
            w, h = im.size
            if max(w, h) > max_side:
                scale = max_side / float(max(w, h))
                im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=quality, optimize=True)
            return "image/jpeg", base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        mime = "image/png" if ext == "png" else "image/jpeg"
        return mime, base64.b64encode(raw).decode("ascii")


def parse_json_object(raw: str) -> dict[str, Any] | None:
    """Extract the first valid JSON object from raw model text or fenced code blocks."""
    text = (raw or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass

    for block in re.findall(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.I):
        try:
            parsed = json.loads(block.strip())
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            continue

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
    return None


@dataclass
class JudgeClient:
    """Minimal stdlib OpenAI-compatible streaming client for multimodal judging."""

    model: str
    base_url: str = ""
    api_key: str = ""
    reasoning_effort: str | None = None
    temperature: float = 1.0
    max_tokens: int = 16384
    timeout_s: int = 240
    max_retries: int = 5

    def __post_init__(self) -> None:
        if not self.base_url:
            self.base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        if not self.api_key:
            self.api_key = os.environ.get("OPENAI_API_KEY", "")
        self.base_url = self.base_url.rstrip("/")

    @property
    def chat_url(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        if self.base_url.endswith("/v1"):
            return f"{self.base_url}/chat/completions"
        return f"{self.base_url}/v1/chat/completions"

    def chat_stream(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        timeout_s: int | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Issue one streaming chat completion call and return ``(assistant_message, usage)``."""
        if not self.api_key:
            raise RuntimeError("Missing API key: set OPENAI_API_KEY or pass --api-key.")

        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"

        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        last_err: Exception | None = None

        for attempt in range(self.max_retries):
            req = urllib.request.Request(
                self.chat_url,
                data=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                    "Connection": "close",
                },
            )
            try:
                content_parts: list[str] = []
                reason_parts: list[str] = []
                tc_map: dict[int, dict[str, Any]] = {}
                usage: dict[str, Any] = {}
                finish_reason = ""

                with urllib.request.urlopen(req, timeout=timeout_s or self.timeout_s) as resp:
                    for raw_line in resp:
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if not line or line.startswith(":") or not line.startswith("data:"):
                            continue
                        data_s = line[5:].strip()
                        if data_s == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_s)
                        except ValueError:
                            continue
                        if isinstance(chunk.get("usage"), dict) and chunk["usage"]:
                            usage = chunk["usage"]
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        c0 = choices[0]
                        if c0.get("finish_reason"):
                            finish_reason = str(c0["finish_reason"])
                        delta = c0.get("delta") or {}
                        if delta.get("reasoning_content"):
                            reason_parts.append(str(delta["reasoning_content"]))
                        if delta.get("content"):
                            content_parts.append(str(delta["content"]))
                        for tc in delta.get("tool_calls") or []:
                            idx = int(tc.get("index", 0))
                            entry = tc_map.setdefault(
                                idx,
                                {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                            )
                            if tc.get("id"):
                                entry["id"] = str(tc["id"])
                            if tc.get("type"):
                                entry["type"] = str(tc["type"])
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                entry["function"]["name"] += str(fn["name"])
                            if fn.get("arguments"):
                                entry["function"]["arguments"] += str(fn["arguments"])

                msg: dict[str, Any] = {"role": "assistant", "content": "".join(content_parts)}
                reasoning_text = "".join(reason_parts)
                if reasoning_text:
                    msg["reasoning_content"] = reasoning_text
                if tc_map:
                    tcs = [tc_map[i] for i in sorted(tc_map.keys())]
                    for i, tc in enumerate(tcs):
                        if not tc["id"]:
                            tc["id"] = f"call_{int(time.time() * 1000)}_{i}"
                    msg["tool_calls"] = tcs
                    if not msg["content"]:
                        msg["content"] = None

                if not msg.get("content") and not msg.get("tool_calls") and not reasoning_text:
                    raise RuntimeError(f"Empty stream response (finish_reason={finish_reason!r})")
                return msg, usage

            except urllib.error.HTTPError as exc:
                err_body = ""
                try:
                    err_body = exc.read().decode("utf-8", errors="replace")[:300]
                except Exception:
                    pass
                last_err = RuntimeError(f"HTTP {exc.code}: {err_body}")
                if exc.code not in (429, 500, 502, 503, 504):
                    raise last_err
                time.sleep(min(30, 4 * (attempt + 1)))
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                time.sleep(min(30, 4 * (attempt + 1)))

        raise RuntimeError(f"Judge API call failed after {self.max_retries} attempts: {last_err}")
