#!/usr/bin/env python3
# [INPUT]: 依赖 edge-tts（默认免费零配置）与可选本机 mmx CLI，读取项目 audio_policy / cast / voice 配置
# [OUTPUT]: 提供可插拔 TTSProvider 注册表、语音能力探测 list_tts_capabilities、单镜语音解析与合成
# [POS]: src/omni_cinema 语音合成抽象层，默认 edge-tts 开箱即用，确保分发后零付费 Key 即可完整体验
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from omni_cinema.schema import resolve_audio_policy

MMX_DEFAULT_MODEL = "speech-2.8-hd"

EDGE_VOICE_PRESETS: dict[str, str] = {
    "female": "zh-CN-XiaoxiaoNeural",
    "narrator_warm": "zh-CN-XiaoxiaoNeural",
    "narrator_female": "zh-CN-XiaoxiaoNeural",
    "female_soft": "zh-CN-XiaoyiNeural",
    "male": "zh-CN-YunjianNeural",
    "narrator_male": "zh-CN-YunjianNeural",
    "male_warm": "zh-CN-YunxiNeural",
    "male_news": "zh-CN-YunyangNeural",
    "taiwan_female": "zh-TW-HsiaoChenNeural",
    "taiwan_male": "zh-TW-YunJheNeural",
    "en_female": "en-US-JennyNeural",
    "en_male": "en-US-GuyNeural",
}

MMX_VOICE_PRESETS: dict[str, str] = {
    "female": "Chinese (Mandarin)_Lyrical_Voice",
    "female_soft": "Chinese (Mandarin)_Warm_Girl",
    "narrator_female": "Chinese (Mandarin)_Lyrical_Voice",
    "narrator_warm": "Chinese (Mandarin)_Warm_Girl",
    "narrator_male": "Chinese (Mandarin)_Radio_Host",
    "male": "Chinese (Mandarin)_Radio_Host",
    "granny_kind": "Chinese (Mandarin)_Kind-hearted_Elder",
    "mom": "Chinese (Mandarin)_Mature_Woman",
    "kid_boy": "cute_boy",
    "kid_girl": "lovely_girl",
}


@dataclass(slots=True)
class SpeechSpec:
    provider: str
    voice_id: str
    model: str | None = None
    emotion: str | None = None
    speed: float | None = None
    pitch: int | None = None
    rate: str = "-4%"
    pronunciations: list[str] = field(default_factory=list)
    speaker_id: str | None = None
    speaker_name: str | None = None


class TTSProvider(Protocol):
    name: str

    def is_available(self) -> tuple[bool, str]: ...

    def synthesize(self, text: str, out_path: Path, spec: SpeechSpec) -> Path: ...


def resolve_edge_voice(voice_arg: str) -> str:
    if "Neural" in (voice_arg or ""):
        return voice_arg
    return EDGE_VOICE_PRESETS.get((voice_arg or "").lower(), EDGE_VOICE_PRESETS["female"])


def resolve_mmx_voice(voice_arg: str) -> str:
    return MMX_VOICE_PRESETS.get(voice_arg, voice_arg)


class EdgeTTSProvider:
    name = "edge"

    def is_available(self) -> tuple[bool, str]:
        try:
            import edge_tts  # noqa: F401
        except ImportError:
            return False, "未安装 edge-tts Python 包"
        return True, "免费微软神经语音就绪（零 API Key 开箱即用）"

    def synthesize(self, text: str, out_path: Path, spec: SpeechSpec) -> Path:
        import edge_tts

        out_path.parent.mkdir(parents=True, exist_ok=True)
        voice_id = resolve_edge_voice(spec.voice_id or "female")
        rate = spec.rate or "-4%"
        if spec.speed is not None and spec.speed > 0:
            pct = round((float(spec.speed) - 1.0) * 100)
            rate = f"{pct:+d}%"

        async def _save() -> None:
            comm = edge_tts.Communicate(text=text, voice=voice_id, rate=rate)
            await comm.save(str(out_path))

        asyncio.run(_save())
        return out_path


