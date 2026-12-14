#!/usr/bin/env python3
# [INPUT]: 依赖本机 ffmpeg、Pillow、text_layout.py 与 schema.py 开放式风格配置
# [OUTPUT]: 提供参数化离线纯音乐合成器（minimal_guitar/warm_lullaby/atmospheric_pulse/classical_plucked/silent）、自定义 BGM 适配器与 1080p 封面渲染器
# [POS]: src/omni_cinema 声音与封面视觉渲染层，全部由用户自定义的 style 参数驱动，不绑定固定题材预设
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import math
import random
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from omni_cinema.schema import parse_color_rgba, resolve_effective_style
from omni_cinema.text_layout import load_cjk_font, wrap_cjk_mixed


def _bell_tone(freq: float, dur_s: float, sr: int = 44100, amp: float = 0.16) -> list[float]:
    n = int(dur_s * sr)
    out = [0.0] * n
    for i in range(n):
        t = i / sr
        attack = min(1.0, t / 0.012)
        decay = math.exp(-t * 2.4)
        s = (
            math.sin(2.0 * math.pi * freq * t)
            + 0.28 * math.sin(2.0 * math.pi * freq * 2.0 * t) * math.exp(-t * 3.8)
            + 0.09 * math.sin(2.0 * math.pi * freq * 3.0 * t) * math.exp(-t * 6.0)
        )
        out[i] = s * amp * attack * decay
    return out


def _plucked_string(freq: float, dur_s: float, sr: int = 44100, amp: float = 0.20, smoothing: int = 5) -> list[float]:
    n_samples = int(dur_s * sr)
    period = max(2, int(sr / freq))
    rng = random.Random(int(freq * 137))
    buf = [rng.uniform(-1.0, 1.0) for _ in range(period)]
    for _ in range(smoothing):
        buf = [(buf[i] + buf[(i + 1) % period]) * 0.5 for i in range(period)]
    out = [0.0] * n_samples
    decay = 0.9968 if freq < 260 else 0.9950
    idx = 0
    for i in range(n_samples):
        val = buf[idx]
        nxt = buf[(idx + 1) % period]
        buf[idx] = 0.5 * (val + nxt) * decay
        idx = (idx + 1) % period
        attack = min(1.0, i / (0.014 * sr))
        out[i] = val * amp * attack
    return out


def _finalize_wav(left: list[float], right: list[float], sr: int, out_wav: Path, *, reverb: str) -> Path:
    n_total = len(left)
    fade_out_n = min(max(1, n_total // 4), int(2.2 * sr))
    dry = out_wav.with_suffix(".dry.wav")
    dry.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dry), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n_total):
            tail = 1.0 if i < n_total - fade_out_n else max(0.0, (n_total - i) / max(1, fade_out_n))
            sl = math.tanh(left[i] * tail) * 0.85
            sr_v = math.tanh(right[i] * tail) * 0.85
            frames += struct.pack("<hh", int(sl * 32767), int(sr_v * 32767))
        wf.writeframes(frames)

    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(dry), "-af", reverb, str(out_wav)],
        check=True,
    )
    dry.unlink(missing_ok=True)
    return out_wav


def generate_silent_wav(out_wav: Path, total_s: float) -> Path:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo",
            "-t", f"{max(1.0, total_s):.3f}",
            "-c:a", "pcm_s16le", str(out_wav),
        ],
        check=True,
    )
    return out_wav


