#!/usr/bin/env python3
# [INPUT]: 接收分步向导表单 brief 与可选 OpenAI 兼容 LLM 连接配置（base_url / api_key / model）
# [OUTPUT]: 导出 build_director_prompt（零 Key 编剧提示词构造器）、generate_script_via_llm、stream_script_via_llm（SSE 思考+正文双流）、probe_llm_connection 与 inspect_imported_script
# [POS]: src/omni_cinema 脱离 Agent 独立编剧引擎，实现零配置提示词桥接与可选 API 直连双模并存
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from omni_cinema.schema import MUSIC_MOODS, normalize_project, parse_script_payload, sanitize_slug
from omni_cinema.style_catalog import STYLE_GALLERY_CATEGORIES, STYLE_INSPIRATION_CHIPS
from omni_cinema.validator import validate_project_doc

__all__ = [
    "STYLE_GALLERY_CATEGORIES",
    "STYLE_INSPIRATION_CHIPS",
    "build_director_prompt",
    "inspect_imported_script",
    "generate_script_via_llm",
    "stream_script_via_llm",
    "probe_llm_connection",
]


def build_director_prompt(brief: dict[str, Any]) -> str:
    """Compile user's open-ended story + custom style brief into a portable CinemaScript v2 authoring prompt."""
    title = str(brief.get("title") or "未命名作品").strip()
    slug = sanitize_slug(str(brief.get("slug") or title), fallback="my-film")
    logline = str(brief.get("logline") or "").strip()
    story_outline = str(brief.get("story_outline") or "").strip()
    audience = str(brief.get("audience") or "通用观众").strip()
    shot_count = max(3, min(20, int(brief.get("shot_count") or 8)))
    aspect = str(brief.get("aspect") or "16:9")
    target_tool = str(brief.get("target_tool") or "Google Flow (Nano Banana 2 + Omni 1.2 Flash)").strip()

    style_name = str(brief.get("style_name") or "用户自定义风格").strip()
    style_desc = str(brief.get("style_description") or "").strip()
    camera_lang = str(brief.get("camera_language") or "").strip()
    music_mood = str(brief.get("music_mood") or "minimal_guitar").strip()
    music_note = MUSIC_MOODS.get(music_mood, {}).get("label", music_mood)
    subtitle = brief.get("subtitle") if isinstance(brief.get("subtitle"), dict) else {}

    audio_mode = str(brief.get("audio_mode") or "narrator_only")
    mute_clip = bool(brief.get("mute_clip_audio", True))
    extra_notes = str(brief.get("extra_notes") or "").strip()

    audio_rule_zh = (
        "全片采用【纯旁白解说模式】：只保留 1 个旁白角色 narrator，所有分镜 speaker 必须为 \"narrator\" 且 speech_mode 必须为 \"vo\"，禁止给其他角色配对话音轨，所有对白统一改写为自然流畅的旁白叙事口吻。"
        if audio_mode == "narrator_only"
        else "可配置多角色 cast[]，默认仍以 vo 画外音/闭口表演为主，避免依赖易穿帮的开口对口型。"
    )
    clip_sound_rule = (
        "视频片段不需要出声音（mute_clip_audio=true）：每个分镜英文 prompt 末尾必须显式包含 `silent video, no audio, no speech, no sound effects, no text, no subtitles, no watermark`。"
        if mute_clip
        else "保留视频原生环境音（mute_clip_audio=false）：每个分镜英文 prompt 写明具体环境音效（如雨声、风声、脚步声），但仍必须包含 `no speech, no text, no subtitles, no watermark`。"
    )

    schema_skeleton = {
        "schema_version": "2.0",
        "title": title,
        "slug": slug,
        "story": {
            "logline": logline or "一句话故事核心",
            "audience": audience,
            "narrative_arc": "起 → 承 → 转 → 合 故事弧线概述",
        },
        "style": {
            "name": style_name,
            "visual_prompt_prefix": style_desc or "English visual aesthetic baseline derived from user's style description",
            "color_palette": ["主色调1", "主色调2", "点缀色3"],
            "camera_language": camera_lang or "运镜与构图规范",
            "music_mood": music_mood,
            "music_prompt": "English instrumental music prompt for external music generator",
            "subtitle": {
                "font_style": subtitle.get("font_style", "serif"),
                "text_color": subtitle.get("text_color", "#FAF4E8"),
                "accent_color": subtitle.get("accent_color", "#E5A93B"),
                "stroke_color": subtitle.get("stroke_color", "#161310"),
                "pill_bg": subtitle.get("pill_bg"),
                "size_ratio": float(subtitle.get("size_ratio", 0.038)),
            },
        },
        "production": {
            "aspect": aspect,
            "resolution": "720p",
            "video_model": str(brief.get("video_model") or "Omni 1.2 Flash"),
            "image_model": str(brief.get("image_model") or "Nano Banana 2"),
            "target_tool": target_tool,
        },
        "audio_policy": {
            "mode": audio_mode,
            "mute_clip_audio": mute_clip,
            "sfx_volume": 0.0 if mute_clip else 0.55,
            "bgm_volume": 0.85,
            "voice": brief.get("voice") or {"provider": "edge", "voice_id": "zh-CN-XiaoxiaoNeural", "rate": "-4%"},
        },
        "cast": [
            {
                "id": "narrator",
                "name": "主旁白",
                "role": "温柔清晰的全片讲故事旁白",
                "tts_provider": (brief.get("voice") or {}).get("provider", "edge"),
                "voice_id": (brief.get("voice") or {}).get("voice_id", "zh-CN-XiaoxiaoNeural"),
            }
        ],
        "anchors": [
            {
                "id": "a01_char_lead",
                "filename": "char_lead.jpg",
                "label": "主角定妆照",
                "role": "核心角色锚点",
                "asset_type": "character",
                "mode": "t2i",
                "aspect": aspect,
                "prompt": "Detailed English image generation prompt matching visual_prompt_prefix, front-facing character portrait, relaxed closed mouth, no text, no watermark.",
            }
        ],
        "shots": [
            {
                "id": "S01",
                "name": "镜名",
                "act": "一 · 起",
                "speaker": "narrator",
                "speech_mode": "vo",
                "mode": "r2v",
                "duration": 8,
                "ref_files": ["char_lead.jpg"],
                "summary_zh": "【景别与运镜】中文画面与动作摘要",
                "continuity": "承接或建立视觉连续性说明",
                "narration": "自然口语化的中文旁白（长度与 duration 秒数匹配，约每秒 3.5–4.2 字）",
                "prompt": "Concrete English video prompt with [0-4s] and [4-8s] beat-by-beat camera & subject motion, lighting, textures, and audio/text constraints.",
            }
        ],
    }

    lines = [
        "你是一位兼具电影视觉美学与精密分镜工业化能力的导演兼编剧。",
        "请根据下方用户的创作需求，输出一份**严格符合 CinemaScript v2 标准的纯 JSON 剧本**，以便直接导入 Omni Cinema Studio 可视化工作台进行生图、生视频与 1080p 成片合成。",
        "",
        "## 一、用户创作需求",
        f"- **作品标题**：{title}",
        f"- **项目标识 (slug)**：{slug}",
        f"- **一句话梗概**：{logline or '（请根据下方故事内容提炼）'}",
        f"- **故事内容 / 大纲**：\n{story_outline or '（请围绕作品标题创作完整四幕因果故事）'}",
        f"- **目标受众 / 场景**：{audience}",
        f"- **目标分镜数**：{shot_count} 镜（每镜时长 5–12 秒，首尾帧过渡镜 `i2v_first_last` 严格 ≤10 秒）",
        f"- **画幅与目标工具**：{aspect} · {target_tool}",
        f"- **用户自定义视觉风格（必须严格遵守，不要擅自套用其他模板）**：",
        f"  - 风格名称：{style_name}",
        f"  - 视觉描述：{style_desc or '请根据故事主题量身定制统一、高级且具辨识度的视觉美学，并以英文写入 visual_prompt_prefix'}",
        f"  - 镜头语言：{camera_lang or '由你按风格特点设计克制、有呼吸感的机位与转场规范'}",
        f"  - 配乐氛围：{music_note} (`{music_mood}`)",
        f"- **声音策略**：{audio_rule_zh}",
        f"- **视频原声约束**：{clip_sound_rule}",
    ]
    if extra_notes:
        lines.append(f"- **额外要求**：{extra_notes}")

    lines += [
        "",
        "## 二、硬性工程约束（逐条满足，否则导入质检不通过）",
        "1. **四类视觉资产 (`anchors[]`)**：先规划所需的人物定妆照 (`character`)、场景母图 (`scene`)、过程参考图 (`process_ref`) 与关键帧 (`keyframe`)。所有 `shots[]` 引用的 `ref_files` / `initial_frame` / `end_frame` 文件名必须 100% 在 `anchors[]` 中预先声明，零幽灵引用。",
        "2. **跨镜视觉一致性**：同一主角、配角、服装、标志性特征（如发饰、胎记、衣物色块）在全部涉及镜头的英文 `prompt` 中必须保持一致描述，并正确挂载对应 `ref_files`。",
        "3. **零模糊英文 Prompt**：每个生图与生视频 Prompt 必须使用具体英文画面词（≥140 字符），明确写出：画风质感、景别与焦段、光线色温、服化道细节、逐秒动作（如 `[0-4s] ... [4-8s] ...`）以及负向禁令（`no text, no subtitles, no watermark`）。",
        "4. **旁白与时长匹配**：每镜中文 `narration` 字数严格匹配该镜 `duration`（按约 3.8 字/秒估算，留出 1.2–1.5 秒呼吸余韵），确保配音绝不超长。",
        "5. **纯净输出格式**：只输出一个合法的 JSON 对象（可用 ```json 代码块包裹），不要夹杂 JSON 语法注释或多余闲聊。",
        "",
        "## 三、CinemaScript v2 标准 JSON 模板",
        "```json",
        json.dumps(schema_skeleton, ensure_ascii=False, indent=2),
        "```",
    ]
    return "\n".join(lines)


