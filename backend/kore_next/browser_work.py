"""Per-conversation Playwright pages. Agent controls address only elements from the last observation."""
import asyncio
import base64
import time
from urllib.parse import urlsplit

from .util import uid

SELECTOR = "a[href],button,input:not([type=hidden]),textarea,select,[role=button],[role=link]"


class BrowserWork:
    def __init__(self, validate):
        self.validate=validate
        self.runtime=None
        self.browser=None
        self.sessions={}
        self.lock=asyncio.Lock()

    async def _ensure_browser(self):
        if self.browser and self.browser.is_connected():return
        from playwright.async_api import async_playwright, Error
        if self.runtime is None:self.runtime=await async_playwright().start()
        self.sessions.clear()
        for channel in ("chrome","msedge",None):
            try:
                self.browser=await self.runtime.chromium.launch(channel=channel,headless=True)
                return
            except Error:
                continue
        raise ValueError("未找到可启动的 Chrome、Edge 或 Playwright Chromium")

    async def _route(self, route):
        try:
            await self.validate(route.request.url)
        except (ValueError,OSError):
            await route.abort()
            return
        await route.continue_()

    async def _session(self, chat, create):
        async with self.lock:
            if chat in self.sessions:
                state=self.sessions[chat]
                if not state["page"].is_closed():
                    state["used"]=time.monotonic()
                    return state
                await state["context"].close()
                self.sessions.pop(chat,None)
            if not create:raise ValueError("请先打开网页")
            await self._ensure_browser()
            for key,state in list(self.sessions.items()):
                if not state["lock"].locked() and time.monotonic()-state["used"]>1800:
                    await state["context"].close()
                    self.sessions.pop(key,None)
            if len(self.sessions)>=8:raise ValueError("已有 8 个浏览器会话，请先关闭不用的页面")
            context=await self.browser.new_context(accept_downloads=False,service_workers="block",viewport={"width":1100,"height":760})
            try:
                await context.route("**/*", self._route)
                await context.route_web_socket("**/*",lambda ws:ws.close())
                page=await context.new_page()
                page.set_default_timeout(8000)
                context.on("page",lambda popup:asyncio.create_task(popup.close()) if popup!=page else None)
            except BaseException:
                await context.close()
                raise
            state={"context":context,"page":page,"refs":{},"used":time.monotonic(),"lock":asyncio.Lock()}
            self.sessions[chat]=state
            return state

    async def inspect(self,state):
        page=state["page"]
        for handle in state["refs"].values():
            await handle.dispose()
        refs={}
        controls=[]
        revision=uid()[:10]
        for handle in (await page.query_selector_all(SELECTOR))[:150]:
            if not await handle.is_visible():
                await handle.dispose()
                continue
            meta=await handle.evaluate("""el=>({type:el.type||el.getAttribute('role')||el.tagName.toLowerCase(),
                label:(el.getAttribute('aria-label')||el.labels?.[0]?.innerText||el.innerText||el.placeholder||el.title||el.name||'').trim().slice(0,120)})""")
            ref=f"{revision}-{len(refs)+1}"
            refs[ref]=handle
            controls.append({"ref":ref,**meta})
        state["refs"]=refs
        return {"url":page.url,"title":await page.title(),"text":(await page.locator("body").inner_text())[:9000],"controls":controls}

    async def act(self,chat,args):
        op=args.get("action")
        if op not in {"open","read","click","fill","select"}:raise ValueError("浏览器操作无效")
        if op=="open":
            url=str(args.get("url") or "")
            await self.validate(url)
        state=await self._session(chat,op=="open")
        async with state["lock"]:
            page=state["page"]
            if op=="open":
                await page.goto(url,wait_until="domcontentloaded",timeout=20000)
            elif op!="read":
                handle=state["refs"].get(args.get("ref"))
                if not handle or not await handle.is_visible():raise ValueError("页面已变化，请重新读取控件")
                if op=="click":
                    href=await handle.get_attribute("href")
                    if href and await handle.get_attribute("target")=="_blank":
                        target=await handle.evaluate("e=>e.href")
                        await self.validate(target)
                        await page.goto(target,wait_until="domcontentloaded",timeout=20000)
                    else:await handle.click()
                else:
                    value=str(args.get("value",""))
                    if len(value)>1500 or await handle.get_attribute("type") in {"password","file"}:raise ValueError("该输入框不支持代理填写")
                    if op=="fill":await handle.fill(value)
                    else:await handle.select_option(label=value)
            return await self.inspect(state)

    async def preview(self,chat):
        if chat not in self.sessions:return {"open":False}
        state=await self._session(chat,False)
        async with state["lock"]:
            page=state["page"]
            image=await page.screenshot(type="jpeg",quality=60,timeout=8000)
            return {"open":True,"url":page.url,"title":await page.title(),"image":base64.b64encode(image).decode()}

    async def close_chat(self,chat):
        async with self.lock:
            state=self.sessions.pop(chat,None)
            if state:
                async with state["lock"]:await state["context"].close()
        return {"open":False}

    async def close(self):
        if self.browser:await self.browser.close()
        if self.runtime:await self.runtime.stop()
        self.sessions.clear()
