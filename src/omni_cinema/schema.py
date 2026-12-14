#!/usr/bin/env python3
# [INPUT]: 接收任意 CinemaScript v2 或旧版 v1 project.json 字典、或包含 Markdown 代码块的原始文本
# [OUTPUT]: 提供 CinemaScript v2 标准规范化器 normalize_project、JSON 提取清洗器 parse_script_payload、颜色解析与骨架构造器
# [POS]: src/omni_cinema 领域模型单一真相源，统一开放式自定义风格对象并透明兼容旧版 style_preset 项目
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import json
import re
from typing import Any

SCHEMA_VERSION = "2.0"

MUSIC_MOODS: dict[str, dict[str, str]] = {
    "minimal_guitar": {
        "label": "克制留白 · 原声木吉他尾入",
        "description": "前段保留安静呼吸感，后段渐入温暖指弹尼龙吉他与轻钢琴。",
    },
    "warm_lullaby": {
        "label": "温暖童话 · 八音盒与轻钢琴",
        "description": "柔和八音盒音色配合温暖和弦，适合亲子、绘本与治愈叙事。",
    },
    "atmospheric_pulse": {
        "label": "现代质感 · 环境脉动与极简钢琴",
        "description": "克制清透的模拟合成器底噪与琶音，适合科普、纪录、悬疑与科幻。",
    },
    "classical_plucked": {
        "label": "东方韵律 · 五声拨弦与弦乐铺底",
        "description": "温暖五声调式拨弦配合呼吸感弦乐，适合古典、历史与东方意境。",
    },
    "silent": {
        "label": "无配乐 · 纯人声或纯环境音",
        "description": "不自动合成背景音乐（仍可随时手动上传自定义 BGM）。",
    },
}

# Back-compatibility lookup ONLY for reading legacy v1 project.json files with style_preset.
_LEGACY_V1_STYLE_MAP: dict[str, dict[str, Any]] = {
    "historical_cinema": {
        "name": "中国历史 · 古典电影",
        "music_mood": "classical_plucked",
        "sfx_volume": 0.52,
        "subtitle": {
            "font_style": "serif",
            "text_color": "#FAF4E8",
            "accent_color": "#F2CE7C",
            "stroke_color": "#120F0D",
            "pill_bg": None,
            "size_ratio": 0.041,
        },
    },
    "storybook_warm": {
        "name": "温暖绘本 · 睡前童话",
        "music_mood": "warm_lullaby",
        "sfx_volume": 0.52,
        "subtitle": {
            "font_style": "sans",
            "text_color": "#FFFAEE",
            "accent_color": "#FFCE54",
            "stroke_color": "#2C1A0E",
            "pill_bg": "rgba(34,23,15,0.58)",
            "size_ratio": 0.041,
        },
    },
    "science_doc": {
        "name": "现代科普 · 纪录解说",
        "music_mood": "atmospheric_pulse",
        "sfx_volume": 0.52,
        "subtitle": {
            "font_style": "sans",
            "text_color": "#F4FAFF",
            "accent_color": "#62D6FF",
            "stroke_color": "#0A121C",
            "pill_bg": "rgba(10,18,28,0.62)",
            "size_ratio": 0.041,
        },
    },
    "taiwan_nostalgia": {
        "name": "盛夏胶片 · 台湾怀旧治愈",
        "music_mood": "minimal_guitar",
        "sfx_volume": 0.78,
        "subtitle": {
            "font_style": "serif",
            "text_color": "#FAF4E8",
            "accent_color": "#F0CA86",
            "stroke_color": "#1C1814",
            "pill_bg": None,
            "size_ratio": 0.036,
        },
    },
}

DEFAULT_SUBTITLE: dict[str, Any] = {
    "font_style": "serif",
    "text_color": "#FAF4E8",
    "accent_color": "#E5A93B",
    "stroke_color": "#161310",
    "pill_bg": None,
    "size_ratio": 0.038,
}


