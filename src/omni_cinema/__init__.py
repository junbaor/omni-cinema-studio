# [INPUT]: 聚合 omni_cinema 包内 schema、wizard、validator、project_ops、state 与 server 公共能力
# [OUTPUT]: 导出 __version__ 与标准包顶层元信息
# [POS]: src/omni_cinema 包根入口，供 CLI、测试与外部 Python 代码引用
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

__version__ = "2.0.0"
__all__ = ["__version__"]
