---
name: omni-cinema-studio
description: >
  以开放式分步访谈引导用户自由定义视觉风格、故事大纲、画幅与音画策略，产出标准化 CinemaScript v2 剧本 JSON，并无缝衔接 Omni Cinema Studio 可视化 Web UI 与零注入 Chrome 侧边栏完成生图、分镜制作、配音与 1080p 成片合成。适用于任何微电影、故事短片、绘本视频、科普短片或视觉散文策划。不锁定固定风格，不依赖特定私有仓库。
---

# Omni Cinema Studio — 开放风格微电影导演 Skill

本 Skill 负责把用户的任意创意，通过**分步访谈 → 开放风格共创 → 标准 CinemaScript v2 剧本输出**，交付给 **Omni Cinema Studio Web UI / CLI / Chrome 侧边栏** 完成后续资产上传、版本挑选、配音与 1080p 成片合成。

> **核心原则**
> 1. **风格完全由用户定义**：绝不强行套用固定风格模板；必须先倾听或引导用户确定属于本片的视觉质感、光影色调、镜头语言、配乐氛围与字幕风格。
> 2. **零自动化风控边界**：只产出标准剧本、本地配音与 FFmpeg 合成，严禁编写任何浏览器自动化点击脚本或向第三方生成网页注入脚本。
> 3. **软件可独立运行**：本 Skill 仅作为上游创意编剧与标准化输出接口；用户脱离 Agent 也可直接在 Web UI 四步向导中完成全部流程。

## 标准四步引导工作流

按需阅读 `references/interview-playbook.md`、`references/cinema-script-schema.md` 与 `references/prompt-craft.md`：

### 第 1 步：问故事（主题、主角与因果弧线）
若用户尚未说清故事细节，先用简洁清晰的提问确认：
1. **想讲什么故事？**（原创故事、绘本改编、历史典故、科普概念、或现成文稿）
2. **主角与核心意象是谁？**（外貌年龄、穿着特征、标志性道具或视觉记忆点）
3. **目标节奏与镜数**：短小精悍（6–8 镜，约 1 分钟）还是完整叙事（10–15 镜，约 2 分钟）？

### 第 2 步：自由定义风格（不预设、不设限）
主动询问用户期望的视觉风格，切勿硬塞固定预设；如果用户暂时没有想法，可给出 3–4 个跨度大的方向供其挑选或混搭：
- **视觉媒介与质感**（例如：35mm 胶片生活流 / 手工水彩绘本 / 定格黏土微缩 / 黑白默片 / 电影级纪录片 / 赛博雨夜实拍 / 像素或木刻版画等任意方向）
- **色彩与光影氛围**（冷暖、时间段、主色与点缀色）
- **镜头语言与转场节奏**（克制固定机位、缓慢推镜、微距特写、首尾帧蜕变等）
- **配乐氛围与字幕视觉**：映射到 `style.music_mood`（`minimal_guitar` / `warm_lullaby` / `atmospheric_pulse` / `classical_plucked` / `silent`）与 `style.subtitle`（`serif` 或 `sans`、文字色、是否加半透明底框）。

### 第 3 步：确认规格与声音策略
1. **画幅与目标生成工具**：`16:9`（横屏）、`9:16`（竖屏）或 `1:1`；以及用户打算使用的生图/生视频工具（如 Google Flow、可灵、即梦、Runway 等）。
2. **声音模式（重要）**：
   - **纯旁白解说 + 视频静音（推荐默认）**：`audio_policy.mode = "narrator_only"` 且 `audio_policy.mute_clip_audio = true`，全片单一旁白、所有镜头 `speech_mode = "vo"`、不配其他角色语音、所有英文分镜 Prompt 末尾明确写入 `silent video, no audio, no speech, no sound effects, no text, no subtitles, no watermark`。
   - **纯旁白 + 保留视频环境音**：`mute_clip_audio = false`，英文 Prompt 写明自然环境音效但仍保持 `no speech`。
   - **多角色配音**：仅当用户明确需要多音色演绎时启用。

### 第 4 步：输出标准 CinemaScript v2 JSON 并交接给 Web UI
严格按照 `references/cinema-script-schema.md` 生成完整 JSON，并确保满足：
- 四类视觉资产（`character` / `scene` / `process_ref` / `keyframe`）先在 `anchors[]` 声明；`shots[]` 引用的所有文件名 100% 在 `anchors[]` 中存在，零幽灵引用；
- 每条生图与生视频英文 `prompt` 严格按 `references/prompt-craft.md` 写全具体视觉维度与逐秒动作（`[0-4s] ... [4-8s] ...`），绝不写抽象空洞词；
- 每镜中文 `narration` 字数匹配该镜 `duration`（约 3.6–4.2 字/秒，留足 1.2s 呼吸余韵）。

#### 交付与本地集成方式
- **方式 A（本机已安装 `omni-cinema` CLI）**：
  1. 将标准 JSON 写入 `<workspace>/<slug>/project.json`（默认工作区 `~/OmniCinemaProjects` 或用户指定目录）；
  2. 执行静态立项质检：
     ```bash
     omni-cinema validate <workspace>/<slug>
     ```
  3. 仅在用户确认剧本满意后，按需执行配音与启动 Web UI：
     ```bash
     omni-cinema synth <workspace>/<slug>
     omni-cinema serve --workspace <workspace> --host 0.0.0.0 --port 8765
     ```
- **方式 B（纯对话软件 / 无本地命令行权限）**：
  直接将完整合法的 `CinemaScript v2` JSON 代码块输出给用户，提示用户打开 Omni Cinema Studio Web UI 点击 **「导入标准剧本」** 粘贴即可一键入库制作。