def sanitize_slug(raw: str, fallback: str = "cinema-project") -> str:
    """Convert arbitrary title or slug text into a filesystem-safe ASCII slug."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", (raw or "").strip().lower()).strip("-_")
    return cleaned[:64] if cleaned else fallback


def parse_color_rgba(
    value: Any,
    fallback: tuple[int, int, int, int] = (250, 244, 232, 245),
) -> tuple[int, int, int, int]:
    """Parse #RGB, #RRGGBB, #RRGGBBAA, rgba(...) or list/tuple into an RGBA tuple."""
    if value is None:
        return fallback
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        r, g, b = int(value[0]), int(value[1]), int(value[2])
        a = int(value[3]) if len(value) >= 4 else 255
        return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)), max(0, min(255, a)))
    text = str(value).strip()
    if not text:
        return fallback
    if text.startswith("#"):
        hx = text[1:]
        if len(hx) == 3:
            hx = "".join(ch * 2 for ch in hx)
        if len(hx) == 6:
            return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), 255)
        if len(hx) == 8:
            return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), int(hx[6:8], 16))
    m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([0-9.]+))?\s*\)", text, re.I)
    if m:
        r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if m.group(4) is not None:
            af = float(m.group(4))
            a = int(round(af * 255)) if af <= 1.0 else int(round(af))
        else:
            a = 255
        return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)), max(0, min(255, a)))
    return fallback


