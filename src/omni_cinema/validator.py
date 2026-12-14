#!/usr/bin/env python3
# [INPUT]: 读取项目目录 project.json 或内存中的 CinemaScript 字典
# [OUTPUT]: 提供四类图像资产分类器、引用映射表与静态立项质检引擎 validate_project_doc / validate_project
# [POS]: src/omni_cinema 静态立项门禁，校验引用闭环、时长上限、提示词完备度与音画策略一致性
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from omni_cinema.schema import resolve_audio_policy, resolve_effective_style

ASSET_TYPE_LABELS: dict[str, str] = {
    "character": "角色定妆照",
    "scene": "场景母图",
    "process_ref": "过程参考图",
    "keyframe": "首尾关键帧",
    "extracted_frame": "实拍衔接帧",
}

CLOSED_MOUTH_MARKERS = (
    "closed mouth",
    "mouth closed",
    "lips closed",
    "lips gently closed",
    "relaxed mouth",
    "silent",
    "no speech",
    "no dialogue",
    "no talking",
)

NO_TEXT_MARKERS = ("no text", "no subtitle", "no subtitles", "no caption", "no watermark")


def infer_asset_type(anchor: dict[str, Any]) -> str:
    explicit = str(anchor.get("asset_type") or "").strip().lower()
    if explicit in ASSET_TYPE_LABELS:
        return explicit
    fname = str(anchor.get("filename") or "").lower()
    role = str(anchor.get("role") or "")
    if fname.startswith("frame_") or str(anchor.get("mode") or "") == "extracted" or "抽帧" in role or "实拍" in role:
        return "extracted_frame"
    if fname.startswith("char_") or "角色" in role or "定妆" in role:
        return "character"
    if fname.startswith("keyframe_") or fname.startswith("kf_") or "首" in role or "尾" in role or "关键帧" in role:
        return "keyframe"
    if fname.startswith("scene_") or "场景" in role:
        return "scene"
    return "process_ref"


def asset_type_label(asset_type: str) -> str:
    return ASSET_TYPE_LABELS.get(asset_type, ASSET_TYPE_LABELS["process_ref"])


