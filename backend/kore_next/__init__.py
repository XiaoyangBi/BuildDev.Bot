"""KoreAgent Next 包的声明层。

[INPUT]: 不依赖任何模块
[OUTPUT]: 导出包版本常量 __version__
[POS]: 声明 kore_next 包的独立身份，是全包的包根。server.py 读取 __version__ 填入服务元数据。它不承载任何逻辑。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

__version__ = "0.1.0"
