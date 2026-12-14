// [INPUT]: 依赖 Chrome Extension MV3 sidePanel 与 action API
// [OUTPUT]: 注册点击工具栏图标直接展开原生 Chrome Side Panel（零内容脚本注入）
// [POS]: chrome-extension/ 后台 Service Worker
// [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

chrome.sidePanel
  .setPanelBehavior({ openPanelOnActionClick: true })
  .catch(() => {});
