#!/usr/bin/env python3
# [INPUT]: 依赖本地 ffmpeg/ffprobe、Pillow、schema.py、text_layout.py 与 audio_score.py
# [OUTPUT]: 提供 1080p 电影合成引擎 assemble_film（支持 mute_clip_audio 静音原视频轨、无音轨素材、无旁白纯字幕模式、参数化字幕与 1080p 封面产出）
# [POS]: src/omni_cinema 后期合成中枢，将已收集的多镜视频、统一旁白与自定义配乐合成为双母版成片
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

from omni_cinema.audio_score import prepare_bgm_wav, render_cover_image
from omni_cinema.schema import parse_color_rgba, resolve_audio_policy, resolve_effective_style, resolve_production
from omni_cinema.text_layout import load_cjk_font, wrap_cjk_mixed


def shot_lead_in_seconds(shot_index: int) -> float:
    return 0.45 if shot_index == 0 else 0.30


def probe_video_duration(path: Path) -> float:
    out = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=duration",
            "-of", "csv=p=0", str(path),
        ],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if out and out != "N/A":
        return float(out)
    fmt = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "csv=p=0", str(path),
        ],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(fmt)


def probe_media_duration(path: Path) -> float:
    out = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "csv=p=0", str(path),
        ],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def probe_has_audio_stream(path: Path) -> bool:
    out = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "a",
            "-show_entries", "stream=index",
            "-of", "csv=p=0", str(path),
        ],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return bool(out)


def render_subtitle_png(
    text: str,
    out_png: Path,
    *,
    width: int,
    height: int,
    subtitle_cfg: dict[str, Any],
    highlight: str | None = None,
) -> Path:
    """Render styled transparent subtitle PNG purely from open-ended subtitle_cfg tokens."""
    size = int(min(width, height) * float(subtitle_cfg.get("size_ratio", 0.038)))
    fnt = load_cjk_font(str(subtitle_cfg.get("font_style", "serif")), size)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    lines = wrap_cjk_mixed(draw, text, fnt, int(width * 0.80))
    line_h = int(size * 1.48)
    y0 = int(height * 0.84) - (line_h * len(lines)) // 2
    stroke_w = max(2, round(size * 0.07))

    positions: list[tuple[int, int, str, float]] = []
    max_w = 0.0
    for idx, ln in enumerate(lines):
        w_ln = draw.textlength(ln, font=fnt)
        max_w = max(max_w, w_ln)
        x = round((width - w_ln) / 2)
        y = y0 + idx * line_h
        positions.append((x, y, ln, w_ln))

    pill_bg = subtitle_cfg.get("pill_bg")
    if pill_bg and positions:
        pill_rgba = parse_color_rgba(pill_bg, (20, 18, 16, 148))
        pad_x = int(size * 0.55)
        pad_y = int(size * 0.32)
        bx0 = max(16, round((width - max_w) / 2) - pad_x)
        bx1 = min(width - 16, round((width + max_w) / 2) + pad_x)
        by0 = max(16, y0 - pad_y)
        by1 = min(height - 16, y0 + line_h * len(lines) - int(size * 0.35) + pad_y)
        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=int(size * 0.45), fill=pill_rgba)

    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    for x, y, ln, _ in positions:
        sd.text(
            (x + 2, y + 3), ln, font=fnt,
            fill=(0, 0, 0, 195), stroke_width=stroke_w + 1, stroke_fill=(0, 0, 0, 185),
        )
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(5)))
    draw = ImageDraw.Draw(img)

    cap_fill = parse_color_rgba(subtitle_cfg.get("text_color"), (250, 244, 232, 245))
    hl_fill = parse_color_rgba(subtitle_cfg.get("accent_color"), (229, 169, 59, 255))
    st_fill = parse_color_rgba(subtitle_cfg.get("stroke_color"), (22, 19, 16, 225))

    for x, y, ln, _ in positions:
        if highlight and highlight in ln:
            parts = ln.split(highlight)
            cx = float(x)
            for p_idx, part in enumerate(parts):
                if part:
                    draw.text((round(cx), y), part, font=fnt, fill=cap_fill, stroke_width=stroke_w, stroke_fill=st_fill)
                    cx += draw.textlength(part, font=fnt)
                if p_idx < len(parts) - 1:
                    draw.text((round(cx), y), highlight, font=fnt, fill=hl_fill, stroke_width=stroke_w, stroke_fill=st_fill)
                    cx += draw.textlength(highlight, font=fnt)
        else:
            draw.text((x, y), ln, font=fnt, fill=cap_fill, stroke_width=stroke_w, stroke_fill=st_fill)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return out_png


