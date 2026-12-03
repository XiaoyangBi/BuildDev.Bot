"""在独立解释器中验收内置手记模板。

[INPUT]: 发布器解包的可信源码与配置，空临时目录。
[OUTPUT]: 通过时正常退出；失败时返回非零退出码。
[POS]: 仅供 app_delivery 调用。不接收工作区项目。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import html
import json
import runpy
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient


def check(root):
    import uvicorn

    sys.path.insert(0, str(root))
    config = json.loads((root / "app.json").read_text("utf-8"))
    # 调用下载包的真实启动入口。仅替换端口监听，避免占用用户端口。
    with patch.object(uvicorn, "run") as serve:
        runpy.run_path(str(root / "record_app.py"), run_name="__main__")
    app, = serve.call_args.args
    with TestClient(app, base_url="http://localhost") as client:
        page = client.get("/")
        page.raise_for_status()
        if html.escape(config["title"]) not in page.text or client.get("/entries").status_code != 401:
            raise ValueError("首页或匿名访问检查失败")
        account = {"user": "bundle-check", "password": "local-test-password"}
        client.post("/account/register", json=account).raise_for_status()
        login = client.post("/account/login", json=account)
        login.raise_for_status()
        client.headers["Authorization"] = "Bearer " + login.json()["token"]
        fields = dict.fromkeys(config["fields"], "ok")
        client.post("/entries", json={"text": "check", "fields": fields}).raise_for_status()
        expected = "\n".join(["check", *(f"{key}：ok" for key in fields)])
        if client.get("/entries").json() != [expected]:
            raise ValueError("SQLite 保存后回读不一致")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
