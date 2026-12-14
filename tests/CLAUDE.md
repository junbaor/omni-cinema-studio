module: tests/
level: L2
parent: ../CLAUDE.md
members:
  test_schema_and_wizard.py: 验证 CinemaScript v2 自由风格、旧版 v1 透明兼容、Markdown JSON 清洗、零 Key 提示词与 Mock OpenAI API 直连生成
  test_engine_and_server.py: 验证 Web UI 托管、全链路 REST API、静音/无音轨 1080p 合成、清理音频、抽卡恢复与脱敏配置持久化
  test_distribution.py: 分发质量硬门禁（零本机私人路径泄漏、Chrome 零注入约束、全量 JS 语法检查与四件套 ZIP/Wheel 打包校验）
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