def build_anchor_usage_map(doc: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Map each anchor filename -> list of {shot, index, name, usage} references across all shots."""
    usage: dict[str, list[dict[str, Any]]] = {}

    def _add(fname: str | None, sid: str, index: int, name: str, label: str) -> None:
        if not fname:
            return
        usage.setdefault(fname, []).append({"shot": sid, "index": index, "name": name, "usage": label})

    for idx, s in enumerate(doc.get("shots", []), 1):
        sid = s.get("id", f"S{idx:02d}")
        sname = str(s.get("name") or "").strip()
        mode = s.get("mode", "r2v")
        if mode == "r2v":
            for i, fn in enumerate(s.get("ref_files", []), 1):
                _add(fn, sid, idx, sname, f"参考图 {i}")
        elif mode == "i2v":
            _add(s.get("initial_frame"), sid, idx, sname, "首帧")
        elif mode == "i2v_first_last":
            _add(s.get("initial_frame"), sid, idx, sname, "首帧")
            _add(s.get("end_frame"), sid, idx, sname, "尾帧")
    return usage


def validate_project_doc(doc: dict[str, Any]) -> dict[str, Any]:
    """Validate an in-memory CinemaScript v1/v2 dict before spending generation credits."""
    errors: list[str] = []
    warnings: list[str] = []

    anchors = doc.get("anchors", [])
    shots = doc.get("shots", [])
    style = resolve_effective_style(doc)
    audio_policy = resolve_audio_policy(doc)

    anchor_files = {a["filename"] for a in anchors if isinstance(a, dict) and a.get("filename")}
    asset_counts: dict[str, int] = {k: 0 for k in ASSET_TYPE_LABELS}

    for a in anchors:
        if not isinstance(a, dict):
            errors.append("anchors[] 中存在非法条目（必须为对象）")
            continue
        fname = str(a.get("filename") or "").strip()
        if not fname:
            errors.append("存在未填写 filename 的视觉资产条目")
            continue
        atype = infer_asset_type(a)
        asset_counts[atype] = asset_counts.get(atype, 0) + 1
        ref_fn = a.get("ref_filename")
        if ref_fn and ref_fn not in anchor_files:
            errors.append(f"资产 {fname} 引用的 I2I 底图 {ref_fn} 未在 anchors[] 中声明")
        prompt = str(a.get("prompt") or "").strip()
        if atype != "extracted_frame":
            if not prompt:
                errors.append(f"资产 {fname} 缺少生图 Prompt")
            elif len(prompt) < 60:
                warnings.append(f"资产 {fname} 生图 Prompt 偏短（{len(prompt)} 字符），建议补全材质、光线与构图细节")

    if not shots:
        errors.append("shots[] 为空，至少需要 1 个分镜")

    mode_counts = {"r2v": 0, "i2v": 0, "i2v_first_last": 0, "t2v": 0}
    speech_counts = {"vo": 0, "lipsync": 0}
    chained_transitions = 0
    prev_end_frame: str | None = None

    for s in shots:
        if not isinstance(s, dict):
            errors.append("shots[] 中存在非法条目（必须为对象）")
            continue
        sid = str(s.get("id") or "?")
        mode = str(s.get("mode") or "r2v")
        mode_counts[mode] = mode_counts.get(mode, 0) + 1
        smode = str(s.get("speech_mode") or "vo")
        speech_counts[smode] = speech_counts.get(smode, 0) + 1
        dur = int(s.get("duration") or 0)

        if dur < 3 or dur > 15:
            errors.append(f"{sid} 时长 {dur}s 超出合法范围（3–15s）")

        if mode == "i2v_first_last":
            if dur > 10:
                errors.append(f"{sid} 为首尾帧模式（i2v_first_last），时长 {dur}s 超过上限 10s")
            if not s.get("initial_frame") or not s.get("end_frame"):
                errors.append(f"{sid} 为首尾帧模式，必须同时提供 initial_frame 与 end_frame")
        elif mode == "i2v":
            if not s.get("initial_frame"):
                errors.append(f"{sid} 为首帧模式（i2v），缺少 initial_frame")

        refs_to_check: list[tuple[str, str]] = []
        if mode == "r2v":
            for fn in s.get("ref_files", []):
                refs_to_check.append(("ref_files", fn))
        if mode in ("i2v", "i2v_first_last"):
            if s.get("initial_frame"):
                refs_to_check.append(("initial_frame", s["initial_frame"]))
            if s.get("end_frame"):
                refs_to_check.append(("end_frame", s["end_frame"]))
        for field_name, fn in refs_to_check:
            if fn not in anchor_files:
                errors.append(f"{sid} 的 {field_name} 引用了未定义图片：{fn}")

        if prev_end_frame and s.get("initial_frame") == prev_end_frame:
            chained_transitions += 1
        prev_end_frame = s.get("end_frame")

        prompt = str(s.get("prompt") or "").strip()
        p_low = prompt.lower()
        if not prompt:
            errors.append(f"{sid} 缺少视频生成 Prompt")
        else:
            if len(prompt) < 100:
                warnings.append(f"{sid} Prompt 偏简略（{len(prompt)} 字符），建议补充景别、光线与逐秒动作")
            if not any(m in p_low for m in NO_TEXT_MARKERS):
                warnings.append(f"{sid} Prompt 建议显式写入 no text / no subtitles 防止画面带乱码字幕")
            if smode == "lipsync" and not any(m in p_low for m in CLOSED_MOUTH_MARKERS):
                errors.append(f"{sid} 标为对口型镜（lipsync），Prompt 必须包含闭口/无台词约束")

        ndur = s.get("narration_dur")
        if ndur is not None and float(ndur) > 0:
            if dur < float(ndur) + 0.4:
                errors.append(f"{sid} 镜头秒数（{dur}s）不足以容纳旁白时长（{float(ndur):.2f}s），请重新配音定拍或加长时长")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "style_name": style["name"],
            "mute_clip_audio": audio_policy["mute_clip_audio"],
            "audio_mode": audio_policy["mode"],
            "anchors_total": len(anchors),
            "asset_counts": asset_counts,
            "shots_total": len(shots),
            "mode_counts": mode_counts,
            "speech_counts": speech_counts,
            "chained_transitions": chained_transitions,
        },
    }


def validate_project(project_dir: Path) -> dict[str, Any]:
    """Validate project.json inside project_dir."""
    doc = json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
    return validate_project_doc(doc)
