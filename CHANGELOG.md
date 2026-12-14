# Changelog

All notable changes to **Omni Cinema Studio** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0] - 2026-12-14

### Added
- **Standalone Python CLI & Web UI (`omni-cinema`)**: Zero-Agent-dependency local director studio serving `0.0.0.0:8765` with automatic localhost / LAN / Tailscale URL detection.
- **CinemaScript v2 Open-Style Protocol**: Style-agnostic JSON schema supporting custom visual styles, camera language, music moods, subtitle typography, and `audio_policy` (with 100% backward compatibility for legacy v1 `style_preset` projects).
- **4-Step Interactive Director Wizard**:
  - **48 Built-in Visual Styles** across **8 multi-tag categories** (`全部`, `台湾风`, `日式风`, `中国美学`, `实拍电影`, `动画与3D`, `插画绘本`, `艺术实验`) with bundled offline 16:9 preview stills, lightbox zoom, and zero-flash keyword + category live filtering.
  - **Dual-Mode Script Generation**: Zero-Key prompt export/import bridge for any web AI, plus optional OpenAI-compatible LLM direct streaming (`POST /api/wizard/generate-stream`) with live reasoning/thinking process display and one-click connection probe (`POST /api/settings/test-llm`).
- **Director Studio Workbench**:
  - Four-type visual anchor management (`character`, `scene`, `process_ref`, `keyframe`) with human-readable shot usage mapping.
  - Drag-and-drop video clip upload with automatic take history archiving/restoration and first/last frame extraction chained to the next shot.
  - Narrator-only silent-clip mode (`mute_clip_audio: true`), free `edge-tts` narration synthesis, one-click audio cleanup, custom/procedural BGM, and 1080p FFmpeg mastering (captioned master + clean master + 1080p cover).
- **Zero-Injection Chrome Side Panel (MV3)**: Packaged under `chrome-extension/` with strict zero-injection invariant (`sidePanel` + `storage` only).
- **Portable Agent Skill**: Packaged under `skill/omni-cinema-studio/` with zero hardcoded local paths for Claude Code, Cursor, Codex, Antigravity, and OpenClaw.
- **One-Command Release Builder**: `scripts/build_dist.py` builds wheel, sdist, Chrome extension ZIP, Agent Skill ZIP, and `CHECKSUMS.sha256`.