def parse_script_payload(raw_text: str) -> dict[str, Any]:
    """Extract and parse a CinemaScript JSON object from raw JSON or Markdown-fenced AI output."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("剧本内容为空，请粘贴标准 JSON 剧本")

    candidates: list[str] = [text]
    for m in re.finditer(r"```(?:json)?\s*([\s\S]*?)```", text, re.I):
        candidates.insert(0, m.group(1).strip())

    # Fallback: locate outermost {...}
    first = text.find("{")
    last = text.rfind("}")
    if first != -1 and last > first:
        candidates.append(text[first : last + 1].strip())

    last_err: Exception | None = None
    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except Exception as exc:
            last_err = exc
    raise ValueError(f"无法解析标准 JSON 剧本：{last_err}")


def resolve_effective_style(doc: dict[str, Any]) -> dict[str, Any]:
    """Merge open-ended v2 `style` with legacy v1 `style_preset` fallback (zero hardcoded lock-in)."""
    legacy_key = str(doc.get("style_preset") or "").strip().lower()
    legacy = _LEGACY_V1_STYLE_MAP.get(legacy_key, {})

    raw_style = doc.get("style") if isinstance(doc.get("style"), dict) else {}
    vb = doc.get("visual_bible") if isinstance(doc.get("visual_bible"), dict) else {}

    raw_sub = raw_style.get("subtitle") if isinstance(raw_style.get("subtitle"), dict) else {}
    legacy_sub = legacy.get("subtitle") if isinstance(legacy.get("subtitle"), dict) else {}
    subtitle = {
        **DEFAULT_SUBTITLE,
        **legacy_sub,
        **{k: v for k, v in raw_sub.items() if v is not None or k == "pill_bg"},
    }

    music_mood = str(raw_style.get("music_mood") or legacy.get("music_mood") or "minimal_guitar").strip().lower()
    if music_mood not in MUSIC_MOODS and music_mood != "custom":
        music_mood = "minimal_guitar"

    palette = raw_style.get("color_palette")
    if not isinstance(palette, list):
        palette = []
        for arc in vb.get("color_arc") or []:
            if isinstance(arc, dict):
                palette.extend(str(c) for c in (arc.get("palette") or [])[:3])
        palette = palette[:6]

    name = str(raw_style.get("name") or legacy.get("name") or "自定义风格").strip()
    visual_prefix = str(raw_style.get("visual_prompt_prefix") or vb.get("cinematic_style") or "").strip()

    return {
        "name": name,
        "visual_prompt_prefix": visual_prefix,
        "color_palette": [str(x) for x in palette if str(x).strip()],
        "camera_language": str(raw_style.get("camera_language") or "").strip(),
        "music_mood": music_mood,
        "music_prompt": str(raw_style.get("music_prompt") or "").strip(),
        "subtitle": subtitle,
        "_legacy_sfx_volume": float(legacy.get("sfx_volume", 0.52)),
    }


def resolve_audio_policy(doc: dict[str, Any]) -> dict[str, Any]:
    """Normalize audio policy across v2 `audio_policy` and v1 top-level fields."""
    eff_style = resolve_effective_style(doc)
    raw = doc.get("audio_policy") if isinstance(doc.get("audio_policy"), dict) else {}
    mute_clip = bool(raw.get("mute_clip_audio", doc.get("mute_clip_audio", False)))
    mode = str(raw.get("mode") or ("narrator_only" if len(doc.get("cast") or []) <= 1 else "multi_voice")).strip()
    default_sfx = 0.0 if mute_clip else float(doc.get("sfx_volume", eff_style["_legacy_sfx_volume"]))
    sfx_vol = 0.0 if mute_clip else float(raw.get("sfx_volume", default_sfx))
    bgm_vol = float(raw.get("bgm_volume", 0.85))
    voice = raw.get("voice") if isinstance(raw.get("voice"), dict) else (doc.get("voice") or {})
    if not voice:
        voice = {"provider": "edge", "voice_id": "zh-CN-XiaoxiaoNeural", "rate": "-4%"}
    return {
        "mode": mode,
        "mute_clip_audio": mute_clip,
        "sfx_volume": max(0.0, min(1.5, sfx_vol)),
        "bgm_volume": max(0.0, min(1.5, bgm_vol)),
        "voice": dict(voice),
    }


def resolve_production(doc: dict[str, Any]) -> dict[str, Any]:
    """Normalize video/image generation target parameters across v2 and v1."""
    raw = doc.get("production") if isinstance(doc.get("production"), dict) else {}
    return {
        "aspect": str(raw.get("aspect") or doc.get("aspect") or "16:9"),
        "resolution": str(raw.get("resolution") or doc.get("resolution") or "720p"),
        "video_model": str(raw.get("video_model") or doc.get("video_model") or "Omni 1.2 Flash"),
        "image_model": str(raw.get("image_model") or doc.get("image_model") or "Nano Banana 2"),
        "target_tool": str(raw.get("target_tool") or "Google Flow"),
        "flow_project_id": str(raw.get("flow_project_id") or doc.get("flow_project_id") or ""),
    }


def normalize_project(raw_doc: dict[str, Any], *, default_slug: str = "my-film") -> dict[str, Any]:
    """Return a clean, standardized CinemaScript v2 dict while preserving backward-compatible mirrors."""
    title = str(raw_doc.get("title") or "未命名微电影").strip()
    slug = sanitize_slug(str(raw_doc.get("slug") or default_slug), fallback=sanitize_slug(title, "my-film"))
    style = resolve_effective_style(raw_doc)
    style.pop("_legacy_sfx_volume", None)
    prod = resolve_production(raw_doc)
    audio_policy = resolve_audio_policy(raw_doc)

    story_raw = raw_doc.get("story") if isinstance(raw_doc.get("story"), dict) else {}
    story = {
        "logline": str(story_raw.get("logline") or "").strip(),
        "audience": str(story_raw.get("audience") or "").strip(),
        "narrative_arc": str(story_raw.get("narrative_arc") or "").strip(),
    }

    cast = raw_doc.get("cast") if isinstance(raw_doc.get("cast"), list) else []
    if not cast:
        v = audio_policy["voice"]
        cast = [
            {
                "id": "narrator",
                "name": "主旁白",
                "role": "全片统一解说旁白",
                "tts_provider": v.get("provider", "edge"),
                "voice_id": v.get("voice_id", "zh-CN-XiaoxiaoNeural"),
                "speed": v.get("speed", 0.96),
            }
        ]

    anchors: list[dict[str, Any]] = []
    for idx, a in enumerate(raw_doc.get("anchors") or [], 1):
        if not isinstance(a, dict):
            continue
        fname = str(a.get("filename") or f"anchor_{idx:02d}.jpg").strip()
        anchors.append(
            {
                "id": str(a.get("id") or f"a{idx:02d}"),
                "filename": fname,
                "label": str(a.get("label") or fname),
                "role": str(a.get("role") or "视觉资产"),
                "asset_type": str(a.get("asset_type") or "character"),
                "mode": str(a.get("mode") or ("i2i" if a.get("ref_filename") else "t2i")),
                "ref_filename": a.get("ref_filename") or None,
                "aspect": str(a.get("aspect") or prod["aspect"]),
                "model": str(a.get("model") or prod["image_model"]),
                "prompt": str(a.get("prompt") or "").strip(),
            }
        )

    shots: list[dict[str, Any]] = []
    for idx, s in enumerate(raw_doc.get("shots") or [], 1):
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or f"S{idx:02d}").strip()
        mode = str(s.get("mode") or ("i2v_first_last" if s.get("end_frame") else ("i2v" if s.get("initial_frame") else "r2v")))
        speech_mode = str(s.get("speech_mode") or "vo")
        if audio_policy["mode"] == "narrator_only":
            speech_mode = "vo"
        speaker = "narrator" if audio_policy["mode"] == "narrator_only" else str(s.get("speaker") or "narrator")
        item: dict[str, Any] = {
            "id": sid,
            "name": str(s.get("name") or f"镜头 {idx}"),
            "act": str(s.get("act") or ""),
            "speaker": speaker,
            "speech_mode": speech_mode,
            "mode": mode,
            "duration": max(3, min(15, int(s.get("duration") or 8))),
            "summary_zh": str(s.get("summary_zh") or "").strip(),
            "continuity": str(s.get("continuity") or "").strip(),
            "narration": str(s.get("narration") or "").strip(),
            "prompt": str(s.get("prompt") or "").strip(),
        }
        if mode == "r2v":
            item["ref_files"] = [str(x) for x in (s.get("ref_files") or []) if str(x).strip()]
        if s.get("initial_frame"):
            item["initial_frame"] = str(s["initial_frame"])
        if s.get("end_frame"):
            item["end_frame"] = str(s["end_frame"])
        for opt_k in (
            "highlight",
            "emotion",
            "speed",
            "pitch",
            "narration_audio",
            "narration_dur",
            "tts_provider_used",
            "voice_id_used",
            "clip_path",
            "lipsync_applied",
        ):
            if opt_k in s and s[opt_k] is not None:
                item[opt_k] = s[opt_k]
        shots.append(item)

    normalized: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "title": title,
        "slug": slug,
        "story": story,
        "style": style,
        "production": prod,
        "audio_policy": audio_policy,
        # Top-level compatibility mirrors (allows v1 tools & Chrome extension v1/v2 to read seamlessly)
        "aspect": prod["aspect"],
        "resolution": prod["resolution"],
        "video_model": prod["video_model"],
        "image_model": prod["image_model"],
        "flow_project_id": prod["flow_project_id"],
        "mute_clip_audio": audio_policy["mute_clip_audio"],
        "cover_anchor": raw_doc.get("cover_anchor") or (anchors[0]["filename"] if anchors else ""),
        "voice": audio_policy["voice"],
        "cast": cast,
        "anchors": anchors,
        "shots": shots,
        "target_duration_sec": sum(int(s["duration"]) for s in shots),
    }
    if raw_doc.get("style_preset"):
        normalized["style_preset"] = raw_doc["style_preset"]
    if raw_doc.get("visual_bible"):
        normalized["visual_bible"] = raw_doc["visual_bible"]
    return normalized


def build_blank_project(brief: dict[str, Any]) -> dict[str, Any]:
    """Create a ready-to-edit CinemaScript v2 skeleton directly from wizard step inputs."""
    title = str(brief.get("title") or "新微电影项目").strip()
    slug = sanitize_slug(str(brief.get("slug") or title), fallback="new-film")
    shot_count = max(1, min(20, int(brief.get("shot_count") or 6)))
    aspect = str(brief.get("aspect") or "16:9")
    style_desc = str(brief.get("style_description") or "电影级自然光实拍质感").strip()
    style_name = str(brief.get("style_name") or style_desc[:18]).strip()
    audio_mode = str(brief.get("audio_mode") or "narrator_only")
    mute_clip = bool(brief.get("mute_clip_audio", True))
    music_mood = str(brief.get("music_mood") or "minimal_guitar")
    subtitle = brief.get("subtitle") if isinstance(brief.get("subtitle"), dict) else {}
    voice = brief.get("voice") if isinstance(brief.get("voice"), dict) else {
        "provider": "edge",
        "voice_id": "zh-CN-XiaoxiaoNeural",
        "rate": "-4%",
    }

    suffix = (
        "silent video, no audio, no speech, no sound effects, no text, no subtitles, no watermark."
        if mute_clip
        else "relaxed closed mouth, no speech, subtle natural ambient foley only, no text, no subtitles, no watermark."
    )
    shots = [
        {
            "id": f"S{i:02d}",
            "name": f"分镜 {i:02d}",
            "act": f"第 {i} 镜",
            "speaker": "narrator",
            "speech_mode": "vo",
            "mode": "r2v",
            "duration": 8,
            "ref_files": ["char_lead.jpg", "scene_main.jpg"],
            "summary_zh": f"请填写第 {i} 镜的中文镜头动作、景别与情绪描述。",
            "continuity": "承接上一镜光线与服化道连续性。",
            "narration": f"这里是第 {i} 镜的旁白解说词，可在工作台直接修改。",
            "prompt": f"{style_desc}, {aspect} composition, [0-4s] establish scene and subject motion, [4-8s] smooth subtle camera push-in holding atmosphere, {suffix}",
        }
        for i in range(1, shot_count + 1)
    ]

    return normalize_project(
        {
            "title": title,
            "slug": slug,
            "story": {
                "logline": str(brief.get("logline") or "").strip(),
                "audience": str(brief.get("audience") or "").strip(),
                "narrative_arc": str(brief.get("story_outline") or "").strip(),
            },
            "style": {
                "name": style_name,
                "visual_prompt_prefix": style_desc,
                "color_palette": brief.get("color_palette") or [],
                "camera_language": str(brief.get("camera_language") or "").strip(),
                "music_mood": music_mood,
                "music_prompt": str(brief.get("music_prompt") or "").strip(),
                "subtitle": {**DEFAULT_SUBTITLE, **subtitle},
            },
            "production": {
                "aspect": aspect,
                "resolution": str(brief.get("resolution") or "720p"),
                "video_model": str(brief.get("video_model") or "Omni 1.2 Flash"),
                "image_model": str(brief.get("image_model") or "Nano Banana 2"),
                "target_tool": str(brief.get("target_tool") or "Google Flow"),
            },
            "audio_policy": {
                "mode": audio_mode,
                "mute_clip_audio": mute_clip,
                "sfx_volume": 0.0 if mute_clip else 0.55,
                "bgm_volume": 0.85,
                "voice": voice,
            },
            "anchors": [
                {
                    "id": "a01_char_lead",
                    "filename": "char_lead.jpg",
                    "label": "主角定妆照",
                    "role": "主角定妆锚点",
                    "asset_type": "character",
                    "mode": "t2i",
                    "aspect": aspect,
                    "prompt": f"{style_desc}, centered front-facing medium portrait of the main character against a clean neutral backdrop, natural key light, relaxed closed mouth, no text, no watermark.",
                },
                {
                    "id": "a02_scene_main",
                    "filename": "scene_main.jpg",
                    "label": "核心场景母图",
                    "role": "主场景参考母图",
                    "asset_type": "scene",
                    "mode": "t2i",
                    "aspect": aspect,
                    "prompt": f"{style_desc}, wide establishing shot of the primary story setting with rich environmental depth and lighting, empty scene ready for characters, no text, no watermark.",
                },
            ],
            "shots": shots,
        },
        default_slug=slug,
    )
