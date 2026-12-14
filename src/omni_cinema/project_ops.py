#!/usr/bin/env python3
# [INPUT]: 依赖 schema.py、validator.py、tts.py、assemble.py、audio_score.py 与项目目录内 project.json
# [OUTPUT]: 提供项目创建/更新、runbook 构造与导出、全片/单镜配音、音频清理、尾帧抽取与下载目录归档
# [POS]: src/omni_cinema 核心业务编排层，被 server.py HTTP API 与 cli.py 共同调用
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from omni_cinema.assemble import probe_media_duration, probe_video_duration
from omni_cinema.audio_score import prepare_bgm_wav
from omni_cinema.schema import (
    normalize_project,
    resolve_audio_policy,
    resolve_effective_style,
    resolve_production,
    sanitize_slug,
)
from omni_cinema.tts import default_provider_name, resolve_shot_speech, synthesize_shot_audio
from omni_cinema.validator import asset_type_label, build_anchor_usage_map, infer_asset_type, validate_project_doc

MODE_LABELS = {
    "r2v": "参考图生视频 (R2V)",
    "i2v": "首帧图生视频 (Start Frame)",
    "i2v_first_last": "首尾帧过渡 (Start → End)",
    "t2v": "文生视频 (Text to Video)",
}

SPEECH_MODE_LABELS = {
    "vo": "旁白解说 / 闭口画面",
    "lipsync": "正脸对口型",
}


def load_project_doc(project_dir: Path) -> dict[str, Any]:
    return json.loads((project_dir / "project.json").read_text(encoding="utf-8"))


