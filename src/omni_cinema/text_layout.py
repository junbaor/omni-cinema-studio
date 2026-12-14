#!/usr/bin/env python3
# [INPUT]: 依赖 Pillow ImageDraw/ImageFont 与操作系统字体路径（macOS / Linux / Windows）
# [OUTPUT]: 提供跨平台中文字体加载器 load_cjk_font 与避免孤字和行首标点的平衡断行器 wrap_cjk_mixed
# [POS]: src/omni_cinema 排版基础层，被字幕渲染与 1080p 封面渲染共同调用
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PIL import ImageFont

SERIF_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/System/Library/Fonts/STSong.ttf",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSerifCJK-Regular.ttc",
    "C:/Windows/Fonts/simsun.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
]

SANS_FONT_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
]

_TOKEN_RE = re.compile(r"[A-Za-z0-9_'-]+|\s+|.")
_NO_LINE_START = set("！。，、？：；”’）》】!?.,:;")
_PREFERRED_BREAKS = ("：", "，", "！", "。", "？", "；", "·", "—", ":")


def load_cjk_font(font_style: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load the best available serif or sans CJK font across macOS/Linux/Windows."""
    candidates = SANS_FONT_CANDIDATES if (font_style or "").lower() == "sans" else SERIF_FONT_CANDIDATES
    for candidate in candidates:
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                continue
    return ImageFont.load_default()


def wrap_cjk_mixed(draw: Any, text: str, fnt: Any, max_w: float) -> list[str]:
    """Wrap CJK, English, and mixed text cleanly within max_w pixels, avoiding orphan punctuation."""
    clean = text.strip()
    if not clean:
        return [text]
    if draw.textlength(clean, font=fnt) <= max_w:
        return [clean]

    mid = len(clean) / 2.0
    best_pair: tuple[float, list[str]] | None = None
    for idx, ch in enumerate(clean):
        if ch in _PREFERRED_BREAKS and 1 <= idx < len(clean) - 1:
            left = clean[: idx + 1].rstrip("，、：") if ch == "：" else clean[: idx + 1].strip()
            right = clean[idx + 1 :].strip()
            if not left or not right:
                continue
            lw = draw.textlength(left, font=fnt)
            rw = draw.textlength(right, font=fnt)
            if lw <= max_w and rw <= max_w:
                score = abs((idx + 1) - mid) + abs(lw - rw) / max(1.0, max_w) * 4.0
                if best_pair is None or score < best_pair[0]:
                    best_pair = (score, [left, right])
    if best_pair is not None:
        return best_pair[1]

    tokens = _TOKEN_RE.findall(clean)
    lines: list[str] = []
    cur = ""
    for tok in tokens:
        if tok.isspace():
            if cur and not cur.endswith(" "):
                trial = cur + " "
                if draw.textlength(trial, font=fnt) <= max_w:
                    cur = trial
            continue
        trial = cur + tok
        if draw.textlength(trial, font=fnt) <= max_w or not cur:
            cur = trial
        elif tok in _NO_LINE_START:
            cur = trial
        else:
            lines.append(cur.rstrip())
            cur = tok
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [clean]