def generate_minimal_guitar_wav(out_wav: Path, total_s: float) -> Path:
    """Restrained indie acoustic nylon guitar + gentle piano entering warmly in the final ~42%."""
    sr = 44100
    n_total = int((total_s + 2.0) * sr)
    left = [0.0] * n_total
    right = [0.0] * n_total

    entry_s = max(0.0, total_s * 0.58) if total_s >= 18.0 else 0.0
    swell_s = min(3.0, max(1.0, (total_s - entry_s) * 0.25))
    bars = [
        [(0.0, 196.00), (0.55, 246.94), (1.10, 293.66), (1.65, 392.00), (2.20, 293.66), (2.75, 246.94)],
        [(0.0, 164.81), (0.55, 246.94), (1.10, 293.66), (1.65, 329.63), (2.20, 293.66), (2.75, 246.94)],
        [(0.0, 130.81), (0.55, 196.00), (1.10, 246.94), (1.65, 329.63), (2.20, 246.94), (2.75, 196.00)],
        [(0.0, 146.83), (0.55, 220.00), (1.10, 293.66), (1.65, 392.00), (2.20, 293.66), (2.75, 220.00)],
    ]
    piano_top = [587.33, 659.25, 493.88, 587.33]
    bar_len = 3.3

    for i in range(int(entry_s * sr), n_total):
        t = i / sr
        env = min(1.0, (t - entry_s) / max(0.2, swell_s))
        pad = (
            math.sin(2.0 * math.pi * 196.00 * t)
            + 0.45 * math.sin(2.0 * math.pi * 293.66 * t)
            + 0.25 * math.sin(2.0 * math.pi * 246.94 * t)
        ) * 0.028 * env
        left[i] += pad
        right[i] += pad * 0.96

    t_bar = entry_s + 0.15
    bar_idx = 0
    while t_bar < total_s:
        for n_i, (off, freq) in enumerate(bars[bar_idx % len(bars)]):
            onset = t_bar + off
            if onset >= total_s:
                break
            env = min(1.0, max(0.18, (onset - entry_s) / max(0.2, swell_s)))
            pluck = _plucked_string(freq, 2.8, sr=sr, amp=0.18 * env, smoothing=5)
            pan = 0.40 if n_i % 2 == 0 else 0.60
            pos = int(onset * sr)
            for j, v in enumerate(pluck):
                k = pos + j
                if k >= n_total:
                    break
                left[k] += v * (1.0 - pan) * 1.35
                right[k] += v * pan * 1.35
        p_onset = t_bar + 0.05
        if p_onset < total_s:
            env = min(1.0, max(0.2, (p_onset - entry_s) / max(0.2, swell_s)))
            p_tone = _bell_tone(piano_top[bar_idx % len(piano_top)], 2.6, sr=sr, amp=0.075 * env)
            pos = int(p_onset * sr)
            for j, v in enumerate(p_tone):
                k = pos + j
                if k >= n_total:
                    break
                left[k] += v * 0.55
                right[k] += v * 0.65
        t_bar += bar_len
        bar_idx += 1

    return _finalize_wav(left, right, sr, out_wav, reverb="lowpass=f=4600,highpass=f=55,aecho=0.8:0.74:70|150:0.28|0.18")


