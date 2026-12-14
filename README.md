# Omni Cinema Studio

<p align="center">
  <strong>开放风格、脱离特定 Agent 独立运行的 AI 微电影导演与 1080p FFmpeg 后期合成工作台</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/License-MIT-E5A93B?style=flat-square" alt="MIT License" />
  <img src="https://img.shields.io/badge/CinemaScript-v2.0-2E7D32?style=flat-square" alt="CinemaScript v2.0" />
  <img src="https://img.shields.io/badge/Chrome_Extension-MV3_Zero--Injection-4285F4?style=flat-square&logo=googlechrome&logoColor=white" alt="Chrome MV3 Zero Injection" />
  <img src="https://img.shields.io/badge/Visual_Styles-48_Offline_Previews-9C6B30?style=flat-square" alt="48 Visual Styles" />
</p>

> 一条命令启动本地导演台，无需依赖特定 AI Agent 即可完成 **故事构思 → 自由定义/点选视觉风格 → 双模标准剧本生成 → 资产管理与抽卡留档 → 纯旁白配音 / 静音视频处理 → 1080p 成片输出**，并同时提供**零注入 Chrome 侧边栏扩展**与**可移植标准 Agent Skill**。

<p align="center">
  <img src="docs/assets/style-gallery-preview.jpg" alt="Omni Cinema Studio 48 Built-in Visual Styles Showcase" width="100%" />
</p>

---

## 核心特性

- **完全脱离 Agent 独立运行**：内置零构建依赖的交互式 Web UI（`omni-cinema serve`）与统一命令行工具，普通创作者不装任何 AI Agent 客户端也能走完从灵感、分镜到 1080p 成片的全流程。
- **开放风格 + 48 款离线参考风格画廊**：不写死、不锁死任何画风。内置 **8 大多标签分类 × 48 款带离线 16:9 参考样片** 的视觉风格库，支持**零闪烁原位分类筛选、实时关键词搜索、灯箱看大图**，点选后可在下方自由改写画面提示词、镜头语言、配乐氛围与实时预览字幕样式。
- **双模标准剧本生成（CinemaScript v2）**：
  - **零 Key 免费桥接模式**：向导一键打包带完整 Schema 约束的导演提示词，复制到任意网页 AI（Gemini / ChatGPT / Claude / DeepSeek / 豆包）→ 粘回 JSON 自动剥离 Markdown 并静态质检入库；
  - **选配直连大模型流式模式**：支持任意 OpenAI 兼容接口（DeepSeek / OpenAI / Gemini / Ollama 等），内置**一键连通性测试**与 **SSE 实时思考过程 + 剧本流式输出**。
- **全流程导演工作台**：
  - **四类视觉资产管理**（角色定妆照、核心场景、工艺/动作参考、首尾关键帧），自动展示人类可读的引用镜头映射（如「用于 3 镜：第1镜 · 第4镜 · 第9镜」）；
  - **多版本抽卡留档与尾帧衔接**：拖拽上传视频自动归档历史版本（`takes/`）可随时一键恢复；一键抽取任意镜头首帧/尾帧并自动绑定至下一镜参考图；
  - **零嘴型穿帮纯旁白模式**：默认支持 `narrator_only` + `mute_clip_audio: true`（自动静音原生成视频杂音、兼容无音轨素材），内置免费开箱即用的 `edge-tts` 配音、一键清理旧音频、参数化纯器乐配乐/自定义 BGM、以及一键输出 **1080p 字幕成片 + 纯净无字幕母版 + 1080p 封面图**。
- **零注入 Chrome 侧边栏（MV3）**：仅声明 `sidePanel` 与 `storage` 权限，**零 `content_scripts`、零页面 DOM 注入、零风控风险**，贴在 Google Flow、可灵、即梦、Runway 等任意网页旁同步复制提示词与拖拽上传素材。
- **可移植标准 Agent Skill**：零本机路径硬编码，可直接放入 Claude Code、Cursor、Codex、Antigravity、OpenClaw 等 AI 助手作为上游访谈编剧技能，输出与 Web UI 完全互通的 `CinemaScript v2` JSON。

---

## 架构总览

```mermaid
flowchart LR
    U["创作者 / 任意 AI 助手"] --> W["Web UI 四步向导 / 可移植 Agent Skill"]
    W --> S["CinemaScript v2 标准剧本<br/>(project.json · 100% 兼容 v1)"]
    S --> V["静态立项质检器<br/>(validator.py)"]
    V --> D["导演工作台 Web UI & REST API<br/>+ Chrome 零注入侧边栏 (MV3)"]
    D --> A["视觉资产 / 分镜抽卡留档 / 首尾帧衔接"]
    D --> T["免费 edge-tts 旁白 & 纯器乐/自定义 BGM"]
    A --> F["FFmpeg 1080p 后期引擎<br/>(静音原轨 / 平衡中文断行字幕)"]
    T --> F
    F --> O["输出成品<br/>1080p 字幕版 · 纯净母版 · 1080p 封面"]
```

---

## 快速开始

