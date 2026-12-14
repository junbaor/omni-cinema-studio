module: chrome-extension/
level: L2
parent: ../CLAUDE.md
members:
  manifest.json: Manifest V3 零注入扩展清单（v2.0.0），仅声明 sidePanel/storage 与本地/内网服务读取权限
  background.js: 后台 Service Worker，注册点击图标直接打开 Chrome 原生侧边栏
  sidepanel.html: 侧边栏结构页，提供服务连接、项目切换、直达 Web 大屏与新建向导入口
  sidepanel.css: 暖黑胶片风格窄栏样式表
  sidepanel_render.js: 纯视图渲染层，渲染四类视觉资产、分镜指引与配音/BGM/1080p 成片页
  sidepanel.js: 侧边栏状态与 API 控制器，驱动多项目同步、拖拽上传、抽卡恢复、音频清理与异步成片轮询
  icons/: 16/48/128 三档扩展图标 PNG 资源
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