def generate_warm_lullaby_wav(out_wav: Path, total_s: float) -> Path:
    sr = 44100
    n_total = int((total_s + 2.0) * sr)
    left = [0.0] * n_total
    right = [0.0] * n_total
    chords = [
        [130.81, 196.00, 329.63],
        [146.83, 196.00, 293.66],
        [110.00, 164.81, 261.63],
        [174.61, 220.00, 261.63],
    ]
    melody = [
        (0.0, 523.25), (0.65, 659.25), (1.3, 783.99), (2.1, 659.25),
        (2.8, 587.33), (3.45, 659.25), (4.1, 523.25), (5.0, 440.00),
        (5.65, 523.25), (6.3, 659.25), (7.0, 587.33), (7.8, 523.25),
    ]
    for i in range(n_total):
        t = i / sr
        freqs = chords[int(t // 2.2) % len(chords)]
        breath = 0.85 + 0.15 * math.sin(2.0 * math.pi * 0.35 * t)
        for f in freqs:
            left[i] += math.sin(2.0 * math.pi * f * t) * 0.035 * breath
            right[i] += math.sin(2.0 * math.pi * (f * 1.0015) * t) * 0.035 * breath
    t_base = 0.2
    while t_base < total_s:
        for idx, (off, freq) in enumerate(melody):
            onset = t_base + off
            if onset >= total_s:
                break
            tone = _bell_tone(freq, 1.9, sr=sr, amp=0.14)
            pan = 0.38 if idx % 2 == 0 else 0.62
            pos = int(onset * sr)
            for j, v in enumerate(tone):
                k = pos + j
                if k >= n_total:
                    break
                left[k] += v * (1.0 - pan) * 1.35
                right[k] += v * pan * 1.35
        t_base += 8.8
    return _finalize_wav(left, right, sr, out_wav, reverb="lowpass=f=6000,highpass=f=60,aecho=0.8:0.7:55|115:0.25|0.18")


def generate_atmospheric_pulse_wav(out_wav: Path, total_s: float) -> Path:
    sr = 44100
    n_total = int((total_s + 2.0) * sr)
    left = [0.0] * n_total
    right = [0.0] * n_total
    arp = [293.66, 369.99, 440.00, 587.33, 440.00, 369.99, 329.63, 493.88]
    step_s = 0.45
    for i in range(n_total):
        t = i / sr
        pulse = 0.78 + 0.22 * math.sin(2.0 * math.pi * (1.0 / (step_s * 2)) * t)
        pad = (math.sin(2.0 * math.pi * 146.83 * t) + 0.5 * math.sin(2.0 * math.pi * 220.0 * t)) * 0.045 * pulse
        left[i] += pad
        right[i] += pad * 0.98
    t_cur = 0.15
    step_idx = 0
    while t_cur < total_s:
        tone = _bell_tone(arp[step_idx % len(arp)], 0.9, sr=sr, amp=0.10)
        pan = 0.42 + 0.16 * ((step_idx % 4) / 3.0)
        pos = int(t_cur * sr)
        for j, v in enumerate(tone):
            k = pos + j
            if k >= n_total:
                break
            left[k] += v * (1.0 - pan) * 1.3
            right[k] += v * pan * 1.3
        t_cur += step_s
        step_idx += 1
    return _finalize_wav(left, right, sr, out_wav, reverb="lowpass=f=5400,highpass=f=50,aecho=0.8:0.72:48|110:0.22|0.14")


def generate_classical_plucked_wav(out_wav: Path, total_s: float) -> Path:
    """Pentatonic plucked strings + warm slow-breathing cello/string pad."""
    sr = 44100
    n_total = int((total_s + 2.0) * sr)
    left = [0.0] * n_total
    right = [0.0] * n_total
    chords = [
        [73.42, 110.00, 185.00],
        [98.00, 146.83, 246.94],
        [61.74, 92.50, 146.83],
        [82.41, 123.47, 185.00],
    ]
    pent = [293.66, 329.63, 369.99, 440.00, 493.88, 587.33, 440.00, 369.99]
    for i in range(n_total):
        t = i / sr
        freqs = chords[int(t // 4.5) % len(chords)]
        breath = 0.88 + 0.12 * math.sin(2.0 * math.pi * 0.22 * t)
        for idx_f, f in enumerate(freqs):
            vib = 1.0 + 0.002 * math.sin(2.0 * math.pi * 4.5 * t + idx_f)
            ph = 2.0 * math.pi * f * vib * t
            w = (math.sin(ph) + 0.35 * math.sin(2.0 * ph)) * 0.042 * breath
            left[i] += w
            right[i] += w * 0.98
    t_cur = 0.4
    idx = 0
    while t_cur < total_s:
        pluck = _plucked_string(pent[idx % len(pent)], 3.0, sr=sr, amp=0.16, smoothing=3)
        pan = 0.42 if idx % 2 == 0 else 0.58
        pos = int(t_cur * sr)
        for j, v in enumerate(pluck):
            k = pos + j
            if k >= n_total:
                break
            left[k] += v * (1.0 - pan) * 1.4
            right[k] += v * pan * 1.4
        t_cur += 1.65
        idx += 1
    return _finalize_wav(left, right, sr, out_wav, reverb="lowpass=f=4800,highpass=f=45,aecho=0.8:0.75:65|140:0.32|0.22")


def prepare_bgm_wav(
    project_dir: Path,
    doc: dict[str, Any],
    total_s: float,
    out_wav: Path,
) -> Path:
    """Prefer custom project audio/bgm.{mp3,wav}; otherwise synthesize parameterized mood score."""
    dur = max(2.0, total_s + 1.5)
    for cand in (project_dir / "audio" / "bgm.mp3", project_dir / "audio" / "bgm.wav"):
        if cand.exists() and cand.stat().st_size > 1024:
            out_wav.parent.mkdir(parents=True, exist_ok=True)
            fade_st = max(0.0, dur - 2.0)
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-stream_loop", "-1", "-i", str(cand),
                    "-t", f"{dur:.3f}",
                    "-af", f"aresample=44100,aformat=channel_layouts=stereo,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_st:.2f}:d=2.0",
                    str(out_wav),
                ],
                check=True,
            )
            return out_wav

    mood = resolve_effective_style(doc).get("music_mood", "minimal_guitar")
    if mood == "silent":
        return generate_silent_wav(out_wav, dur)
    if mood == "warm_lullaby":
        return generate_warm_lullaby_wav(out_wav, dur)
    if mood == "atmospheric_pulse":
        return generate_atmospheric_pulse_wav(out_wav, dur)
    if mood == "classical_plucked":
        return generate_classical_plucked_wav(out_wav, dur)
    return generate_minimal_guitar_wav(out_wav, dur)


def render_cover_image(
    project_dir: Path,
    doc: dict[str, Any],
    clean_mp4: Path,
    out_jpg: Path,
    *,
    width: int,
    height: int,
) -> Path:
    """Render a 1080p poster cover from cover_anchor or clean master first frame using open style tokens."""
    style = resolve_effective_style(doc)
    sub = style["subtitle"]

    base_img: Image.Image | None = None
    cover_anchor = doc.get("cover_anchor")
    if cover_anchor:
        cand = project_dir / "anchors" / str(cover_anchor)
        if cand.exists():
            base_img = Image.open(cand).convert("RGB")

    if base_img is None:
        tmp_frame = out_jpg.with_suffix(".raw_frame.jpg")
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", "0.8", "-i", str(clean_mp4),
                "-frames:v", "1", "-q:v", "2", str(tmp_frame),
            ],
            check=True,
        )
        base_img = Image.open(tmp_frame).convert("RGB")
        tmp_frame.unlink(missing_ok=True)

    canvas = ImageOps.fit(base_img, (width, height), method=Image.Resampling.LANCZOS).convert("RGBA")
    grad = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    band_top = int(height * 0.58)
    for y in range(band_top, height):
        ratio = (y - band_top) / max(1, height - band_top)
        alpha = int(205 * (ratio ** 1.35))
        gd.line([(0, y), (width, y)], fill=(12, 10, 9, alpha))
    canvas = Image.alpha_composite(canvas, grad)

    title = str(doc.get("title") or doc.get("slug") or "Omni Cinema").strip()
    title_size = int(min(width, height) * 0.068)
    fnt = load_cjk_font(sub.get("font_style", "serif"), title_size)
    draw = ImageDraw.Draw(canvas)
    lines = wrap_cjk_mixed(draw, title, fnt, int(width * 0.84))

    line_h = int(title_size * 1.32)
    y0 = int(height * 0.80) - (line_h * len(lines)) // 2
    stroke_w = max(3, round(title_size * 0.07))
    accent = parse_color_rgba(sub.get("accent_color"), (229, 169, 59, 255))
    text_fill = parse_color_rgba(sub.get("text_color"), (250, 244, 232, 255))
    stroke_fill = parse_color_rgba(sub.get("stroke_color"), (18, 14, 12, 235))

    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    for idx, ln in enumerate(lines):
        w_ln = draw.textlength(ln, font=fnt)
        x = round((width - w_ln) / 2)
        y = y0 + idx * line_h
        sd.text((x + 3, y + 5), ln, font=fnt, fill=(0, 0, 0, 210), stroke_width=stroke_w + 1, stroke_fill=(0, 0, 0, 200))
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(6)))
    draw = ImageDraw.Draw(canvas)
    for idx, ln in enumerate(lines):
        w_ln = draw.textlength(ln, font=fnt)
        x = round((width - w_ln) / 2)
        y = y0 + idx * line_h
        draw.text((x, y), ln, font=fnt, fill=accent if idx == 0 else text_fill, stroke_width=stroke_w, stroke_fill=stroke_fill)

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_jpg, quality=92)
    return out_jpg
