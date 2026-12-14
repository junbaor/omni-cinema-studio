# CinemaScript v2 标准剧本 JSON 契约

本契约定义 Omni Cinema Studio 的唯一标准项目文件（`project.json`）。所有字段自明、开放且不依赖任何内置硬编码风格。

## 顶层结构

```json
{
  "schema_version": "2.0",
  "title": "作品中文或英文标题",
  "slug": "ascii-project-slug",
  "story": {
    "logline": "一句话核心故事梗概",
    "audience": "目标受众或发布场景",
    "narrative_arc": "起 → 承 → 转 → 合 叙事弧线概述"
  },
  "style": {
    "name": "用户自定义的风格名称",
    "visual_prompt_prefix": "英文统一视觉美学基准词（画风、材质、光线、色温、颗粒感）",
    "color_palette": ["主色调1", "辅助色2", "点缀色3"],
    "camera_language": "机位、焦段与运镜风格说明",
    "music_mood": "minimal_guitar | warm_lullaby | atmospheric_pulse | classical_plucked | silent",
    "music_prompt": "用于外部 AI 音乐工具的英文器乐提示词",
    "subtitle": {
      "font_style": "serif | sans",
      "text_color": "#FAF4E8",
      "accent_color": "#E5A93B",
      "stroke_color": "#161310",
      "pill_bg": null,
      "size_ratio": 0.038
    }
  },
  "production": {
    "aspect": "16:9 | 9:16 | 1:1",
    "resolution": "720p",
    "video_model": "Omni 1.2 Flash",
    "image_model": "Nano Banana 2",
    "target_tool": "Google Flow",
    "flow_project_id": ""
  },
  "audio_policy": {
    "mode": "narrator_only | multi_voice",
    "mute_clip_audio": true,
    "sfx_volume": 0.0,
    "bgm_volume": 0.85,
    "voice": {
      "provider": "edge",
      "voice_id": "zh-CN-XiaoxiaoNeural",
      "rate": "-4%"
    }
  },
  "cast": [
    {
      "id": "narrator",
      "name": "主旁白",
      "role": "全片统一解说旁白",
      "tts_provider": "edge",
      "voice_id": "zh-CN-XiaoxiaoNeural"
    }
  ],
  "anchors": [
    {
      "id": "a01_char_lead",
      "filename": "char_lead.jpg",
      "label": "主角定妆照",
      "role": "角色定妆锚点",
      "asset_type": "character | scene | process_ref | keyframe",
      "mode": "t2i | i2i",
      "ref_filename": null,
      "aspect": "16:9",
      "model": "Nano Banana 2",
      "prompt": "具体英文生图提示词（≥100字符，含 no text, no watermark）"
    }
  ],
  "shots": [
    {
      "id": "S01",
      "name": "镜头标题",
      "act": "一 · 起",
      "speaker": "narrator",
      "speech_mode": "vo",
      "mode": "r2v | i2v | i2v_first_last | t2v",
      "duration": 8,
      "ref_files": ["char_lead.jpg"],
      "initial_frame": null,
      "end_frame": null,
      "summary_zh": "【景别与机位】中文画面、动作与光影摘要",
      "continuity": "与前后镜头的视觉衔接说明",
      "narration": "自然口语化中文旁白（约 3.6–4.2 字/秒）",
      "prompt": "具体英文生视频提示词（含 [0-4s] [4-8s] 逐秒动作与负向禁令）"
    }
  ]
}
```

## 静态质检硬规则（`omni-cinema validate`）

1. **引用零幽灵**：`shots[].ref_files`、`initial_frame`、`end_frame` 与 `anchors[].ref_filename` 引用的文件名必须全部在 `anchors[]` 中声明。
2. **时长边界**：常规镜头 `duration` 范围 `3–15` 秒；首尾帧模式 `i2v_first_last` 必须同时提供 `initial_frame` 与 `end_frame` 且 `duration <= 10`。
3. **音画一致性**：当 `audio_policy.mute_clip_audio = true` 时，每镜英文 `prompt` 结尾需写明 `silent video, no audio, no speech, no sound effects, no text, no subtitles, no watermark`。
4. **纯旁白模式**：当 `audio_policy.mode = "narrator_only"` 时，全部镜头 `speaker = "narrator"` 且 `speech_mode = "vo"`。