class MmxTTSProvider:
    name = "mmx"

    def is_available(self) -> tuple[bool, str]:
        if not shutil.which("mmx"):
            return False, "未检测到可选 mmx CLI（如需使用可安装 mmx-cli）"
        has_key = bool(os.environ.get("MINIMAX_API_KEY"))
        cfg = Path("~/.mmx/config.json").expanduser()
        creds = Path("~/.mmx/credentials.json").expanduser()
        if has_key or cfg.exists() or creds.exists():
            return True, f"MiniMax mmx CLI 就绪（默认模型 {MMX_DEFAULT_MODEL}）"
        return False, "mmx 已安装但未登录（mmx auth login）"

    def synthesize(self, text: str, out_path: Path, spec: SpeechSpec) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        voice_id = resolve_mmx_voice(spec.voice_id or "narrator_warm")
        model = spec.model or MMX_DEFAULT_MODEL
        cmd = [
            "mmx", "speech", "synthesize",
            "--text", text,
            "--model", model,
            "--voice", voice_id,
            "--format", out_path.suffix.lstrip(".").lower() or "mp3",
            "--out", str(out_path),
            "--text-normalization",
            "--non-interactive",
            "--quiet",
        ]
        if spec.speed is not None:
            cmd += ["--speed", f"{float(spec.speed):.2f}"]
        if spec.pitch is not None and int(spec.pitch) != 0:
            cmd += ["--pitch", str(int(spec.pitch))]
        if spec.emotion:
            cmd += ["--emotion", spec.emotion]
        for pron in spec.pronunciations:
            cmd += ["--pronunciation", pron]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not out_path.exists() or out_path.stat().st_size < 100:
            detail = (res.stderr or res.stdout or "unknown error").strip()
            raise RuntimeError(f"mmx speech 合成失败 (exit={res.returncode}): {detail}")
        return out_path


PROVIDERS: dict[str, TTSProvider] = {
    "edge": EdgeTTSProvider(),
    "mmx": MmxTTSProvider(),
}


def get_tts_provider(name: str) -> TTSProvider:
    key = (name or "").lower().strip()
    if key in ("edge-tts", "edge_tts"):
        key = "edge"
    if key in ("minimax", "mmx-speech"):
        key = "mmx"
    if key not in PROVIDERS:
        raise ValueError(f"不支持的 TTS 引擎：{name!r}（可选：{', '.join(PROVIDERS)}）")
    return PROVIDERS[key]


def list_tts_capabilities() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, prov in PROVIDERS.items():
        ok, msg = prov.is_available()
        out[name] = {"available": ok, "detail": msg}
    return out


def default_provider_name() -> str:
    # Prefer zero-config free edge-tts as safe distributable default; use mmx when explicitly configured
    if PROVIDERS["edge"].is_available()[0]:
        return "edge"
    return "mmx"


def resolve_shot_speech(
    doc: dict[str, Any],
    shot: dict[str, Any],
    *,
    cli_provider: str | None = None,
    cli_voice: str | None = None,
    cli_rate: str = "-4%",
) -> SpeechSpec:
    policy = resolve_audio_policy(doc)
    proj_voice = policy["voice"] or {}
    cast_list = doc.get("cast") or []

    speaker_key = "narrator" if policy["mode"] == "narrator_only" else shot.get("speaker")
    cast_member: dict[str, Any] = {}
    if speaker_key:
        for c in cast_list:
            if isinstance(c, dict) and (c.get("id") == speaker_key or c.get("name") == speaker_key):
                cast_member = c
                break

    raw_provider = (
        (cli_provider if cli_provider and cli_provider != "auto" else None)
        or shot.get("tts_provider")
        or cast_member.get("tts_provider")
        or proj_voice.get("provider")
        or default_provider_name()
    )
    provider = get_tts_provider(raw_provider).name
    # Auto fallback to edge if project asks for mmx but mmx is unavailable on recipient's machine
    if cli_provider in (None, "auto") and not PROVIDERS[provider].is_available()[0]:
        if PROVIDERS["edge"].is_available()[0]:
            provider = "edge"

    voice_id = (
        cli_voice
        or shot.get("voice_id")
        or cast_member.get("voice_id")
        or proj_voice.get("voice_id")
        or ("zh-CN-XiaoxiaoNeural" if provider == "edge" else "narrator_warm")
    )
    model = shot.get("tts_model") or cast_member.get("tts_model") or proj_voice.get("model")
    emotion = shot.get("emotion") or cast_member.get("emotion") or proj_voice.get("emotion")
    speed = shot.get("speed") if shot.get("speed") is not None else cast_member.get("speed", proj_voice.get("speed"))
    pitch = shot.get("pitch") if shot.get("pitch") is not None else cast_member.get("pitch", proj_voice.get("pitch"))
    rate = shot.get("rate") or cast_member.get("rate") or proj_voice.get("rate") or cli_rate

    return SpeechSpec(
        provider=provider,
        voice_id=str(voice_id),
        model=str(model) if model else None,
        emotion=str(emotion) if emotion else None,
        speed=float(speed) if speed is not None else None,
        pitch=int(pitch) if pitch is not None else None,
        rate=str(rate),
        speaker_id=cast_member.get("id") or (str(speaker_key) if speaker_key else "narrator"),
        speaker_name=cast_member.get("name") or (str(speaker_key) if speaker_key else "主旁白"),
    )


def synthesize_shot_audio(text: str, out_path: Path, spec: SpeechSpec) -> Path:
    return get_tts_provider(spec.provider).synthesize(text, out_path, spec)