def _split_caption_parts(text: str) -> list[str]:
    raw_parts = [p.strip() for p in text.replace("。", "。|").replace("——", "——|").split("|") if p.strip()]
    if len(raw_parts) == 1 and "，" in text and len(text) > 22:
        mid = len(text) // 2
        comma_idxs = [k for k, ch in enumerate(text) if ch == "，"]
        best = min(comma_idxs, key=lambda k: abs(k - mid))
        raw_parts = [text[: best + 1].strip(), text[best + 1 :].strip()]
    return raw_parts or ([text] if text else [])


def assemble_film(
    project_dir: Path,
    *,
    xfade_s: float = 0.45,
    only_ready: bool = False,
) -> dict[str, Any]:
    """Assemble 1080p clean + captioned masters + cover poster with full mute_clip_audio & no-audio support."""
    project_dir = Path(project_dir).resolve()
    doc = json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
    all_shots = doc.get("shots", [])
    if only_ready:
        shots = [
            s for s in all_shots
            if (project_dir / "clips" / f"{s['id']}.mp4").exists()
            and (project_dir / "clips" / f"{s['id']}.mp4").stat().st_size > 1024
        ]
        if not shots:
            raise ValueError("尚无已上传的视频镜头，无法生成预览版")
    else:
        shots = all_shots
        missing = [
            s["id"] for s in shots
            if not (project_dir / "clips" / f"{s['id']}.mp4").exists()
        ]
        if missing:
            raise ValueError(f"还有镜头未上传视频素材：{', '.join(missing)}")

    is_partial = len(shots) < len(all_shots)
    style = resolve_effective_style(doc)
    prod = resolve_production(doc)
    audio_policy = resolve_audio_policy(doc)
    mute_clip_audio = audio_policy["mute_clip_audio"]
    sfx_vol = audio_policy["sfx_volume"]
    bgm_vol = audio_policy["bgm_volume"]

    out_dir = project_dir / "out"
    tmp_dir = out_dir / "_cinema_tmp"
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    aspect = prod["aspect"]
    if aspect == "16:9":
        W, H = 1920, 1080
    elif aspect == "1:1":
        W, H = 1080, 1080
    else:
        W, H = 1080, 1920
    FPS = 24

    clip_paths = [project_dir / "clips" / f"{s['id']}.mp4" for s in shots]
    durs = [probe_video_duration(p) for p in clip_paths]

    # Step 1: Normalize each video to exact video-stream duration, 1080p @ 24fps, 48kHz stereo
    norm_clips: list[Path] = []
    for i, (shot, clip, vdur) in enumerate(zip(shots, clip_paths, durs)):
        norm_p = tmp_dir / f"norm_{i:02d}.mp4"
        raw_ambient = project_dir / "clips" / "raw" / f"{shot['id']}_raw.mp4"
        use_raw = (not mute_clip_audio) and raw_ambient.exists() and raw_ambient.stat().st_size > 1024
        audio_src = raw_ambient if use_raw else clip
        has_audio = (not mute_clip_audio) and probe_has_audio_stream(audio_src)

        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(clip)]
        if has_audio and use_raw:
            cmd += ["-i", str(raw_ambient)]
            a_filter = f"[1:a]atrim=0:{vdur:.6f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[a]"
        elif has_audio:
            a_filter = f"[0:a]atrim=0:{vdur:.6f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[a]"
        else:
            a_filter = f"anullsrc=r=48000:cl=stereo,atrim=0:{vdur:.6f},asetpts=PTS-STARTPTS[a]"

        cmd += [
            "-filter_complex",
            (
                f"[0:v]trim=0:{vdur:.6f},setpts=PTS-STARTPTS,"
                f"scale={W}:{H}:flags=lanczos:force_original_aspect_ratio=decrease,"
                f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS}[v];{a_filter}"
            ),
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            str(norm_p),
        ]
        subprocess.run(cmd, check=True)
        norm_clips.append(norm_p)

    # Step 2: Cross-dissolve stitch video & ambient track
    n = len(norm_clips)
    inputs: list[str] = []
    for p in norm_clips:
        inputs += ["-i", str(p)]

    v_chains: list[str] = []
    a_chains: list[str] = []
    shot_spans: list[tuple[str, float, float]] = []
    cur_start = 0.0
    for i, (s, d) in enumerate(zip(shots, durs)):
        shot_spans.append((s["id"], round(cur_start, 3), round(cur_start + d, 3)))
        cur_start += d - (xfade_s if i < n - 1 else 0.0)
    total_dur = round(sum(durs) - xfade_s * (n - 1), 3)

    if n == 1:
        v_chains.append("[0:v]null[vmain]")
        a_chains.append("[0:a]anull[asfx]")
    else:
        prev_v, prev_a = "[0:v]", "[0:a]"
        cum_offset = durs[0] - xfade_s
        for i in range(1, n):
            out_v = f"[vx{i}]" if i < n - 1 else "[vmain]"
            out_a = f"[ax{i}]" if i < n - 1 else "[asfx]"
            v_chains.append(f"{prev_v}[{i}:v]xfade=transition=fade:duration={xfade_s:.2f}:offset={cum_offset:.3f}{out_v}")
            a_chains.append(f"{prev_a}[{i}:a]acrossfade=d={xfade_s:.2f}:c1=tri:c2=tri{out_a}")
            prev_v, prev_a = out_v, out_a
            cum_offset += durs[i] - xfade_s

    v_chains.append(f"[vmain]fade=t=in:st=0:d=0.6,fade=t=out:st={max(0.0, total_dur - 1.2):.2f}:d=1.2[vout]")
    a_chains.append(f"[asfx]volume={sfx_vol:.2f},afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.0, total_dur - 1.4):.2f}:d=1.4[sfxout]")

    stitched_base = tmp_dir / "stitched_base.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", *inputs,
            "-filter_complex", ";".join(v_chains + a_chains),
            "-map", "[vout]", "-map", "[sfxout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            str(stitched_base),
        ],
        check=True,
    )

    # Step 3: Prepare BGM WAV (custom audio/bgm.* or open mood score)
    score_wav = project_dir / "audio" / "film_score.wav"
    prepare_bgm_wav(project_dir, doc, total_dur, score_wav)

    # Step 4: Mix narration (optional if all narration files absent -> pure BGM + captions), score & ambient
    mix_inputs = ["-i", str(stitched_base), "-i", str(score_wav)]
    narr_chains: list[str] = []
    n_labels: list[str] = []
    caption_events: list[dict[str, Any]] = []
    audio_idx = 2

    for i, (shot, (_, st, ed)) in enumerate(zip(shots, shot_spans)):
        narr_path = Path(shot.get("narration_audio") or (project_dir / "audio" / f"narr_{shot['id']}.mp3"))
        if not narr_path.exists():
            alt_path = project_dir / "audio" / f"narr_{shot['id']}.mp3"
            narr_path = alt_path if alt_path.exists() else narr_path

        orig_idx = next((k for k, s0 in enumerate(all_shots) if s0["id"] == shot["id"]), i)
        narr_start = st + shot_lead_in_seconds(orig_idx)
        has_narr_file = narr_path.exists() and narr_path.stat().st_size > 100

        if has_narr_file:
            mix_inputs += ["-i", str(narr_path)]
            ms = int(round(narr_start * 1000))
            narr_chains.append(
                f"[{audio_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                f"highpass=f=85,equalizer=f=2800:width_type=o:width=1.5:g=2.0,"
                f"adelay={ms}:all=1[n{i}]"
            )
            n_labels.append(f"[n{i}]")
            audio_idx += 1
            ndur = float(shot.get("narration_dur") or probe_media_duration(narr_path))
        else:
            ndur = max(1.0, (ed - st) - 1.2)

        text = str(shot.get("narration") or "").strip()
        if text:
            hl = shot.get("highlight")
            parts = _split_caption_parts(text)
            total_chars = max(1, sum(len(p) for p in parts))
            t_cursor = narr_start
            for part in parts:
                p_dur = ndur * (len(part) / total_chars)
                caption_events.append(
                    {
                        "start": round(t_cursor, 2),
                        "end": round(min(total_dur - 0.15, t_cursor + p_dur + 0.15), 2),
                        "text": part.rstrip("。，"),
                        "highlight": hl if (hl and hl in part) else None,
                    }
                )
                t_cursor += p_dur

    narr_chains.append(
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
        f"atrim=0:{total_dur:.3f},volume={bgm_vol:.2f},afade=t=in:st=0:d=1.0,"
        f"afade=t=out:st={max(0.0, total_dur - 2.2):.2f}:d=2.2[score_trim]"
    )
    narr_chains.append(f"[0:a]atrim=0:{total_dur:.3f}[sfx_trim]")

    if n_labels:
        narr_chains.append(
            f"{''.join(n_labels)}amix=inputs={len(n_labels)}:normalize=0:duration=longest,"
            f"volume=1.35,apad,atrim=0:{total_dur:.3f}[narrmix]"
        )
        narr_chains.append("[narrmix]asplit=2[narrA][narrB]")
        narr_chains.append("[score_trim][narrA]sidechaincompress=threshold=0.025:ratio=6:attack=15:release=500[score_duck]")
        narr_chains.append(
            "[narrB][score_duck][sfx_trim]amix=inputs=3:normalize=0:duration=first,"
            "loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.95[afinal]"
        )
    else:
        narr_chains.append(
            "[score_trim][sfx_trim]amix=inputs=2:normalize=0:duration=first,"
            "loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.95[afinal]"
        )

    slug = str(doc.get("slug") or project_dir.name)
    tag = f"_preview_{shots[0]['id']}_{shots[-1]['id']}" if is_partial else "_cinema"
    clean_mp4 = out_dir / f"{slug}{tag}_clean_1080p.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", *mix_inputs,
            "-filter_complex", ";".join(narr_chains),
            "-map", "0:v", "-map", "[afinal]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(clean_mp4),
        ],
        check=True,
    )

    # Step 5: Burn open-styled subtitles onto captioned master
    captioned_mp4 = out_dir / f"{slug}{tag}_captioned_1080p.mp4"
    if caption_events:
        cap_png_dir = tmp_dir / "cap_pngs"
        cap_inputs = ["-i", str(clean_mp4)]
        ov_chains: list[str] = []
        prev = "[0:v]"
        use_hl = bool(doc.get("highlight_captions", False))
        for idx, ev in enumerate(caption_events):
            png = render_subtitle_png(
                ev["text"],
                cap_png_dir / f"cap_{idx:02d}.png",
                width=W, height=H,
                subtitle_cfg=style["subtitle"],
                highlight=ev.get("highlight") if use_hl else None,
            )
            cap_inputs += ["-i", str(png)]
            lbl = f"[ov{idx}]" if idx < len(caption_events) - 1 else "[vcap]"
            ov_chains.append(f"{prev}[{idx + 1}:v]overlay=0:0:enable='between(t,{ev['start']:.2f},{ev['end']:.2f})'{lbl}")
            prev = lbl
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error", *cap_inputs,
                "-filter_complex", ";".join(ov_chains),
                "-map", "[vcap]", "-map", "0:a",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "copy", "-movflags", "+faststart",
                str(captioned_mp4),
            ],
            check=True,
        )
    else:
        import shutil
        shutil.copy2(clean_mp4, captioned_mp4)

    cover_jpg = out_dir / f"{slug}_cover.jpg"
    render_cover_image(project_dir, doc, clean_mp4, cover_jpg, width=W, height=H)
    (out_dir / "captions_cinema.json").write_text(json.dumps(caption_events, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "partial": is_partial,
        "shot_ids": [s["id"] for s in shots],
        "total_duration": total_dur,
        "shot_spans": shot_spans,
        "style_name": style["name"],
        "mute_clip_audio": mute_clip_audio,
        "narration_tracks": len(n_labels),
        "clean_mp4": str(clean_mp4),
        "captioned_mp4": str(captioned_mp4),
        "cover_jpg": str(cover_jpg),
        "score_wav": str(score_wav),
        "caption_count": len(caption_events),
    }
