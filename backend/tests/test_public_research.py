"""公开数据查询契约。

[INPUT]: httpx 模拟响应与测试密钥。
[OUTPUT]: 验证来源、部分成功、权限边界和计费请求参数。
[POS]: 不读取真实账号，不产生第三方费用。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import asyncio
import json
import os
from unittest.mock import patch

import httpx
import pytest

from kore_next.public_research import github_public_profile, social_read, structured_text


def test_structured_page_without_executing_scripts():
    page='<script>unrelated()</script><script type="application/ld+json">{"@graph":[{"headline":"Title","articleBody":"Body"}]}</script>'
    assert structured_text(page)=="Title\nBody"


def test_partial_github_response():
    def handler(req):
        assert req.url.host=="api.github.com" and req.headers["Authorization"]=="Bearer test"
        if req.url.path.endswith("/repos"):
            return httpx.Response(403,headers={"x-ratelimit-remaining":"0"})
        return httpx.Response(200,json={"login":"dev","email":"not for import"})
    client=httpx.AsyncClient(transport=httpx.MockTransport(handler),headers={"Authorization":"Bearer test"})
    with patch.dict(os.environ,BUILDDEV_GITHUB_TOKEN="test"), patch("httpx.AsyncClient",return_value=client) as factory:
        result=asyncio.run(github_public_profile("dev"))
        assert factory.call_args.kwargs["headers"]["Authorization"]=="Bearer test"
    assert result["profile"]["data"]["login"]=="dev" and "email" not in result["profile"]["data"]
    assert result["repos"]["unavailable"] and result["repos"]["rate_limit_remaining"]=="0"


def test_social_search_and_boundaries():
    def handler(req):
        assert req.url.path=="/api/v1/douyin/search/fetch_video_search_v3"
        assert req.method=="POST" and json.loads(req.content)=={"query":"开发工具"}
        return httpx.Response(200,json={"code":200,"data":[{"aweme_id":"123","desc":"demo","email":"hidden"}]})
    client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with patch.dict(os.environ,TIKHUB_API_KEY="test"), patch("httpx.AsyncClient",return_value=client):
        result=asyncio.run(social_read("douyin","search","开发工具"))
        assert result["sample"]==[{"aweme_id":"123","desc":"demo"}]
        with pytest.raises(ValueError):
            asyncio.run(social_read("wechat_mp","detail","https://localhost/"))
        with pytest.raises(ValueError):
            asyncio.run(social_read("unknown","search","query"))
    with patch.dict(os.environ,TIKHUB_API_KEY=""), pytest.raises(ValueError,match="未配置"):
        asyncio.run(social_read("reddit","search","test"))