def inspect_imported_script(raw_text: str) -> dict[str, Any]:
    """Parse raw JSON/Markdown script, normalize to CinemaScript v2, and run static quality gates."""
    raw_doc = parse_script_payload(raw_text)
    normalized = normalize_project(raw_doc)
    validation = validate_project_doc(normalized)
    return {
        "ok": validation["ok"],
        "project": normalized,
        "validation": validation,
    }


def generate_script_via_llm(
    brief: dict[str, Any],
    *,
    base_url: str,
    api_key: str,
    model: str,
    timeout_s: int = 120,
) -> dict[str, Any]:
    """Optional direct generation via any OpenAI-compatible Chat Completions endpoint."""
    clean_base = (base_url or "").strip().rstrip("/")
    if not clean_base:
        raise ValueError("未配置 LLM Base URL，请在右上角「模型设置」中填写，或使用零配置提示词模式")
    if not (model or "").strip():
        raise ValueError("未配置 LLM Model 名称")

    endpoint = clean_base if clean_base.endswith("/chat/completions") else f"{clean_base}/chat/completions"
    prompt = build_director_prompt(brief)

    payload = {
        "model": model.strip(),
        "temperature": 0.7,
        "messages": [
            {
                "role": "system",
                "content": "You are a film director and screenwriter. Always respond with a single valid CinemaScript v2 JSON object.",
            },
            {"role": "user", "content": prompt},
        ],
    }
    headers = {"Content-Type": "application/json"}
    if (api_key or "").strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"模型接口返回 HTTP {exc.code}：{err_body}") from exc
    except Exception as exc:
        raise RuntimeError(f"无法连接模型接口：{exc}") from exc

    choices = body.get("choices") or []
    if not choices:
        raise RuntimeError("模型返回内容为空（missing choices）")
    content = str(choices[0].get("message", {}).get("content") or "").strip()
    if not content:
        raise RuntimeError("模型返回消息内容为空")

    result = inspect_imported_script(content)
    result["raw_output"] = content
    return result


