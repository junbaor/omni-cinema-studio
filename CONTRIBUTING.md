# 贡献指南 (Contributing Guide)

感谢你关注 **Omni Cinema Studio**！欢迎通过 Issue 与 Pull Request 一起打磨这套开放风格的微电影创作与后期工作台。

## 开发环境准备

前置依赖：
- **Python 3.11+**（推荐使用 [uv](https://docs.astral.sh/uv/)）
- **FFmpeg**（用于 1080p 后期合成与集成测试）
  - macOS: `brew install ffmpeg`
  - Ubuntu / Debian: `sudo apt-get install -y ffmpeg`
- **Node.js 18+**（可选，用于 `node --check` 前端 JS 语法检查）

克隆并安装开发依赖：

```bash
git clone https://github.com/junbaor/omni-cinema-studio.git
cd omni-cinema-studio
uv sync --extra dev
```

启动本地开发服务：

```bash
uv run omni-cinema serve --workspace ./workspace --host 0.0.0.0 --port 8765
```

## 必须遵守的核心工程边界

提交改动前，请确保你的修改严格遵守以下不可违背的不变量：

1. **零浏览器脚本注入（Zero-Injection）**：Chrome 侧边栏扩展（`chrome-extension/`）必须是纯 Manifest V3 Side Panel，严禁添加 `content_scripts`、`scripting`、`debugger`、`tabs` 等向第三方生成网站注入脚本的权限或代码。
2. **开放风格不锁定**：内置视觉风格画廊仅作为创作灵感起点，绝不限制用户在 UI 或 `CinemaScript v2` 中自由改写任何风格、配乐与字幕样式；且必须保持对旧版 v1 `style_preset` 项目的向后兼容。
3. **零本机路径与密钥泄漏**：仓库内严禁硬编码个人主目录绝对路径或真实 API Key。
4. **纯标准 Web 前端**：`src/omni_cinema/web/` 采用零构建工具的原生模块化 HTML/CSS/JS，避免引入重型前端编译链，确保 `pip install` 即可开箱运行。

## 向视觉风格库新增风格

1. 在 `src/omni_cinema/style_catalog.py` 的 `STYLE_INSPIRATION_CHIPS` 中追加条目（确保 `id` 全局唯一、`tags` 属于 `STYLE_GALLERY_CATEGORIES` 合法分类）。
2. 将对应的 **16:9 参考样片**（推荐 `768×432` JPEG，无水印无文字）保存至 `src/omni_cinema/web/style_previews/<id>.jpg`。
3. 同步更新 `tests/test_distribution.py` 中的数量断言并运行测试。

## 提交前验证

提交 PR 前请确认以下两项命令全部通过：

```bash
# 1. 运行全量单元、集成与门禁测试
uv run pytest -v

# 2. 验证四件套分发打包产物完整性
uv run python scripts/build_dist.py
```

## Commit 规范

推荐使用 [Conventional Commits](https://www.conventionalcommits.org/)：
- `feat(...)`: 新功能（如新增视觉风格、CLI 子命令、导出格式）
- `fix(...)`: Bug 修复
- `polish(...)`: UI/UX 交互打磨
- `docs(...)`: 文档与 README 更新
- `test(...)`: 测试与门禁加固
- `refactor(...)`: 不改变外部行为的结构重构
