# 安全与隐私说明 (Security Policy)

## 安全设计原则

**Omni Cinema Studio** 采用**本地优先（Local-First）**与**零浏览器注入（Zero-Injection）**架构：

1. **Chrome 扩展零注入边界**：`chrome-extension/` 仅请求 `sidePanel` 与 `storage` 权限，不含 `content_scripts`、不读取第三方网站 Cookie、不向任何视频生成网页注入 DOM 或自动化脚本。
2. **凭证本地脱敏存储**：选配的大模型 API Key 仅保存在本机用户配置目录（默认 `~/.config/omni-cinema-studio/settings.json`，权限限制仅当前用户可读）；REST API 返回给前端时始终做掩码脱敏，绝不回传明文 Key。
3. **局域网绑定提示**：`omni-cinema serve` 默认绑定 `0.0.0.0` 以便手机、平板或 Tailscale 远程访问；如在公共不可信网络中使用，请显式指定 `--host 127.0.0.1` 仅限本机访问。
4. **本地文件沙箱校验**：文件上传、资产读取与抽卡恢复接口均执行路径边界校验，防止目录穿越访问工作区之外的文件。

## 漏洞反馈

如果你发现了安全漏洞（例如路径穿越、命令注入、凭据泄漏等），请**不要**直接在公开 Issue 中披露细节：

- 请通过 GitHub 仓库的 **Security Advisories（私密漏洞报告）** 提交，或联系仓库维护者说明复现路径与影响范围。
- 收到报告后我们将在核实后尽快发布修复版本并在变更日志中致谢。