### 环境要求

- **Python 3.11+**（推荐使用 [uv](https://docs.astral.sh/uv/) 管理环境）
- **FFmpeg**（用于 1080p 视频转场、混音与字幕烧录）
  - macOS: `brew install ffmpeg`
  - Ubuntu / Debian: `sudo apt-get install -y ffmpeg`
  - Windows: `winget install Gyan.FFmpeg`

### 安装与启动

```bash
# 方式 1：源码克隆并用 uv 启动（推荐）
git clone https://github.com/junbaor/omni-cinema-studio.git
cd omni-cinema-studio
uv sync
uv run omni-cinema serve --workspace ~/OmniCinemaProjects --open

# 方式 2：通过打包好的 wheel 在任意机器一行安装
pip install dist/omni_cinema_studio-2.0.0-py3-none-any.whl
omni-cinema serve --workspace ~/OmniCinemaProjects --open
```

服务默认监听 `0.0.0.0:8765`，启动后自动识别并打印：
- 本机访问地址（`http://127.0.0.1:8765/`）
- 局域网访问地址（自动过滤代理 TUN 虚拟网卡地址）
- Tailscale 远程访问地址（若本机已启用 Tailscale）

> 若只需本机访问，可传入 `--host 127.0.0.1`。若要打开已有的旧版项目目录，直接通过 `--workspace /path/to/projects` 指定即可自动兼容加载。

---

## 视觉风格画廊（48 款 · 8 大分类）

在向导第二步「视觉风格」中，所有风格均自带离线 `768×432` 16:9 参考样片，支持多标签切换与中英文关键词实时过滤：

| 分类 | 数量 | 代表风格举例 |
| --- | ---: | --- |
| **台湾风** | 8 | 台湾盛夏怀旧胶片、台湾夜市人间烟火、花东海岸蓝色胶片、九份山城雨雾红灯、台湾青春老校园胶片、台南红砖老厝午后、平溪老街铁道天灯、垦丁热带日落公路 |
| **日式风** | 11 | 岩井俊二逆光胶片、新海诚光影动画、复古赛璐璐动画、昭和夕阳商店街、京都枯山水禅意、深夜食堂暖灯、镰仓湘南电车、北海道冬日雪原、日式彩铅绘本、和风百鬼夜行、浮世绘木版画 |
| **中国美学** | 7 | 东方古典电影、写意水墨丹青、敦煌壁画矿石岩彩、江南烟雨青瓦白墙、民国上海复古胶片、传统皮影戏暖光剪影、青绿山水千里江山 |
| **实拍电影** | 25 | 涵盖港风霓虹慢门、雨夜赛博霓虹、现代极简科普、法国新浪潮巴黎胶片、硬核科幻太空史诗、顶级自然生态微距及所有实拍地域胶片 |
| **动画与3D** | 11 | 电影级 3D 温暖动画、手工定格黏土微缩、手工羊毛毡微缩世界、潮流波普漫画、法式清线手绘漫画、30年代复古胶片卡通、几何折纸低多边形等 |
| **插画绘本** | 12 | 手工水彩绘本、手工立体剪纸剧场、蜡笔油画棒童真绘本、复古童话木刻版画、复古孔版印刷、厚涂油画印象派等 |
| **艺术实验** | 10 | 韦斯·安德森对称糖果风、极简黑白银盐胶片、复古孔版印刷版画、梦核复古 VHS 录像带等 |

> 所有内置风格均只是**开放式起点**：点选后会自动填充中英文质感描述、镜头语言、配乐氛围与字幕样式，你随时可以自由修改成任意独创风格。

---

## 命令行参考（CLI）

除了图形化 Web UI，所有核心能力均可通过 `omni-cinema` 命令独立调用：

```bash
omni-cinema serve --workspace ~/OmniCinemaProjects --host 0.0.0.0 --port 8765  # 启动 Web 工作台与 REST API
omni-cinema init --workspace ~/OmniCinemaProjects --title "雨夜老车站"         # 初始化标准 CinemaScript v2 骨架
omni-cinema validate <project_dir>                                             # 执行静态立项质检（零幽灵引用/提示词检查）
omni-cinema synth <project_dir>                                                # 批量合成 edge-tts 旁白配音
omni-cinema clear-audio <project_dir>                                          # 一键清理旧合成音频与临时缓存
omni-cinema export <project_dir>                                               # 导出 runbook.json 导演操作台数据
omni-cinema assemble <project_dir>                                             # 一键合成 1080p 字幕版、纯净母版与封面图
```

---

## Chrome 零注入侧边栏扩展（MV3）

扩展位于 [`chrome-extension/`](chrome-extension/)，严格满足 **Manifest V3 零注入安全不变量**（仅申请 `sidePanel` + `storage` 权限，不向第三方网页注入任何脚本）：

1. 运行 `uv run python scripts/build_dist.py` 解压 `dist/omni-cinema-chrome-extension-v2.0.0.zip`，或直接使用仓库内 [`chrome-extension/`](chrome-extension/) 目录。
2. 在 Chrome 打开 `chrome://extensions/`，开启右上角 **开发者模式**，点击 **加载已解压的扩展程序** 并选择该目录。
3. 打开任意 AI 生图 / 生视频网站，点击工具栏扩展图标唤出右侧导演侧边栏，填入本地或 Tailscale 地址（如 `http://127.0.0.1:8765`）即可同步选镜、复制 Prompt、拖拽上传素材与一键合成。

---

## 作为可移植 Agent Skill 使用

标准技能包位于 [`skill/omni-cinema-studio/`](skill/omni-cinema-studio/)，不包含任何私有路径或预设风格锁定。复制到任意支持 Agent Skills 的工具目录即可生效：

```bash
# Claude Code / Codex / Antigravity / OpenClaw 等常见目录任选其一
cp -R skill/omni-cinema-studio ~/.claude/skills/omni-cinema-studio
cp -R skill/omni-cinema-studio ~/.agents/skills/omni-cinema-studio
cp -R skill/omni-cinema-studio ~/.gemini/skills/omni-cinema-studio
```

加载后对你的 AI 助手说「用 `omni-cinema-studio` 策划一部短片」，它会按四步访谈与你共创故事与风格，并产出可直接导入 Web UI 的 `CinemaScript v2` JSON。

---

## CinemaScript v2 标准剧本协议

核心结构由 `schema_version`、`style`、`audio_policy`、`anchors[]` 与 `shots[]` 组成（完整字段定义见 [`cinema-script-schema.md`](skill/omni-cinema-studio/references/cinema-script-schema.md)）：

```json
{
  "schema_version": "2.0",
  "title": "风铃的夏天",
  "slug": "windchime-summer",
  "aspect": "16:9",
  "style": {
    "name": "台湾盛夏怀旧胶片",
    "visual_prompt_prefix": "Live-action 35mm Kodak Portra 400 analog film, warm late-summer window daylight...",
    "camera_language": "生活流固定全景与低角度浅景深近景交替",
    "music_mood": "minimal_guitar",
    "subtitle": { "font_style": "serif", "text_color": "#FAF4E8", "pill_bg": null }
  },
  "audio_policy": {
    "mode": "narrator_only",
    "mute_clip_audio": true,
    "voice": { "provider": "edge", "voice_id": "zh-CN-XiaoxiaoNeural", "rate": "-4%" }
  },
  "anchors": [
    { "id": "a1", "kind": "character", "filename": "char_lead.jpg", "label": "主角定妆照", "prompt": "..." }
  ],
  "shots": [
    { "id": "S01", "name": "盛夏开场", "mode": "r2v", "duration": 8, "ref_files": ["char_lead.jpg"], "narration": "蝉鸣落下时，玻璃风铃轻轻响了一声。", "prompt": "..." }
  ]
}
```

---

## 构建全套分发产物

一键产出四件套标准分发包与 SHA-256 校验清单：

```bash
uv run python scripts/build_dist.py
```

产物输出至 `dist/`：
- `omni_cinema_studio-2.0.0-py3-none-any.whl` & `omni_cinema_studio-2.0.0.tar.gz`（含全部 48 张离线风格样片）
- `omni-cinema-chrome-extension-v2.0.0.zip`（零注入 Chrome MV3 扩展包）
- `omni-cinema-studio-skill-v2.0.0.zip`（可移植标准 Agent Skill 包）
- `CHECKSUMS.sha256`（SHA-256 完整性校验清单）

---

## 目录结构

```text
omni-cinema-studio/
├── src/omni_cinema/            # 核心 Python 引擎、CinemaScript v2、CLI、REST 服务与原生 Web UI
│   ├── style_catalog.py        # 48 款 8 大分类视觉风格单一真相源
│   ├── wizard.py               # 双模向导、SSE 流式思考与 LLM 连通探测
│   ├── assemble.py             # FFmpeg 1080p 后期合成与平衡中文断行字幕
│   └── web/                    # 零构建依赖原生 Web UI 与 48 张离线 16:9 样片
├── chrome-extension/           # 零注入 Manifest V3 Chrome Side Panel 扩展
├── skill/omni-cinema-studio/   # 可移植标准 Agent Skill 与协议参考手册
├── scripts/build_dist.py       # 一键构建四件套分发产物与 SHA-256 校验器
├── tests/                      # 单元、端到端集成、零注入、零泄漏与 JS 语法门禁测试
└── docs/assets/                # 文档展示资源
```

---

## 开发、测试与贡献

```bash
# 安装开发依赖并运行全量门禁测试（含 FFmpeg 1080p 端到端合成、SSE 流式与零泄漏审计）
uv sync --extra dev
uv run pytest -v
```

- 贡献流程与新增视觉风格规范见 [CONTRIBUTING.md](CONTRIBUTING.md)
- 安全边界与漏洞反馈说明见 [SECURITY.md](SECURITY.md)
- 版本更新历史见 [CHANGELOG.md](CHANGELOG.md)

## License

本项目基于 [MIT License](LICENSE) 开源。