def save_project_doc(project_dir: Path, doc: dict[str, Any]) -> dict[str, Any]:
    project_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("anchors", "clips", "audio", "out"):
        (project_dir / sub).mkdir(exist_ok=True)
    shots = doc.get("shots") or []
    doc["target_duration_sec"] = sum(int(s.get("duration", 8)) for s in shots)
    (project_dir / "project.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return doc


def create_project(workspace_root: Path, raw_doc: dict[str, Any], *, overwrite: bool = False) -> tuple[Path, dict[str, Any]]:
    """Create a new project folder under workspace_root from a CinemaScript dict."""
    doc = normalize_project(raw_doc)
    base_slug = sanitize_slug(doc["slug"], fallback="my-film")
    slug = base_slug
    target_dir = workspace_root / slug
    if target_dir.exists() and not overwrite:
        suffix = 2
        while (workspace_root / f"{base_slug}-{suffix}").exists():
            suffix += 1
        slug = f"{base_slug}-{suffix}"
        doc["slug"] = slug
        target_dir = workspace_root / slug

    save_project_doc(target_dir, doc)
    export_runbook(target_dir)
    return target_dir, doc


def update_shot(project_dir: Path, shot_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    doc = load_project_doc(project_dir)
    shot = next((s for s in doc.get("shots", []) if s.get("id") == shot_id), None)
    if shot is None:
        raise ValueError(f"未找到分镜 {shot_id}")
    editable = (
        "name", "act", "summary_zh", "continuity", "narration", "prompt",
        "duration", "mode", "speech_mode", "speaker", "ref_files",
        "initial_frame", "end_frame", "highlight",
    )
    for key in editable:
        if key in patch and patch[key] is not None:
            shot[key] = int(patch[key]) if key == "duration" else patch[key]
    save_project_doc(project_dir, doc)
    export_runbook(project_dir)
    return shot


def update_anchor(project_dir: Path, anchor_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    doc = load_project_doc(project_dir)
    anchor = next(
        (a for a in doc.get("anchors", []) if a.get("id") == anchor_id or a.get("filename") == anchor_id),
        None,
    )
    if anchor is None:
        raise ValueError(f"未找到视觉资产 {anchor_id}")
    for key in ("label", "role", "asset_type", "mode", "ref_filename", "aspect", "model", "prompt"):
        if key in patch:
            anchor[key] = patch[key]
    save_project_doc(project_dir, doc)
    export_runbook(project_dir)
    return anchor


def clear_project_audio(project_dir: Path) -> dict[str, Any]:
    """Delete all generated narration/score/bgm files and strip stale audio metadata from project.json."""
    audio_dir = project_dir / "audio"
    removed: list[str] = []
    if audio_dir.exists():
        for p in sorted(audio_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in {".mp3", ".wav", ".m4a", ".aac"}:
                p.unlink()
                removed.append(p.name)

    doc = load_project_doc(project_dir)
    for shot in doc.get("shots", []):
        for k in ("narration_audio", "narration_dur", "tts_provider_used", "voice_id_used"):
            shot.pop(k, None)
    save_project_doc(project_dir, doc)
    export_runbook(project_dir)
    return {"removed": removed, "count": len(removed)}


def synth_narration(
    project_dir: Path,
    *,
    voice_arg: str | None = None,
    rate: str = "-4%",
    provider: str = "auto",
) -> dict[str, Any]:
    doc = load_project_doc(project_dir)
    audio_dir = project_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    shots = doc.get("shots", [])
    used_providers: set[str] = set()

    for idx, shot in enumerate(shots):
        text = str(shot.get("narration") or "").strip()
        if not text:
            continue
        out_mp3 = audio_dir / f"narr_{shot['id']}.mp3"
        spec = resolve_shot_speech(doc, shot, cli_provider=provider, cli_voice=voice_arg, cli_rate=rate)
        synthesize_shot_audio(text, out_mp3, spec)
        dur = probe_media_duration(out_mp3)
        mode = shot.get("mode", "r2v")
        max_d = 10 if mode == "i2v_first_last" else 15
        pad = 1.6 if (idx == 0 or idx == len(shots) - 1 or mode == "i2v_first_last") else 1.2
        target = min(max_d, max(5, int(dur + pad + 0.99)))
        shot["narration_audio"] = str(out_mp3)
        shot["narration_dur"] = round(dur, 2)
        shot["duration"] = target
        shot["tts_provider_used"] = spec.provider
        shot["voice_id_used"] = spec.voice_id
        used_providers.add(spec.provider)

    primary = next(iter(used_providers)) if len(used_providers) == 1 else default_provider_name()
    voice_block = dict(doc.get("voice") or {})
    voice_block["provider"] = primary
    voice_block["rate"] = rate
    if voice_arg:
        voice_block["voice_id"] = voice_arg
    doc["voice"] = voice_block
    if isinstance(doc.get("audio_policy"), dict):
        doc["audio_policy"]["voice"] = dict(voice_block)

    save_project_doc(project_dir, doc)
    export_runbook(project_dir)
    return doc


def synth_single_shot(
    project_dir: Path,
    shot_id: str,
    *,
    narration: str | None = None,
    emotion: str | None = None,
    speed: float | None = None,
    pitch: int | None = None,
    provider: str = "auto",
    voice_arg: str | None = None,
) -> dict[str, Any]:
    doc = load_project_doc(project_dir)
    shots = doc.get("shots", [])
    idx = next((i for i, s in enumerate(shots) if s["id"] == shot_id), None)
    if idx is None:
        raise ValueError(f"未找到镜头 {shot_id}")
    shot = shots[idx]

    if narration is not None and narration.strip():
        shot["narration"] = narration.strip()
    if emotion is not None:
        if emotion.strip():
            shot["emotion"] = emotion.strip()
        else:
            shot.pop("emotion", None)
    if speed is not None:
        shot["speed"] = float(speed)
    if pitch is not None:
        shot["pitch"] = int(pitch)

    text = str(shot.get("narration") or "").strip()
    if not text:
        raise ValueError(f"镜头 {shot_id} 旁白文本为空，无法合成音频")

    audio_dir = project_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    out_mp3 = audio_dir / f"narr_{shot_id}.mp3"

    spec = resolve_shot_speech(doc, shot, cli_provider=provider, cli_voice=voice_arg)
    synthesize_shot_audio(text, out_mp3, spec)
    dur = probe_media_duration(out_mp3)
    mode = shot.get("mode", "r2v")
    max_d = 10 if mode == "i2v_first_last" else 15
    pad = 1.6 if (idx == 0 or idx == len(shots) - 1 or mode == "i2v_first_last") else 1.2
    target = min(max_d, max(5, int(dur + pad + 0.99)))

    shot["narration_audio"] = str(out_mp3)
    shot["narration_dur"] = round(dur, 2)
    shot["duration"] = target
    shot["tts_provider_used"] = spec.provider
    shot["voice_id_used"] = spec.voice_id

    save_project_doc(project_dir, doc)
    export_runbook(project_dir)
    return {
        "shot": shot_id,
        "provider": spec.provider,
        "voice_id": spec.voice_id,
        "narration_dur": shot["narration_dur"],
        "duration": target,
    }


def generate_bgm_preview(project_dir: Path) -> dict[str, Any]:
    """Generate audio/bgm.mp3 using the project's configured music_mood."""
    doc = load_project_doc(project_dir)
    style = resolve_effective_style(doc)
    audio_dir = project_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    for old in (audio_dir / "bgm.mp3", audio_dir / "bgm.wav"):
        old.unlink(missing_ok=True)
    total_s = max(16.0, float(sum(int(s.get("duration", 8)) for s in doc.get("shots", []))))
    tmp_wav = audio_dir / "bgm_gen.wav"
    prepare_bgm_wav(project_dir, doc, total_s, tmp_wav)
    out_mp3 = audio_dir / "bgm.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp_wav), "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)],
        check=True,
    )
    tmp_wav.unlink(missing_ok=True)
    export_runbook(project_dir)
    return {"music_mood": style["music_mood"], "filename": out_mp3.name}


def extract_shot_frame(
    project_dir: Path,
    shot_id: str,
    *,
    where: str = "last",
    link_next: bool = False,
) -> dict[str, Any]:
    doc = load_project_doc(project_dir)
    shots = doc.get("shots", [])
    idx = next((i for i, s in enumerate(shots) if s["id"] == shot_id), None)
    if idx is None:
        raise ValueError(f"未找到镜头 {shot_id}")

    clip_path = project_dir / "clips" / f"{shot_id}.mp4"
    if not clip_path.exists():
        raise FileNotFoundError(f"镜头 {shot_id} 尚未上传视频文件（clips/{shot_id}.mp4）")

    vdur = probe_video_duration(clip_path)
    ts = 0.05 if where == "first" else max(0.0, vdur - 0.08)
    suffix = "start" if where == "first" else "end"
    fname = f"frame_{shot_id}_{suffix}.jpg"
    anchors_dir = project_dir / "anchors"
    anchors_dir.mkdir(parents=True, exist_ok=True)
    out_jpg = anchors_dir / fname

    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-ss", f"{ts:.3f}", "-i", str(clip_path),
            "-frames:v", "1", "-q:v", "2", str(out_jpg),
        ],
        check=True,
    )
    if not out_jpg.exists() or out_jpg.stat().st_size < 512:
        raise RuntimeError(f"提取 {shot_id} 关键帧失败")

    anchors = doc.setdefault("anchors", [])
    prod = resolve_production(doc)
    label = f"{shot_id} 实拍{'首帧' if where == 'first' else '尾帧'}"
    existing = next((a for a in anchors if a.get("filename") == fname), None)
    if existing:
        existing["label"] = label
        existing["asset_type"] = "extracted_frame"
    else:
        anchors.append(
            {
                "id": f"frame_{shot_id.lower()}_{suffix}",
                "filename": fname,
                "label": label,
                "role": "实拍衔接帧",
                "asset_type": "extracted_frame",
                "mode": "extracted",
                "aspect": prod["aspect"],
                "model": "FFmpeg Extract",
                "prompt": f"从 {shot_id} 实拍片段自动提取的衔接帧（直接挂载为下一镜首帧）",
            }
        )

    linked_next: str | None = None
    if link_next and idx + 1 < len(shots):
        nxt = shots[idx + 1]
        nxt["initial_frame"] = fname
        if nxt.get("end_frame"):
            nxt["mode"] = "i2v_first_last"
            nxt["duration"] = min(10, int(nxt.get("duration", 8)))
        else:
            nxt["mode"] = "i2v"
        nxt["continuity"] = f"直接使用 {shot_id} 实拍尾帧（{fname}）作为首帧无缝衔接"
        linked_next = nxt["id"]

    save_project_doc(project_dir, doc)
    export_runbook(project_dir)
    return {"shot": shot_id, "where": where, "filename": fname, "path": str(out_jpg), "linked_next_shot": linked_next}


