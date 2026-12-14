project: omni-cinema-studio - 独立可分发的开放风格微电影导演与后期工作台（脱离 Agent 独立运行，附带零注入 Chrome 侧边栏与可移植标准 Agent Skill）
stack: Python 3.11+ + hatchling + Pillow + edge-tts + FFmpeg + 原生模块化 Web UI + Chrome Manifest V3 Side Panel + 标准 Agent Skill
directory:
  src/omni_cinema/: 核心 Python 引擎、CinemaScript v2 规范、48 款风格目录、分步引导向导、REST API、CLI 与内嵌交互式 Web UI（1 个子目录：web/）
  chrome-extension/: 独立可分发的零注入 Manifest V3 Chrome Side Panel 扩展（v2.0.0）
  skill/: 零硬编码路径、零内置风格锁定的标准可移植 Agent Skill（1 个子目录：omni-cinema-studio/）
  scripts/: 一键打包四件套分发产物的构建脚本
  tests/: 自动化门禁测试套件（覆盖 v2/v1 剧本兼容、向导生成与导入、静音视频合成、Web API、零注入、零泄漏与分发包完整性）
  docs/: 开源文档展示资源（1 个子目录：assets/）
  .github/: GitHub Actions CI 工作流与 Issue/PR 模板（2 个子目录：workflows/、ISSUE_TEMPLATE/）
config:
  pyproject.toml: Python 包元数据、PyPI 分类、omni-cinema CLI 入口与 hatchling 构建配置
  README.md: 开源主文档（架构图、48 款风格展示、快速开始、扩展与 Skill 集成指南）
  CONTRIBUTING.md: 贡献者开发环境、零注入/零泄漏不变量与新增视觉风格指南
  SECURITY.md: 本地优先架构、零注入边界与凭据脱敏安全声明
  CHANGELOG.md: Keep a Changelog 版本变更日志
  LICENSE: MIT 开源许可证
