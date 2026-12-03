"""BuildDev.Bot 命令行入口。

[INPUT]: 依赖 .application 的 Application；依赖 .config 的 Settings；依赖 .server 的 main（别名 server_main）；依赖标准库 argparse、asyncio
[OUTPUT]: 导出 chat、main
[POS]: 命令行入口。它提供 chat 交互与 serve 服务两种模式。chat 直接驱动 Application，serve 转交 server.main。它不实现 RPC，也不装配子系统。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import argparse
import asyncio

from .application import Application
from .config import Settings
from .server import main as server_main


async def chat() -> None:
    app = Application(Settings())
    await app.start()
    conversation = (await app.conversation_create({"title": "CLI Chat"}))["conversation"]
    print("BuildDev.Bot CLI（输入 /quit 退出）")
    try:
        while True:
            text = input("You> ").strip()
            if text in {"/quit", "/exit"}:
                break
            if not text:
                continue
            result = await app.conversation_send({"conversation_id": conversation["id"], "content": text})
            print(f"BuildDev.Bot> {result['content'] or ''}")
    finally:
        await app.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", nargs="?", default="chat", choices=["chat", "serve"])
    args, rest = parser.parse_known_args()
    if args.command == "serve":
        server_main()
    else:
        asyncio.run(chat())


if __name__ == "__main__":
    main()