class _InlineThinkSplitter:
    """Split streaming text containing optional <think>...</think> tags into (thinking, content) chunks."""

    def __init__(self) -> None:
        self.in_think = False
        self.buf = ""

    def feed(self, text: str) -> list[tuple[str, str]]:
        self.buf += text
        out: list[tuple[str, str]] = []
        while self.buf:
            if not self.in_think:
                idx = self.buf.find("<think>")
                if idx != -1:
                    if idx > 0:
                        out.append(("content", self.buf[:idx]))
                    self.buf = self.buf[idx + len("<think>") :]
                    self.in_think = True
                    continue
                # Hold back possible partial "<think>" prefix at tail
                keep = self._partial_suffix_len(self.buf, "<think>")
                emit_len = len(self.buf) - keep
                if emit_len > 0:
                    out.append(("content", self.buf[:emit_len]))
                    self.buf = self.buf[emit_len:]
                break
            else:
                idx = self.buf.find("</think>")
                if idx != -1:
                    if idx > 0:
                        out.append(("thinking", self.buf[:idx]))
                    self.buf = self.buf[idx + len("</think>") :]
                    self.in_think = False
                    continue
                keep = self._partial_suffix_len(self.buf, "</think>")
                emit_len = len(self.buf) - keep
                if emit_len > 0:
                    out.append(("thinking", self.buf[:emit_len]))
                    self.buf = self.buf[emit_len:]
                break
        return out

    def flush(self) -> list[tuple[str, str]]:
        if not self.buf:
            return []
        kind = "thinking" if self.in_think else "content"
        chunk = self.buf
        self.buf = ""
        return [(kind, chunk)]

    @staticmethod
    def _partial_suffix_len(text: str, tag: str) -> int:
        max_k = min(len(text), len(tag) - 1)
        for k in range(max_k, 0, -1):
            if text.endswith(tag[:k]):
                return k
        return 0


