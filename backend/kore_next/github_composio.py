"""通过 Composio 托管 OAuth 连接 GitHub，凭证不经过本应用。

[INPUT]: 环境变量 COMPOSIO_API_KEY；GitHub connected_account_id。
[OUTPUT]: 授权链接、连接状态、以及代理 GitHub REST API 的结果。
[POS]: public_research 的优先通道；无密钥或未连接时退回匿名 GitHub API。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import os
from typing import Any

import httpx

COMPOSIO_BASE = "https://api.composio.dev"
TOOLKIT = "github"


class ComposioGithub:
    """Composio 托管的 GitHub OAuth 连接与代理请求。"""

    def __init__(self) -> None:
        self.api_key = os.getenv("COMPOSIO_API_KEY", "").strip()

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> dict[str, str]:
        return {"x-api-key": self.api_key, "Content-Type": "application/json"}

    async def connect_link(self) -> dict[str, str]:
        """生成 GitHub 托管授权链接；用户点击后在 Composio 完成授权。"""
        if not self.available:
            raise ValueError("未配置 COMPOSIO_API_KEY。请在 Host 环境配置，不要把密钥发到聊天。")
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                f"{COMPOSIO_BASE}/api/v3.1/connected_accounts/link",
                headers=self._headers(),
                json={"toolkit_slug": TOOLKIT},
            )
        if r.status_code not in (200, 201):
            raise ValueError(f"Composio 生成授权链接失败 HTTP {r.status_code}：{r.text[:200]}")
        body = r.json()
        redirect = (
            body.get("redirectUrl")
            or body.get("redirect_url")
            or (body.get("data") or {}).get("redirectUrl")
            or (body.get("data") or {}).get("redirect_url")
            or body.get("url")
        )
        if not redirect:
            raise ValueError("Composio 未返回授权链接")
        return {"url": redirect, "toolkit": TOOLKIT}

    async def connections(self) -> list[dict[str, Any]]:
        """列出当前项目下已激活的 GitHub 连接。"""
        if not self.available:
            return []
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get(
                f"{COMPOSIO_BASE}/api/v3.1/connected_accounts",
                headers=self._headers(),
                params={"toolkit_slug": TOOLKIT},
            )
        if r.status_code != 200:
            return []
        items = r.json().get("items") or r.json().get("data") or []
        return [it for it in items if it.get("status") == "ACTIVE"]

    async def first_account_id(self) -> str | None:
        """返回第一个激活的 GitHub connected_account_id。"""
        conns = await self.connections()
        return conns[0].get("id") if conns else None

    async def proxy(self, method: str, path: str, params: dict | None = None, *, account_id: str | None = None) -> dict[str, Any]:
        """通过 Composio 代理一次 GitHub REST API 请求，凭证由服务端注入。"""
        account_id = account_id or await self.first_account_id()
        if not account_id:
            raise ValueError("尚未连接 GitHub。先完成授权链接再读取。")
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                f"{COMPOSIO_BASE}/api/v3.1/tools/execute/proxy",
                headers=self._headers(),
                json={
                    "connected_account_id": account_id,
                    "toolkit": TOOLKIT,
                    "method": method.upper(),
                    "endpoint": path,
                    "parameters": (params or {}),
                },
            )
        if r.status_code != 200:
            raise ValueError(f"Composio 代理 GitHub 失败 HTTP {r.status_code}：{r.text[:200]}")
        body = r.json()
        # Composio proxy 响应结构：data 或 response.data
        data = body.get("data") or (body.get("response") or {}).get("data") or body
        if isinstance(data, dict) and "status" in data and data.get("status") != 200:
            raise ValueError(f"GitHub API 返回 {data.get('status')}：{str(data.get('data'))[:200]}")
        return data