def ingest_downloads(
    project_dir: Path,
    downloads_dir: Path | None = None,
    *,
    since_minutes: int = 180,
    dry_run: bool = False,
) -> list[dict[str, str]]:
    dl = (downloads_dir or Path("~/Downloads")).expanduser()
    doc = load_project_doc(project_dir)
    clips_dir = project_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    missing_shots = [s for s in doc.get("shots", []) if not (clips_dir / f"{s['id']}.mp4").exists()]
    cutoff = time.time() - since_minutes * 60
    candidates = (
        sorted(
            [p for p in dl.glob("*.mp4") if p.is_file() and p.stat().st_mtime >= cutoff and p.stat().st_size > 100_000],
            key=lambda p: p.stat().st_mtime,
        )
        if dl.exists()
        else []
    )
    mapped: list[dict[str, str]] = []
    for shot, src in zip(missing_shots, candidates):
        dest = clips_dir / f"{shot['id']}.mp4"
        mapped.append({"shot": shot["id"], "src": str(src), "dest": str(dest)})
        if not dry_run:
            shutil.copy2(src, dest)
            shot["clip_path"] = str(dest)

    if mapped and not dry_run:
        save_project_doc(project_dir, doc)
        export_runbook(project_dir)
    return mapped


def build_runbook(project_dir: Path) -> dict[str, Any]:
    """Build normalized runbook payload consumed identically by the Web UI and Chrome Side Panel."""
    doc = load_project_doc(project_dir)
    style = resolve_effective_style(doc)
    style.pop("_legacy_sfx_volume", None)
    prod = resolve_production(doc)
    audio_policy = resolve_audio_policy(doc)

    flow_pid = prod["flow_project_id"]
    flow_url = f"https://flow.google.com/project/{flow_pid}" if flow_pid else "https://flow.google.com/"
    usage_map = build_anchor_usage_map(doc)

    anchors_by_file: dict[str, dict[str, Any]] = {}
    anchors_out: list[dict[str, Any]] = []
    for a in doc.get("anchors", []):
        fname = a["filename"]
        rel_url = f"anchors/{fname}"
        exists = (project_dir / rel_url).exists()
        atype = infer_asset_type(a)
        item = {
            "id": a.get("id", Path(fname).stem),
            "filename": fname,
            "label": a.get("label", Path(fname).stem),
            "role": a.get("role", "视觉资产"),
            "asset_type": atype,
            "asset_type_label": asset_type_label(atype),
            "mode": a.get("mode", "t2i"),
            "ref_filename": a.get("ref_filename"),
            "aspect": a.get("aspect", prod["aspect"]),
            "model": a.get("model", prod["image_model"]),
            "prompt": a.get("prompt", ""),
            "url": rel_url,
            "exists": exists,
            "used_by": usage_map.get(fname, []),
        }
        anchors_out.append(item)
        anchors_by_file[fname] = item

    shots_out: list[dict[str, Any]] = []
    for s in doc.get("shots", []):
        sid = s["id"]
        mode = s.get("mode", "r2v")
        refs_out: list[dict[str, Any]] = []
        if mode == "r2v":
            for i, fname in enumerate(s.get("ref_files", []), 1):
                meta = anchors_by_file.get(fname, {})
                refs_out.append(
                    {
                        "role": f"参考图 {i}",
                        "role_type": "ref",
                        "filename": fname,
                        "label": meta.get("label", Path(fname).stem),
                        "url": f"anchors/{fname}",
                    }
                )
        elif mode == "i2v" and s.get("initial_frame"):
            fname = s["initial_frame"]
            meta = anchors_by_file.get(fname, {})
            refs_out.append({"role": "首帧 Start", "role_type": "start", "filename": fname, "label": meta.get("label", Path(fname).stem), "url": f"anchors/{fname}"})
        elif mode == "i2v_first_last":
            for role, rtype, key in (("首帧 Start", "start", "initial_frame"), ("尾帧 End", "end", "end_frame")):
                fname = s.get(key)
                if fname:
                    meta = anchors_by_file.get(fname, {})
                    refs_out.append({"role": role, "role_type": rtype, "filename": fname, "label": meta.get("label", Path(fname).stem), "url": f"anchors/{fname}"})

        clip_rel = f"clips/{sid}.mp4"
        clip_exists = (project_dir / clip_rel).exists() and (project_dir / clip_rel).stat().st_size > 1024
        takes_dir = project_dir / "clips" / "takes"
        takes = (
            sorted(
                [{"name": p.name, "url": f"clips/takes/{p.name}"} for p in takes_dir.glob(f"{sid}_v*.mp4") if p.is_file()],
                key=lambda x: x["name"],
            )
            if takes_dir.exists()
            else []
        )
        narr_rel = f"audio/narr_{sid}.mp3"
        narr_exists = (project_dir / narr_rel).exists()
        speech_mode = s.get("speech_mode", "vo")
        spec = resolve_shot_speech(doc, s)

        ref_names = " + ".join(r["label"] for r in refs_out) if refs_out else "无需挂图"
        if mode == "i2v_first_last" and len(refs_out) == 2:
            mount_step = f"2. 挂首尾帧：{refs_out[0]['label']} → {refs_out[1]['label']}"
        elif mode == "i2v" and refs_out:
            mount_step = f"2. 挂首帧：{refs_out[0]['label']}"
        elif refs_out:
            mount_step = f"2. 挂 {len(refs_out)} 张参考图：{ref_names}"
        else:
            mount_step = "2. 纯文生视频（无需挂图）"

        step4 = (
            "4. 音画：静音纯画面（无需视频出声，后期叠统一旁白与配乐）"
            if audio_policy["mute_clip_audio"]
            else "4. 音画：闭口纯动作（保留环境音，后期叠旁白与配乐）"
        )
        guide_steps = [
            f"1. 模式：{MODE_LABELS.get(mode, mode)}",
            mount_step,
            f"3. 规格：{prod['video_model']} · {int(s.get('duration', 8))}s · {prod['aspect']} · {prod['resolution']}",
            step4,
        ]

        shots_out.append(
            {
                "id": sid,
                "name": s.get("name", sid),
                "act": s.get("act", ""),
                "summary_zh": s.get("summary_zh", ""),
                "mode": mode,
                "mode_label": MODE_LABELS.get(mode, mode),
                "speech_mode": speech_mode,
                "speech_mode_label": SPEECH_MODE_LABELS.get(speech_mode, speech_mode),
                "speaker": spec.speaker_id,
                "speaker_name": spec.speaker_name,
                "tts_provider": s.get("tts_provider_used") or spec.provider,
                "voice_id": s.get("voice_id_used") or spec.voice_id,
                "emotion": spec.emotion,
                "speed": spec.speed,
                "duration": int(s.get("duration", 8)),
                "aspect": prod["aspect"],
                "resolution": prod["resolution"],
                "model": prod["video_model"],
                "narration": s.get("narration", ""),
                "narration_dur": s.get("narration_dur"),
                "narration_url": narr_rel if narr_exists else None,
                "highlight": s.get("highlight"),
                "continuity": s.get("continuity", ""),
                "refs": refs_out,
                "guide_steps": guide_steps,
                "prompt": s.get("prompt", ""),
                "target_clip": clip_rel,
                "clip_exists": clip_exists,
                "clip_url": clip_rel if clip_exists else None,
                "takes": takes,
                "lipsync_applied": False,
            }
        )

    slug = str(doc.get("slug") or project_dir.name)
    out_dir = project_dir / "out"
    clean_rel = f"out/{slug}_cinema_clean_1080p.mp4"
    cap_rel = f"out/{slug}_cinema_captioned_1080p.mp4"
    cover_rel = f"out/{slug}_cover.jpg"
    preview_cands = (
        sorted(out_dir.glob(f"{slug}_preview_*_captioned_1080p.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        if out_dir.exists()
        else []
    )
    preview_rel = f"out/{preview_cands[0].name}" if preview_cands else None
    bgm_rel = next((rel for rel in ("audio/bgm.mp3", "audio/bgm.wav") if (project_dir / rel).exists()), None)

    return {
        "schema_version": str(doc.get("schema_version") or "2.0"),
        "title": doc.get("title", slug),
        "slug": slug,
        "story": doc.get("story") or {},
        "style": style,
        "style_label": style["name"],
        "production": prod,
        "audio_policy": audio_policy,
        "mute_clip_audio": audio_policy["mute_clip_audio"],
        "aspect": prod["aspect"],
        "resolution": prod["resolution"],
        "video_model": prod["video_model"],
        "image_model": prod["image_model"],
        "flow_project_id": flow_pid,
        "flow_project_url": flow_url,
        "total_duration_sec": sum(s["duration"] for s in shots_out),
        "voice": audio_policy["voice"],
        "cast": doc.get("cast", []),
        "bgm_url": bgm_rel,
        "validation": validate_project_doc(doc),
        "anchors": anchors_out,
        "shots": shots_out,
        "outputs": {
            "clean_mp4": clean_rel if (project_dir / clean_rel).exists() else None,
            "captioned_mp4": cap_rel if (project_dir / cap_rel).exists() else None,
            "preview_mp4": preview_rel,
            "cover_jpg": cover_rel if (project_dir / cover_rel).exists() else None,
        },
    }


def export_runbook(project_dir: Path) -> dict[str, Any]:
    rb = build_runbook(project_dir)
    (project_dir / "runbook.json").write_text(json.dumps(rb, ensure_ascii=False, indent=2), encoding="utf-8")
    return rb
