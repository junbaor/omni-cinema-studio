module: src/omni_cinema/
level: L2
parent: ../../CLAUDE.md
members:
  __init__.py: 包根入口，导出版本号 __version__
  schema.py: CinemaScript v2 开放式剧本规范化器、JSON 提取清洗器与旧版 v1 style_preset 透明兼容层
  validator.py: 四类视觉资产分类器与静态立项质检门禁 validate_project_doc / validate_project
  style_catalog.py: 48 款带离线 16:9 参考样图的开放式视觉风格目录与 8 大多标签分类体系
  wizard.py: 脱离 Agent 的四步引导向导核心，提供零 Key 编剧提示词、SSE 流式思考生成与模型连通探测
  text_layout.py: 跨平台（macOS/Linux/Windows）CJK 字体探测与无孤字平衡中文断行引擎
  audio_score.py: 按开放 music_mood 参数化合成纯器乐配乐、自定义 BGM 适配与 1080p 封面渲染器
  tts.py: 可插拔 TTS 抽象层，默认零配置免费 edge-tts 开箱即用，兼容可选 mmx CLI
  assemble.py: 1080p FFmpeg 合成引擎，支持 mute_clip_audio 静音原视频轨、无音轨素材兼容与开放字幕样式渲染
  project_ops.py: 项目创建、分镜/资产编辑、runbook 导出、全片/单镜配音、清理音频、尾帧抽取与下载归档
  state.py: 工作区多项目扫描发现、抽卡 takes 留存、本地脱敏 SettingsStore 与异步作业编排器 StudioState
  server.py: 常驻多项目 HTTP 服务（0.0.0.0:8765，CORS 全开），托管内置 Web UI 与完整工作流 REST API
  cli.py: 可安装 `omni-cinema` 统一命令行入口（serve / init / validate / synth / clear-audio / export / assemble）
  web/: 零构建依赖原生模块化交互式 Web UI（总控台、四步自由风格向导与导演工作台）
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