def stream_script_via_llm(
    brief: dict[str, Any],
    *,
    base_url: str,
    api_key: str,
    model: str,
    timeout_s: int = 180,
):
    """Yield structured SSE events ({type: thinking|content|done|error}) from an OpenAI-compatible stream."""
    clean_base = (base_url or "").strip().rstrip("/")
    if not clean_base:
        yield {"type": "error", "error": "未配置 LLM Base URL，请先在「模型与环境」中配置"}
        return
    if not (model or "").strip():
        yield {"type": "error", "error": "未配置 LLM Model 名称"}
        return

    endpoint = clean_base if clean_base.endswith("/chat/completions") else f"{clean_base}/chat/completions"
    prompt = build_director_prompt(brief)

    payload = {
        "model": model.strip(),
        "temperature": 0.7,
        "stream": True,
        "messages": [
            {
                "role": "system",
                "content": "You are a film director and screenwriter. Always respond with a single valid CinemaScript v2 JSON object.",
            },
            {"role": "user", "content": prompt},
        ],
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
    }
    if (api_key or "").strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    content_parts: list[str] = []
    thinking_parts: list[str] = []
    splitter = _InlineThinkSplitter()

    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            # Graceful fallback if a proxy/provider ignores stream=true and returns normal JSON
            if "application/json" in ctype:
                body = json.loads(resp.read().decode("utf-8"))
                choices = body.get("choices") or []
                if choices:
                    msg = choices[0].get("message") or {}
                    rc = str(msg.get("reasoning_content") or msg.get("reasoning") or "")
                    if rc:
                        thinking_parts.append(rc)
                        yield {"type": "thinking", "delta": rc}
                    txt = str(msg.get("content") or "")
                    for kind, chunk in splitter.feed(txt) + splitter.flush():
                        (thinking_parts if kind == "thinking" else content_parts).append(chunk)
                        yield {"type": kind, "delta": chunk}
            else:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk_obj = json.loads(data_str)
                    except Exception:
                        continue
                    choices = chunk_obj.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    rc = delta.get("reasoning_content") or delta.get("reasoning")
                    if rc:
                        s_rc = str(rc)
                        thinking_parts.append(s_rc)
                        yield {"type": "thinking", "delta": s_rc}
                    ct = delta.get("content")
                    if ct:
                        for kind, piece in splitter.feed(str(ct)):
                            (thinking_parts if kind == "thinking" else content_parts).append(piece)
                            yield {"type": kind, "delta": piece}
                for kind, piece in splitter.flush():
                    (thinking_parts if kind == "thinking" else content_parts).append(piece)
                    yield {"type": kind, "delta": piece}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:400]
        yield {"type": "error", "error": f"模型接口返回 HTTP {exc.code}：{err_body}"}
        return
    except Exception as exc:
        yield {"type": "error", "error": f"流式请求中断：{exc}"}
        return

    full_content = "".join(content_parts).strip()
    if not full_content:
        yield {"type": "error", "error": "模型未返回正文内容"}
        return

    try:
        parsed = inspect_imported_script(full_content)
        parsed["raw_output"] = full_content
        parsed["thinking_chars"] = len("".join(thinking_parts))
        yield {"type": "done", "result": parsed}
    except Exception as exc:
        yield {"type": "error", "error": f"剧本解析失败：{exc}", "raw_output": full_content}


def probe_llm_connection(
    *,
    base_url: str,
    api_key: str,
    model: str,
    timeout_s: int = 20,
) -> dict[str, Any]:
    """Run a minimal live chat/completions ping against an OpenAI-compatible endpoint."""
    import time

    clean_base = (base_url or "").strip().rstrip("/")
    if not clean_base:
        raise ValueError("请先填写 API Base URL")
    if not (model or "").strip():
        raise ValueError("请先填写 Model 名称")

    endpoint = clean_base if clean_base.endswith("/chat/completions") else f"{clean_base}/chat/completions"
    payload = {
        "model": model.strip(),
        "temperature": 0,
        "max_tokens": 16,
        "messages": [{"role": "user", "content": "Reply OK only."}],
    }
    headers = {"Content-Type": "application/json"}
    if (api_key or "").strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:320]
        raise RuntimeError(f"HTTP {exc.code}：{err_body}") from exc
    except Exception as exc:
        raise RuntimeError(f"连接失败：{exc}") from exc

    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    choices = body.get("choices") or []
    reply = ""
    if choices:
        msg = choices[0].get("message") or {}
        reply = str(msg.get("content") or msg.get("reasoning_content") or "").strip()[:80]
    return {
        "ok": True,
        "model": str(body.get("model") or model.strip()),
        "latency_ms": latency_ms,
        "reply": reply or "OK",
    }
