"""在临时 Host 中验收聊天页面。

[INPUT]: 桌面构建产物、Chrome 与可选 Playwright。
[OUTPUT]: 验证空会话复用、显式转交、删除后摘录留存和主对话保护。
[POS]: 只写临时数据库；不向模型发送消息。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import os
import json
import re
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest


pytestmark = pytest.mark.skipif(not os.getenv("BUILDDEV_BROWSER_QA"), reason="requires Chrome, Playwright and built desktop")


@pytest.fixture
def workspace_url(tmp_path, request):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    root=f"http://127.0.0.1:{port}"
    env=dict(os.environ,KORENEXT_API_KEY="",PYTHON_DOTENV_DISABLED="1",KORENEXT_ALLOWED_ORIGINS=root,KORENEXT_DATA_DIR=str(tmp_path/"data"),
             KORENEXT_WORKSPACE_DIR=str(tmp_path/"work"),KORENEXT_USER_SKILLS_DIR=str(tmp_path/"skills"),
             KORENEXT_WEB_DIR=str(Path(__file__).resolve().parents[2]/"desktop"/"dist"))
    if "stream_model" in request.fixturenames:
        endpoint,release=request.getfixturevalue("stream_model")
        env.update(KORENEXT_API_KEY="fixture-only",KORENEXT_BASE_URL=endpoint,KORENEXT_PROVIDER="openai",KORENEXT_MODEL="test-chat")
    command=["-m","kore_next.server"]
    if request.node.name=="test_log_to_reviewed_report":
        command=["-c", """import json
from kore_next import server
from kore_next.agent import ModelClient, ModelReply
async def reply(self, messages, *args, **kwargs):
    last = messages[-1]
    def tool(name, arguments):
        return ModelReply(None, None, [dict(id='call-'+name, name=name, arguments=arguments)], {})
    text = str(last.get('content',''))
    if last.get('role')=='user' and 'Attached workspace files (quoted metadata): ' in text:
        files=json.loads(text.split('Attached workspace files (quoted metadata): ')[-1])
        return tool('read_file', {'path':files[0]['path']})
    if last.get('role')=='tool' and last.get('name')=='read_file':
        return ModelReply('The expected and actual timestamps differ by eight hours.',None,[],{})
    if last.get('role')=='user' and text=='Write the test report':
        return tool('write_file',dict(path='reports/tests.md',content='Observed difference: eight hours.'))
    if last.get('name')=='write_file':
        return tool('tool_catalog',dict(query='publish_file'))
    if last.get('name')=='tool_catalog':
        return tool('publish_file',dict(path='reports/tests.md',title='Test report'))
    return ModelReply('Done.',None,[],{})
ModelClient.complete=reply
server.main()
"""]
    if request.node.name=="test_cold_profile_progress_action_and_reading":
        env["PORTFOLIO_FIXTURE_GATE"]=str(tmp_path/"website-ready")
        command=["-c", """import asyncio, os
from pathlib import Path
from kore_next import application, server
async def read_profile(url):
    if url == "https://github.com/octocat":
        return "GitHub 公开资料：公开仓库包括 agent-benchmark。agent-benchmark 的仓库说明：Agent evaluation."
    if url == "https://example.org/me":
        while not Path(os.environ["PORTFOLIO_FIXTURE_GATE"]).exists():
            await asyncio.sleep(.05)
        return "Independent product designer"
    raise ValueError("Unknown fixture URL")
application.read_profile_source=read_profile
server.main()
"""]
    proc=subprocess.Popen([sys.executable,*command,"--port",str(port)],env=env)
    try:
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            try:
                httpx.get(root+"/health",timeout=1,trust_env=False).raise_for_status()
                break
            except httpx.TransportError:
                if proc.poll() is not None:
                    raise
        yield root
    finally:
        proc.terminate()
        proc.wait(12)


@pytest.fixture
def stream_model():
    from threading import Event,Thread
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    release=Event()
    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            req=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.send_header("Content-Type","text/event-stream" if req.get("stream") else "application/json")
            self.end_headers()
            if not req.get("stream"):
                self.wfile.write(json.dumps({"choices":[{"message":{"role":"assistant","content":"{}"}}]}).encode())
                return
            def emit(content):
                frame={"choices":[{"index":0,"delta":{"content":content}}]}
                self.wfile.write(("data: "+json.dumps(frame)+"\n\n").encode());self.wfile.flush()
            emit("首段已经可读。\n\n"+"\n\n".join("记录 "+str(i) for i in range(45)))
            release.wait(15)
            emit("\n\n第二段已到。")
            self.wfile.write(b"data: [DONE]\n\n");self.wfile.flush()
    server=ThreadingHTTPServer(("127.0.0.1",0),Model)
    thread=Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:yield f"http://127.0.0.1:{server.server_port}/v1",release
    finally:
        release.set();server.shutdown();server.server_close()


def test_stream_keeps_reader_position_and_unsent_draft(stream_model,workspace_url):
    from playwright.sync_api import sync_playwright,expect
    with sync_playwright() as pw,pw.chromium.launch(channel="chrome") as browser:
        page=browser.new_page(viewport={"width":1280,"height":760})
        page.goto(workspace_url)
        box=page.get_by_role("textbox",name="消息内容")
        box.fill("请展示阅读体验");box.press("Enter")
        expect(page.locator(".message.user .message-reaction")).to_be_visible()
        expect(page.locator(".chat-receipt")).to_have_text("收到，我看看。")
        expect(page.get_by_text("首段已经可读。",exact=True)).to_be_visible(timeout=10000)
        box.fill("我还在构思下一句")
        feed=page.locator(".messages")
        feed.evaluate("e=>e.scrollTo(0,0)")
        page.get_by_role("button",name="回到最新消息 ↓").wait_for()
        stream_model[1].set()
        expect(page.get_by_text("第二段已到。",exact=True)).to_have_count(1)
        expect(box).to_have_value("我还在构思下一句")
        assert feed.evaluate("e=>e.scrollTop")<70
        page.get_by_role("button",name="回到最新消息 ↓").click()
        expect(page.get_by_role("button",name="回到最新消息 ↓")).to_have_count(0)
        expect(page.get_by_text("第二段已到。",exact=True)).to_have_count(1)
        replies=page.locator(".messages > .reply-options button")
        expect(replies).to_have_count(3)
        drafts=[]
        for button in replies.all():
            button.click()
            expect(box).to_be_focused()
            draft=box.input_value()
            assert draft.startswith("我还在构思下一句\n")
            drafts.append(draft)
        assert len(set(drafts))==3
        expect(page.locator(".messages .user")).to_have_count(1)
        send = page.get_by_role("button",name="发送",exact=True)
        expect(send).to_be_enabled()
        send.click()
        expect(page.locator(".message.user")).to_have_count(2)
        expect(page.locator(".message.user").last).to_contain_text(drafts[-1].split("\n")[-1])


def test_first_meeting_photo_shortcut_and_discover(tmp_path, workspace_url):
    import base64
    from playwright.sync_api import expect,sync_playwright
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page=browser.new_page(viewport={"width":1360,"height":900})
        page.goto(workspace_url)
        expect(page.get_by_role("heading",name="从一份测试日志开始")).to_be_visible()
        page.get_by_text("设置称呼",exact=True).click()
        page.get_by_label("我叫",exact=True).fill("小林")
        page.get_by_label("我叫你",exact=True).fill("阿树")
        page.get_by_role("button",name="就这么叫").click()
        expect(page.get_by_text("你好，小林。我是阿树。")).to_be_visible()
        page.reload()
        expect(page.get_by_text("你好，小林。我是阿树。")).to_be_visible()
        page.keyboard.press("Control+Alt+n")
        expect(page.get_by_text("这个 Side chat 想先做什么？")).to_be_visible()
        png=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a+9sAAAAASUVORK5CYII=")
        page.locator("input[type=file]").set_input_files({"name":"示意图.png","mimeType":"image/png","buffer":png})
        page.get_by_role("button",name="发送",exact=True).click()
        page.get_by_role("button",name="预览 示意图.png").click()
        expect(page.get_by_role("dialog")).to_be_visible()
        expect(page.get_by_role("dialog").get_by_role("img",name="示意图.png")).to_be_visible()
        assert page.get_by_role("dialog").get_by_role("img",name="示意图.png").evaluate("img => img.complete && img.naturalWidth === 1")
        page.keyboard.press("Escape")
        expect(page.get_by_role("button",name="对照附件")).to_be_visible()
        with sqlite3.connect(next((tmp_path/"data").glob("*.db"))) as db:
            cid=db.execute("SELECT id FROM conversations WHERE id!='builddev-project-hub'").fetchone()[0]
            mid=db.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(?,'assistant','验收周报','2026-12-02')",(cid,)).lastrowid
            db.execute("INSERT INTO session_deliveries VALUES(?,?,?,?,?)",("accept-weekly",cid,mid,json.dumps({"kind":"weekly","version":1,"data":{"name":"本周作品集进展"}}),"验收周报"))
        page.get_by_role("button",name="发现",exact=True).click()
        page.get_by_role("button",name="本周作品集进展",exact=False).click()
        page.get_by_role("button",name="回到原对话").click()
        expect(page.locator("#chat-message-"+str(mid))).to_be_focused()
        page.get_by_role("button",name="发现",exact=True).click()
        expect(page.locator(".discover-card i")).to_have_count(0)


def test_discover_carousel_news_questions_and_feedback(tmp_path,workspace_url):
    from playwright.sync_api import expect,sync_playwright
    from kore_next.discover_news import FEEDS,article,stable
    from kore_next.session_work import MAIN_SESSION
    with sqlite3.connect(next((tmp_path/"data").glob("*.db"))) as db:
        for n in range(8):
            mid=db.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(?,'assistant',?,'2026-12-01')",
                           (MAIN_SESSION,f"横排验收 {n}")).lastrowid
            db.execute("INSERT INTO session_deliveries VALUES(?,?,?,?,?)",(f"fixture-{n}",MAIN_SESSION,mid,
                       json.dumps({"kind":"weekly","data":{"name":f"周报 {n}"}}),"周报"))
        for source,link in FEEDS.items():
            fixture=article(source,source+" fixture","https://example.com/"+stable(source),"2026-12-01","Evidence for this article.")
            db.execute("INSERT INTO kv VALUES(?,?)",("news/cache/"+stable(source+link),
                       json.dumps({"items":[fixture],"retry_at":"2999-01-01"})))
    with sync_playwright() as pw,pw.chromium.launch(channel="chrome") as browser:
        page=browser.new_page(viewport={"width":1080,"height":850},reduced_motion="reduce")
        page.goto(workspace_url)
        page.get_by_role("button",name="发现",exact=True).click()
        rail=page.get_by_role("region",name="横排建议")
        page.get_by_role("button",name="下一张建议").click()
        expect(page.get_by_role("button",name="上一张建议")).to_be_enabled()
        page.get_by_role("button",name="上一张建议").click()
        expect(page.get_by_role("button",name="上一张建议")).to_be_disabled()
        rail.hover()
        page.mouse.wheel(450,0)
        page.wait_for_function("document.querySelector('.suggestion-rail').scrollLeft>20")
        tile=page.locator(".news-item").filter(has_text="GitHub Changelog fixture")
        tile.get_by_role("button",name="就此问 BuildDev.Bot").click()
        expect(page.get_by_role("heading",name="GitHub Changelog fixture")).to_be_visible()
        expect(page.get_by_text("Evidence for this article.",exact=False).last).to_be_visible()
        expect(page.get_by_role("textbox",name="消息内容")).to_be_focused()
        page.get_by_role("button",name="发现",exact=True).click()
        tile.get_by_role("button",name="少推荐此类内容").click()
        expect(tile).to_have_count(0)
        page.get_by_role("button",name="设置",exact=True).click()
        page.get_by_role("button",name="发现",exact=True).click()
        expect(page.get_by_role("heading",name="News",exact=True)).to_be_visible()
        expect(tile).to_have_count(0)
        page.get_by_role("button",name="推荐应用",exact=True).click()
        expect(page.get_by_role("heading",name="求职进度表")).to_be_visible()
        page.screenshot(path=str(tmp_path/"discover-news.png"))
        page.locator(".news-item").filter(has_text="求职进度表").get_by_role("button",name="使用这个应用").click()
        page.get_by_label("职位",exact=True).fill("设计工程师")
        page.get_by_label("进展或笔记").fill("周五面试")
        page.get_by_role("button",name="添加记录").click()
        expect(page.locator(".tracking-row").filter(has_text="设计工程师")).to_be_visible()
        page.get_by_role("button",name="发现",exact=True).click()
        page.get_by_role("button",name="我的应用",exact=True).click()
        expect(page.locator(".news-item").filter(has_text="更新记录：设计工程师")).to_be_visible()


def test_web_theme_and_focus_across_workspace(tmp_path, workspace_url):
    from playwright.sync_api import expect,sync_playwright
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page=browser.new_page(viewport={"width":1280,"height":860},color_scheme="light")
        page.goto(workspace_url)
        page.get_by_role("button",name="切换明暗主题").click()
        expect(page.locator("html")).to_have_attribute("data-theme","dark")
        page.get_by_role("button",name="专注",exact=True).click()
        expect(page.locator(".conversation-list")).to_be_hidden()
        page.get_by_role("textbox",name="消息内容").fill("稍后接着写")
        for name in ("发现","应用","工作台","设置","对话"):
            page.get_by_role("button",name=name,exact=True).click()
            expect(page.locator("html")).to_have_attribute("data-theme","dark")
            assert page.locator("body").evaluate("e=>getComputedStyle(e).backgroundColor")=="rgb(25, 28, 27)"
            assert page.locator("body").evaluate("e=>getComputedStyle(e).color")=="rgb(238, 241, 247)"
            if name=="发现":
                expect(page.locator(".discover-empty")).to_be_visible()
                assert page.locator(".discover-empty").evaluate("e=>getComputedStyle(e).backgroundColor")=="rgb(32, 36, 33)"
                page.screenshot(path=str(tmp_path/"discover-dark.png"))
        expect(page.get_by_role("textbox",name="消息内容")).to_have_value("稍后接着写")
        page.reload()
        expect(page.get_by_role("button",name="退出专注")).to_be_visible()
        expect(page.get_by_role("textbox",name="消息内容")).to_have_value("稍后接着写")
        page.get_by_role("button",name="退出专注").click()
        expect(page.locator(".conversation-list")).to_be_visible()
        page.screenshot(path=str(tmp_path/"chat-dark.png"))
        page.get_by_role("button",name="切换明暗主题").click()
        expect(page.locator("html")).to_have_attribute("data-theme","light")


def test_log_to_reviewed_report(tmp_path, workspace_url):
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page(viewport={"width":1360,"height":900})
        page.add_init_script("localStorage.setItem('builddev:language','en')")
        page.goto(workspace_url)
        rail = page.get_by_role("complementary", name="Chat activity")
        expect(rail).to_have_count(0)
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button",name="Choose test log",exact=True).click()
        chooser.value.set_files({"name":"test.log","mimeType":"text/plain","buffer":b"Expected 00:00 +0800\nActual 00:00 UTC"})
        box = page.get_by_role("textbox",name="Message",exact=True)
        expect(box).to_have_value(re.compile("Explain one failing test"))
        expect(page.locator(".message.user")).to_have_count(0)
        box.press("Enter")
        evidence = page.locator(".answer-evidence")
        evidence.locator("summary").click()
        expect(evidence).to_contain_text("test.log")
        expect(evidence.locator("pre")).to_contain_text("Actual 00:00 UTC")
        expect(rail).to_have_count(0)
        box.fill("Write the test report")
        box.press("Enter")
        review = page.locator(".inline-approval")
        expect(rail.locator(".inline-approval")).to_contain_text("reports/tests.md")
        status=page.locator(".progress-trigger")
        assert status.bounding_box()["height"]<=32
        rail.get_by_role("button",name="Close activity").click()
        expect(page.locator(".workspace .inline-approval")).to_be_visible()
        assert review.bounding_box()["height"]<=72
        status.click()
        expect(rail.locator(".inline-approval")).to_be_visible()
        expect(page.locator(".conversation-row.selected small")).to_contain_text("Review")
        review.get_by_text("Inspect action details").click()
        expect(review.locator("pre")).to_have_text("Observed difference: eight hours.")
        page.set_viewport_size({"width":740,"height":800})
        expect(rail).to_have_count(0)
        expect(review).to_be_visible()
        review.get_by_role("button",name="Allow",exact=True).click()
        page.set_viewport_size({"width":1360,"height":900})
        expect(page.locator(".conversation-row.selected small")).to_contain_text("Delivered · Test report")
        page.get_by_role("button",name="Preview tests.md").click()
        expect(page.get_by_role("dialog").locator("pre")).to_have_text("Observed difference: eight hours.")
        page.keyboard.press("Escape")
        page.get_by_role("button",name="Toggle activity").click()
        rail.get_by_role("button",name="Pin activity").click()
        page.reload()
        expect(rail.get_by_role("button",name="Pin activity")).to_have_attribute("aria-pressed","true")
        rail.get_by_role("button",name="Pin activity").click()
        expect(rail).to_have_count(0)
        assert (tmp_path/"work"/"reports"/"tests.md").is_file()


def test_live_miniapp_from_brief_and_library(tmp_path, workspace_url):
    from zipfile import ZipFile
    from playwright.sync_api import expect, sync_playwright
    aid="a"*32
    data=tmp_path/"data"
    bundle=data/"artifacts"/aid/"product-demo.zip"
    bundle.parent.mkdir(parents=True)
    with ZipFile(bundle,"w") as z:
        z.writestr("index.html",'''<!doctype html><link href="./style.css" rel="stylesheet"><button>Count</button><output></output><script defer src="./app.js"></script>''')
        z.writestr("style.css","button{color:rgb(12, 34, 56)}")
        z.writestr("app.js",'''const output=document.querySelector('output'); output.textContent=localStorage.getItem('count')||'0';
          document.querySelector('button').onclick=()=>{output.textContent=Number(output.textContent)+1;localStorage.setItem('count',output.textContent)}''')
    chat="builddev-project-hub"
    stamp="2026-01-01T09:00:00Z"
    with sqlite3.connect(next(data.glob("*.db"))) as db:
        db.execute("INSERT INTO runs(id,conversation_id,status,user_message,created_at,updated_at) VALUES(?,?,'completed','demo',?,?)",("demo-run",chat,stamp,stamp))
        artifact=dict(id=aid,kind="file",filename=bundle.name,title="Counter",version=1,project_key="counter",conversation_id=chat,
                      run_id="demo-run",storage_path=str(bundle),size_bytes=bundle.stat().st_size,created_at=stamp)
        db.execute("INSERT INTO artifacts VALUES(?,?,?)",(aid,json.dumps(artifact),stamp))
    db.close()
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page=browser.new_page(viewport={"width":1360,"height":850})
        page.add_init_script("localStorage.setItem('builddev:language','en')")
        page.goto(workspace_url)
        brief=page.get_by_role("region",name="Project briefing")
        expect(brief.get_by_role("button",name="Open app")).to_be_visible()
        brief.get_by_role("button",name="Open app").click()
        frame=page.frame_locator("dialog[open] iframe")
        count=frame.get_by_role("button",name="Count")
        expect(count).to_have_css("color","rgb(12, 34, 56)")
        count.click()
        expect(frame.locator("output")).to_have_text("1")
        page.get_by_role("button",name="Close app").click()
        expect(brief.get_by_role("button",name="Mark as seen")).to_be_visible()
        page.get_by_role("button",name="Apps & artifacts",exact=True).click()
        page.get_by_role("button",name="Open app",exact=True).click()
        expect(frame.locator("output")).to_have_text("1")
        page.get_by_role("button",name="Back to chat").click()
        expect(brief).to_be_visible()
        brief.get_by_role("button",name="Mark as seen").click()
        expect(brief).to_contain_text("No decisions or unread deliveries.")
        brief.get_by_role("button",name="Open app library").click()
        expect(page.get_by_role("button",name="Open app",exact=True)).to_be_visible()


def test_resizing_both_chat_panes(workspace_url):
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page=browser.new_page(viewport={"width":1440,"height":900})
        page.goto(workspace_url)
        page.get_by_role("button",name="切换任务栏").click()
        for side,dx in [("调整会话侧栏宽度",78),("调整任务栏宽度",-75)]:
            divider=page.get_by_role("separator",name=side)
            start=round(float(divider.get_attribute("aria-valuenow")))
            rect=divider.bounding_box()
            x,y=rect["x"]+rect["width"]/2,rect["y"]+120
            page.mouse.move(x,y)
            page.mouse.down()
            page.mouse.move(x+dx,y,steps=4)
            page.mouse.up()
            expect(divider).to_have_attribute("aria-valuenow",str(start+abs(dx)))
        page.reload()
        expect(page.get_by_role("separator",name="调整会话侧栏宽度")).to_have_attribute("aria-valuenow","294")
        page.get_by_role("button",name="切换任务栏").click()
        grip=page.get_by_role("separator",name="调整任务栏宽度")
        grip.press("ArrowRight")
        expect(grip).to_have_attribute("aria-valuenow",str(start+abs(dx)-16))


def test_paste_image_and_file_with_message(workspace_url):
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page()
        page.goto(workspace_url)
        box = page.get_by_role("textbox",name="消息内容")
        box.fill("看看这张图和日志")
        box.evaluate("""el => {
          const c = document.createElement('canvas');
          return new Promise(resolve => c.toBlob(blob => {
            const transfer = new DataTransfer();
            transfer.items.add(new File([blob],'截屏.png',{type:'image/png'}));
            transfer.items.add(new File(['actual != expected'],'test.log',{type:'text/plain'}));
            el.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData:transfer}));
            resolve();
          }));
        }""")
        expect(box).to_have_value("看看这张图和日志")
        expect(page.locator(".file-chips img")).to_be_visible()
        expect(page.get_by_role("button",name="移除附件 test.log")).to_be_visible()
        box.press("Enter")
        expect(page.locator(".file-chips")).to_have_count(0)
        turn = page.locator(".chat-turn").filter(has_text="看看这张图和日志")
        expect(turn.get_by_role("button",name="预览 截屏.png")).to_be_visible()
        turn.get_by_role("button",name="预览 test.log").click()
        expect(page.get_by_role("dialog").locator("pre")).to_have_text("actual != expected")
        page.keyboard.press("Escape")
        page.reload()
        expect(turn.get_by_role("button",name="预览 截屏.png")).to_be_visible()


def test_native_file_paste_shortcut(workspace_url):
    """A file manager may deliver the keyboard gesture without a DOM paste event."""
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page()
        page.goto(workspace_url)
        box = page.get_by_role("textbox",name="消息内容")
        box.fill("保留已有草稿")
        box.evaluate("""el => {
          window.koreNext = {
            pasteAttachments: async () => [{name:'文件夹里的日志.log', bytes:new TextEncoder().encode('fixture log')}]
          };
          // Suppress Chrome's operating-system paste so this test never reads the user's clipboard.
          el.addEventListener('keydown', event => {
            if (event.ctrlKey && event.key.toLowerCase()==='v') event.preventDefault();
          });
        }""")
        box.press("Control+v")
        chip = page.get_by_role("button",name="移除附件 文件夹里的日志.log")
        expect(chip).to_be_visible()
        expect(box).to_have_value("保留已有草稿")
        chip.click()
        expect(chip).to_have_count(0)
        # A text paste must keep the browser's normal insertion behavior.
        assert box.evaluate("""el => {
          const text=new DataTransfer();
          text.setData('text/plain','just text');
          return el.dispatchEvent(new ClipboardEvent('paste',{clipboardData:text,cancelable:true,bubbles:true}));
        }""")
        expect(page.locator(".file-chips")).to_have_count(0)


def test_chat_lifecycle(tmp_path, workspace_url):
    from playwright.sync_api import expect, sync_playwright
    root = workspace_url
    with sync_playwright() as pw:
        with pw.chromium.launch(channel="chrome") as browser:
            page=browser.new_page(viewport={"width":1360,"height":900})
            page.add_init_script("localStorage.setItem('builddev:language','en')")
            page.goto(root)
            rows=page.locator(".conversation-row")
            expect(rows).to_have_count(1)
            page.get_by_role("button",name="Project briefing",exact=True).click()
            expect(page.get_by_text("No decisions or unread deliveries.",exact=True)).to_be_visible()
            new=page.get_by_role("button",name="New chat",exact=True)
            composer = page.get_by_role("textbox",name="Message",exact=True)
            composer.fill("draft for project hub")
            new.click()
            expect(rows).to_have_count(2)
            expect(composer).to_have_value("")
            composer.fill("draft for side chat")
            page.get_by_role("button",name="Memory",exact=True).click()
            page.get_by_role("button",name="Chat",exact=True).click()
            expect(composer).to_have_value("draft for side chat")
            rows.filter(has_text="项目主对话").locator("button").first.click()
            expect(composer).to_have_value("draft for project hub")
            composer.fill("")
            new.click()
            expect(page.get_by_text("Your latest chat is empty.",exact=False)).to_be_visible()
            expect(rows).to_have_count(2)
            page.keyboard.press("Control+k")
            page.get_by_role("option").filter(has_text="New chat").click()
            expect(page.get_by_text("Send your first message there.",exact=False)).to_be_visible()
            expect(rows).to_have_count(2)
            delete=page.get_by_role("button",name="Delete chat",exact=True)
            with sqlite3.connect(next((tmp_path/"data").glob("*.db"))) as db:
                side=db.execute("SELECT id FROM conversations WHERE id!='builddev-project-hub'").fetchone()[0]
                db.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(?,'user','handoff sample','now')",(side,))
            page.reload()
            rows.filter(has_not_text="项目主对话").first.locator("button").first.click()
            page.get_by_role("button",name="Share to project hub").click()
            page.get_by_role("button",name="Shared · Open project hub").click()
            expect(page.get_by_text("Shared from a side chat")).to_be_visible()
            page.get_by_role("button",name="View source chat").click()
            delete.click()
            dialog=page.get_by_role("alertdialog")
            dialog.get_by_role("button",name="Back").click()
            expect(rows).to_have_count(2)
            delete.click()
            dialog.get_by_role("button",name="Delete chat").click()
            expect(rows).to_have_count(1)
            delete.click()
            expect(page.get_by_text("The project hub receives",exact=False)).to_be_visible()
            page.reload()
            expect(rows).to_have_count(1)
            expect(page.get_by_text("Shared from a side chat")).to_be_visible()
            expect(page.get_by_role("button",name="View source chat")).to_have_count(0)
            with sqlite3.connect(next((tmp_path/"data").glob("*.db"))) as db:
                plan = dict(id="browser-plan", title="Review saved plan", goal="Review tests", status="pending",
                            owner_conversation_id="builddev-project-hub", steps=[], updated_at="2026-01-01")
                db.execute("INSERT INTO tasks VALUES(?,?,?)", (plan["id"], json.dumps(plan), plan["updated_at"]))
            page.reload()
            expect(page.get_by_role("button",name="Approve and start")).to_be_visible()
            page.get_by_role("button",name="Memory",exact=True).click()
            page.get_by_role("button",name="Chat",exact=True).click()
            page.get_by_role("button",name="Reject plan").click()
            expect(page.get_by_role("button",name="Approve and start")).to_have_count(0)
            composer.fill("Remember: Run typecheck before committing.")
            page.get_by_role("button",name="Review convention").click()
            page.get_by_role("button",name="Confirm and remember").click()
            expect(page.locator(".convention-receipt")).to_contain_text("Remembered")
            page.get_by_role("button",name="Workspace",exact=True).click()
            page.get_by_role("button",name="New automation",exact=True).click()
            page.get_by_label("Run at").fill("2099-01-15T09:00")
            page.get_by_label("IANA time zone",exact=False).fill("UTC")
            expect(page.get_by_role("status").filter(has_text="Scheduled for")).to_contain_text("09:00 UTC")
            page.get_by_role("button",name="Cancel",exact=True).click()
            page.get_by_role("button",name="Chat",exact=True).click()
            # 阻住发送回执，先推送助手片段，验证真实页面没有丢掉本轮提问。
            steer_requests, question_answers, pending_questions, sockets = [], [], [], []
            def intercept(ws):
                server=ws.connect_to_server()
                sockets.append(ws)
                def outgoing(raw):
                    msg=json.loads(raw)
                    if msg.get("method") == "question.list":
                        ws.send(json.dumps({"jsonrpc":"2.0","id":msg["id"],"result":{"questions":pending_questions}}))
                        return
                    if msg.get("method") == "question.answer":
                        question_answers.append(msg["params"])
                        q = pending_questions.pop()
                        ws.send(json.dumps({"jsonrpc":"2.0","id":msg["id"],"result":{"status":"answered"}}))
                        ws.send(json.dumps({"jsonrpc":"2.0","method":"question.resolved","params":q}))
                        return
                    if msg.get("method") == "run.steer":
                        steer_requests.append(msg["params"])
                        ws.send(json.dumps({"jsonrpc":"2.0","id":msg["id"],"result":{"status":"pending"}}))
                        return
                    if msg.get("method")!="conversation.send":
                        server.send(raw)
                        return
                    for kind in ("agent_started","assistant_delta"):
                        ws.send(json.dumps({"jsonrpc":"2.0","method":"agent.event","params":{
                            "type":kind,"conversation_id":msg["params"]["conversation_id"],
                            "run_id":"qa-run","delta":"streaming sample"}}))
                ws.on_message(outgoing)
            page.route_web_socket("**/rpc",intercept)
            page.reload()
            page.get_by_text("Import a public developer profile",exact=True).click()
            page.get_by_label("GitHub",exact=True).fill("octocat")
            page.get_by_role("button",name="Read public profiles").click()
            expect(page.locator(".message.user").filter(has_text="https://github.com/octocat")).to_have_count(1)
            expect(page.locator(".live-message")).to_contain_text("streaming sample")
            expect(page.get_by_role("textbox",name="Message",exact=True)).to_have_value("")
            expect(page.get_by_role("complementary",name="Chat activity")).to_have_count(0)
            expect(page.get_by_role("button",name="Interrupt",exact=True)).to_be_visible()
            composer.fill("Just explain the second failure")
            composer.press("Enter")
            expect(composer).to_have_value("")
            assert [(r["run_id"], r["content"]) for r in steer_requests] == [("qa-run","Just explain the second failure")]
            composer.fill("unrelated unsent draft")
            page.get_by_role("button",name="Memory",exact=True).click()
            chat = steer_requests[0]["conversation_id"]
            q = dict(id="q-timezone",run_id="qa-run",conversation_id=chat,question="Which time zone should the report use?")
            ws = sockets[-1]
            ws.send(json.dumps({"jsonrpc":"2.0","method":"agent.event","params":{"type":"agent_failed","run_id":"unrelated","conversation_id":chat}}))
            pending_questions.append(q)
            ws.send(json.dumps({"jsonrpc":"2.0","method":"question.required","params":q}))
            notice = page.locator(".attention-notice")
            expect(notice).to_contain_text(q["question"])
            expect(page.locator(".toast-text").filter(has_text="Task failed")).to_have_count(0)
            notice.get_by_role("button",name="Open",exact=True).click()
            expect(page.locator(".decision-prompt")).to_contain_text(q["question"])
            expect(composer).to_have_value("")
            page.get_by_role("radio",name="Plan",exact=True).click()
            expect(page.get_by_role("radio",name="Plan",exact=True)).to_be_checked()
            composer.fill("Asia/Shanghai")
            composer.press("Enter")
            expect(page.locator(".decision-prompt")).to_have_count(0)
            expect(composer).to_have_value("unrelated unsent draft")
            assert question_answers == [dict(id=q["id"],conversation_id=chat,answer="Asia/Shanghai",mode="plan")]
            page.set_viewport_size({"width":740,"height":800})
            expect(page.get_by_role("complementary",name="Chat activity")).to_have_count(0)
            page.get_by_role("button",name="Toggle activity").click()
            expect(page.get_by_role("complementary",name="Chat activity")).to_be_visible()
            page.get_by_role("button",name="Close activity").click()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.set_viewport_size({"width":1360,"height":900})
            page.get_by_role("button",name="Memory",exact=True).click()
            # Deliver while the hub is offscreen. Keep a second older item unread.
            hub = "builddev-project-hub"
            with sqlite3.connect(next((tmp_path/"data").glob("*.db"))) as db:
                for cid,stamp in (("new-build","2099-01-01T12:00:00Z"),("old-build","2020-01-01T12:00:00Z")):
                    title = cid.replace("-"," ").title()
                    db.execute("INSERT INTO conversations VALUES(?,?,?,?)",(cid,title,stamp,stamp))
                    goal = dict(id=cid,parent_id=hub,session_id=cid,title=title,instruction="Build",revision=2,status="completed",history=[])
                    db.execute("INSERT INTO project_goals VALUES(?,?,?,?)",(cid,hub,cid,json.dumps(goal)))
                    message_id = db.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(?,?,?,?)",
                                            (hub,"assistant",title+" is ready",stamp)).lastrowid
                    ctx = {"kind":"result","data":{"session_id":cid,"goal_id":cid}}
                    db.execute("INSERT INTO session_deliveries VALUES(?,?,?,?,?)",(cid,hub,message_id,json.dumps(ctx),title))
                plan.update(id="brief-plan",title="Review release plan",status="pending",owner_conversation_id="new-build")
                db.execute("INSERT INTO tasks VALUES(?,?,?)",(plan["id"],json.dumps(plan),"today"))
            page.get_by_role("button",name="Chat",exact=True).click()
            brief = page.get_by_role("region",name="Project briefing")
            toggle = brief.locator(".brief-toggle")
            if toggle.get_attribute("aria-expanded") == "false":
                toggle.click()
            recent = brief.locator(".brief-group").filter(has=page.get_by_role("heading",name="Delivered since you left"))
            older = brief.locator(".brief-group").filter(has=page.get_by_role("heading",name="Earlier unread deliveries"))
            expect(recent).to_contain_text("New Build is ready")
            expect(older).to_contain_text("Old Build is ready")
            expect(brief).to_contain_text("Review release plan")
            recent.get_by_role("button",name="Read result").click()
            expect(page.locator(".chat-turn:focus")).to_contain_text("New Build is ready")
            toggle.click()
            recent.get_by_role("button",name="Mark as seen").click()
            expect(recent).to_have_count(0)
            expect(older).to_contain_text("Old Build is ready")
            brief.get_by_role("button",name="Review plan").click()
            expect(page.locator(".plan-decision:focus")).to_contain_text("Review release plan")
            page.get_by_role("button",name="Reject plan").click()
            rows.filter(has_text="项目主对话").locator("button").first.click()
            page.reload()
            if toggle.get_attribute("aria-expanded") == "false":
                toggle.click()
            expect(brief).to_contain_text("Old Build is ready")
            expect(brief.get_by_text("New Build is ready")).to_have_count(0)
            expect(brief.get_by_role("button",name="Review plan")).to_have_count(0)
            brief.get_by_role("button",name="Open original task").click()
            expect(page.get_by_role("heading",name="Old Build",exact=True)).to_be_visible()



def test_cold_profile_progress_action_and_reading(workspace_url,tmp_path):
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page=browser.new_page()
        page.add_init_script("localStorage.setItem('builddev:language','en')")
        page.goto(workspace_url)
        page.get_by_text("Import a public developer profile",exact=True).click()
        page.get_by_label("GitHub",exact=True).fill("octocat")
        page.get_by_label("Other public profile (optional)").fill("https://example.org/me")
        page.get_by_role("button",name="Read public profiles").click()
        brief=page.get_by_role("region",name="From your public profiles")
        action=brief.get_by_role("button",name="Draft a reproducible evaluation for agent-benchmark")
        expect(action).to_be_visible()
        expect(brief).to_contain_text("Reading example.org")
        expect(brief.get_by_role("link",name="Demystifying evals for AI agents")).to_be_visible()
        action.click()
        expect(page.get_by_role("textbox",name="Message",exact=True)).to_have_value(re.compile(".*github.com/octocat/agent-benchmark.*"))
        expect(page.locator(".message.user")).to_have_count(1)
        (tmp_path/"website-ready").touch()
        expect(brief).to_contain_text("Independent product designer")
        page.reload()
        expect(page.get_by_role("region",name="From your public profiles")).to_contain_text("Independent product designer")


def test_onboarding_profile_and_model_setup_without_key(workspace_url):
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page()
        page.add_init_script("localStorage.setItem('builddev:language','en')")
        page.goto(workspace_url)
        page.get_by_text("Import a public developer profile",exact=True).click()
        page.get_by_label("GitHub", exact=True).fill("https://github.com/octocat/")
        page.get_by_label("Other public profile (optional)").fill("https://example.org/portfolio/")
        page.get_by_role("button", name="Read public profiles").click()
        link = page.get_by_role("link", name="Configure model", exact=True)
        expect(link).to_be_visible()
        editor = page.get_by_role("textbox", name="Message", exact=True)
        editor.fill("Continue here")
        link.click()
        expect(page.get_by_label("API Key", exact=True)).to_be_focused()
        expect(page.get_by_role("heading", name="Model providers")).to_be_in_viewport()
        page.go_back()
        expect(editor).to_have_value("Continue here")
        page.get_by_role("button", name="Memory", exact=True).click()
        for url in ("https://github.com/octocat", "https://example.org/portfolio/"):
            expect(page.get_by_role("link", name=url, exact=True)).to_have_attribute("href", url)
        page.goto(workspace_url + "/#memory/profile")
        expect(page.get_by_role("link", name="https://github.com/octocat", exact=True)).to_be_visible()
        page.get_by_role("button", name="Chat", exact=True).click()
        page.keyboard.press("Control+Alt+n")
        expect(page.get_by_text("Where should this side chat begin?")).to_be_visible()
        editor.fill("Side chat check")
        editor.press("Enter")
        link.click()
        expect(page.get_by_label("API Key", exact=True)).to_be_focused()
        page.go_back()
        expect(page.locator(".message.user")).to_have_count(1)
        expect(page.locator(".message.user")).to_contain_text("Side chat check")


def test_forget_from_chat_preview_cancel_confirm_and_reload(tmp_path,workspace_url):
    from playwright.sync_api import expect, sync_playwright
    marker="Forget-QA-7294"
    with sqlite3.connect(next((tmp_path/"data").glob("*.db"))) as db:
        for value in ("Keep this earlier message", marker):
            db.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(?,?,?,?)",
                       ("builddev-project-hub","user",value,"2026-01-01"))
    with sync_playwright() as pw,pw.chromium.launch(channel="chrome") as browser:
        page=browser.new_page()
        page.add_init_script("localStorage.setItem('builddev:language','en')")
        page.goto(workspace_url)
        editor=page.get_by_role("textbox",name="Message",exact=True)
        expect(page.locator(".message.user").last).to_contain_text(marker)
        editor.fill("忘掉这件事")
        editor.press("Enter")
        dialog=page.get_by_role("dialog",name="Forget something")
        expect(dialog.get_by_role("textbox")).to_have_value(marker)
        dialog.get_by_role("button",name="Preview affected records").click()
        expect(dialog.get_by_text("This cannot be undone.")).to_be_visible()
        dialog.get_by_role("button",name="Cancel").click()
        expect(page.locator(".message.user").last).to_contain_text(marker)
        editor.fill("/forget "+marker)
        editor.press("Enter")
        dialog.get_by_role("button",name="Preview affected records").click()
        dialog.get_by_role("button",name="Permanently clear").click()
        expect(dialog.get_by_role("status")).to_contain_text("No matches remain")
        dialog.get_by_role("button",name="Done").click()
        page.reload()
        expect(page.get_by_text("Keep this earlier message",exact=True)).to_be_visible()
        expect(page.get_by_text(marker,exact=True)).to_have_count(0)
        page.get_by_role("button",name="Memory",exact=True).click()
        page.get_by_role("button",name="Forget something").click()
        expect(dialog.get_by_role("textbox")).to_have_value("")


def test_chat_copy_edit_withdraw(tmp_path,workspace_url):
    from playwright.sync_api import expect, sync_playwright
    with sqlite3.connect(next((tmp_path/"data").glob("*.db"))) as db:
        for role, content in (("user","Original instruction"),("assistant","A **markdown** reply")):
            db.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(?,?,?,?)",
                       ("builddev-project-hub",role,content,"2026-01-01"))
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page()
        page.add_init_script("""localStorage.setItem('builddev:language','en');
          Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text}}});""")
        page.goto(workspace_url)
        user = page.locator(".chat-turn").filter(has=page.locator(".message.user"))
        assistant = page.locator(".chat-turn").filter(has=page.locator(".message.assistant"))
        expect(assistant.get_by_role("button",name="Edit message")).to_have_count(0)
        assistant.get_by_role("button",name="Copy message").click()
        expect(assistant.get_by_role("status")).to_have_text("Copied")
        assert page.evaluate("window.copied")=="A **markdown** reply"
        composer=page.get_by_role("textbox",name="Message",exact=True)
        composer.fill("Unsent draft")
        user.get_by_role("button",name="Edit message").click()
        page.get_by_role("textbox",name="Edit message").fill("Revised instruction")
        page.get_by_role("button",name="Save changes").click()
        expect(user).to_contain_text("Revised instruction")
        expect(user).to_contain_text("Edited")
        expect(composer).to_have_value("Unsent draft")
        page.reload()
        expect(user).to_contain_text("Revised instruction")
        user.get_by_role("button",name="Withdraw message").click()
        page.get_by_role("alertdialog").get_by_role("button",name="Back").click()
        expect(user).to_contain_text("Revised instruction")
        user.get_by_role("button",name="Withdraw message").click()
        page.get_by_role("alertdialog").get_by_role("button",name="Withdraw",exact=True).click()
        expect(page.get_by_text("You withdrew a message")).to_be_visible()
        page.reload()
        expect(user).to_have_count(0)
        expect(assistant).to_contain_text("markdown")
        expect(composer).to_have_value("Unsent draft")


def test_composer_feedback_is_compact_and_keeps_draft(workspace_url):
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page()
        page.add_init_script("localStorage.setItem('builddev:language','en')")
        errors = iter(["Request cancelled", "Example of a detailed diagnostic " * 10])
        def intercept(ws):
            host = ws.connect_to_server()
            def received(raw):
                msg = json.loads(raw)
                if msg.get("method") == "conversation.send":
                    ws.send(json.dumps({"jsonrpc":"2.0","id":msg["id"],"error":{"code":-32001,"message":next(errors)}}))
                else:
                    host.send(raw)
            ws.on_message(received)
        page.route_web_socket("**/rpc", intercept)
        page.goto(workspace_url)
        box = page.get_by_role("textbox",name="Message",exact=True)
        box.fill("An ordinary chat message")
        box.press("Enter")
        notice = page.locator(".composer-notice")
        expect(notice).to_have_attribute("role","status")
        expect(notice).to_contain_text("Request cancelled")
        assert notice.bounding_box()["width"] < page.locator(".composer").bounding_box()["width"]/2
        notice.get_by_role("button",name="Dismiss notice").click()
        expect(box).to_have_value("An ordinary chat message")
        box.press("Enter")
        expect(notice).to_have_attribute("role","alert")
        details = notice.locator("details")
        assert not details.evaluate("el=>el.open")
        details.locator("summary").click()
        expect(details.locator("p")).to_contain_text("Example of a detailed diagnostic")


def test_skill_review_and_memory_navigation(workspace_url,tmp_path):
    from playwright.sync_api import expect, sync_playwright
    stamp = "2026-12-01T12:00:00Z"
    with sqlite3.connect(next((tmp_path/"data").glob("*.db"))) as db:
        for rid in ("first","second"):
            db.execute("INSERT INTO runs(id,status,user_message,created_at,updated_at) VALUES(?,'completed','fixture',?,?)",(rid,stamp,stamp))
        for status,name in (("observing","early-skill"),("ready","review-skill")):
            candidate = dict(id=name,name=name,title=name,description="Review package notes", instructions="Summarize release notes.",
                             success_count=2 if status=="ready" else 1,example_run_ids=["first","second"],status=status)
            db.execute("INSERT INTO skill_candidates VALUES(?,?,?,?,?)",(name,status,json.dumps(candidate),stamp,stamp))
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page()
        page.add_init_script("localStorage.setItem('builddev:language','en')")
        page.goto(workspace_url+"/#settings/skills")
        expect(page.get_by_role("button",name="Knowledge review",exact=True)).to_have_count(0)
        expect(page.get_by_role("button",name="Candidate skills 2")).to_have_attribute("aria-pressed","true")
        cards = page.locator(".candidate-list > .knowledge-review")
        expect(cards.first.locator("summary")).to_contain_text("review-skill")
        cards.first.locator("summary").click()
        for check in cards.first.get_by_role("checkbox").all():
            check.check()
        cards.first.get_by_role("button",name="Approve skill").click()
        cards.first.get_by_role("button",name="Install reviewed skill").click()
        expect(page.get_by_role("button",name="Candidate skills 1")).to_be_visible()
        page.get_by_role("button",name="Installed 1").click()
        expect(page.locator(".extension-row")).to_contain_text("review-skill")
        page.get_by_role("button",name="Memory",exact=True).click()
        page.get_by_role("button",name="Project Wiki",exact=True).click()
        page.get_by_text("Add Wiki entry",exact=True).click()
        for label,text in (("Title","Release policy"),("Summary","Run checks"),("Project fact or lesson","Releases require a smoke test."),
                           ("Source path or run ID","Release notes"),("Scope, e.g. backend API","This project")):
            page.get_by_placeholder(label,exact=True).fill(text)
        page.get_by_role("button",name="Submit candidate").click()
        wiki = page.locator(".knowledge-review").filter(has_text="Release policy")
        wiki.locator("summary").click()
        for check in wiki.get_by_role("checkbox").all():
            check.check()
        wiki.get_by_role("button",name="Approve and enable").click()
        expect(wiki.locator("summary")).to_contain_text("active")
        page.goto(workspace_url+"/#settings/knowledge")
        expect(page.get_by_role("button",name="Long-term memory",exact=True)).to_have_attribute("aria-pressed","true")
        expect(page.get_by_text("Release policy",exact=False)).to_have_count(0)
        expect(page.get_by_text("Add long-term memory",exact=True)).to_have_count(0)
        expect(page.get_by_text("Import candidates from Markdown",exact=True)).to_have_count(0)
        page.get_by_role("button",name="Recall history",exact=True).click()
        expect(page.get_by_role("heading",name="Recall history",exact=True)).to_be_visible()
        page.reload()
        expect(page.get_by_role("button",name="Recall history",exact=True)).to_have_attribute("aria-pressed","true")
        page.get_by_role("button",name="Long-term memory",exact=True).click()
        expect(page.get_by_role("tab",name="In review")).to_be_visible()


def test_explicit_extension_settings(workspace_url):
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page()
        page.add_init_script("localStorage.setItem('builddev:language','en')")
        page.goto(workspace_url + "/#settings/mcp")
        expect(page.get_by_role("heading", name="MCP servers")).to_be_visible()
        inventory = page.get_by_role("region",name="MCP connection status")
        expect(inventory).to_contain_text("0 connected · 0 configured")
        transport = page.get_by_label("Transport", exact=True)
        transport.select_option("streamable-http")
        endpoint = page.get_by_label("MCP endpoint")
        endpoint.fill("https://catalog.example/mcp")
        expect(page.get_by_placeholder("Command", exact=True)).to_have_count(0)
        page.get_by_text("Configuration preview", exact=True).click()
        expect(page.locator(".json-preview pre")).to_contain_text("https://catalog.example/mcp")
        expect(page.locator(".json-preview pre")).not_to_contain_text('"command"')
        transport.select_option("stdio")
        page.get_by_placeholder("Server name", exact=True).fill("sample")
        page.get_by_placeholder("Command", exact=True).fill("fixture-unused")
        page.get_by_role("button", name="Add MCP server").click()
        expect(inventory).to_contain_text("0 connected · 1 configured")
        expect(inventory.locator(".extension-row")).to_contain_text("sample")
        expect(page.get_by_role("button",name="Apply changes and restart services")).to_be_visible()
        page.get_by_role("button", name="Skills", exact=True).click()
        builtin = page.get_by_role("button", name="Built-in skills 52")
        expect(builtin).to_have_attribute("aria-pressed", "true")
        page.get_by_role("searchbox", name="Search built-in skills").fill("listening")
        expect(page.locator(".extension-row")).to_have_count(1)
        page.get_by_role("button", name="Disable builddev-bot-listening").click()
        expect(page.get_by_role("button", name="Enable builddev-bot-listening")).to_be_visible()
        page.reload()
        expect(page.get_by_role("button", name="Enable builddev-bot-listening")).to_be_visible()
        page.get_by_role("button", name="Installed 0").click()
        page.get_by_placeholder("Skill name").fill("release-check")
        page.get_by_placeholder("Skill instructions").fill("Summarize the checks requested by the user.")
        page.get_by_role("button",name="Install skill", exact=True).click()
        row = page.locator(".extension-row").filter(has_text="release-check")
        expect(row).to_contain_text("Project · Enabled")
        row.get_by_role("button", name="Disable").click()
        expect(row).to_contain_text("Project · Disabled")
        page.reload()
        page.get_by_role("button", name="Skills", exact=True).click()
        expect(row).to_contain_text("Project · Disabled")


def test_memory_review_and_download_receipts(workspace_url, tmp_path):
    from playwright.sync_api import expect, sync_playwright
    filename = "product-demo (6).zip"
    path = "C:/Users/Reviewer/Downloads/".replace("/", chr(92)) + filename
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page(viewport={"width":1024, "height":768})
        page.add_init_script("localStorage.setItem('builddev:language','en')")
        page.goto(workspace_url)
        page.get_by_role("textbox", name="Message", exact=True).fill("Remember: Run the UI tests before packaging.")
        page.get_by_role("button", name="Review convention").click()
        expect(page.get_by_role("button", name="Confirm and remember")).to_be_visible()
        page.get_by_role("button", name="Memory", exact=True).click()
        page.get_by_role("button", name="Long-term memory", exact=True).click()
        page.get_by_role("tab", name="In review").click()
        card = page.locator(".knowledge-review")
        card.locator("summary").click()
        checks = card.get_by_role("checkbox")
        expect(checks).to_have_count(5)
        checks.nth(3).check()
        approve = card.get_by_role("button", name="Approve and enable")
        expect(approve).to_be_disabled()
        expect(card.get_by_role("status")).to_contain_text("1 of 5 reviewed")
        expect(card.get_by_role("status")).to_contain_text("remaining 4")
        for check in checks.all():
            check.check()
        expect(card.get_by_role("status")).to_have_text("5 of 5 reviewed")
        approve.click()
        expect(card).to_have_count(0)
        page.get_by_role("button", name="View active memories").click()
        expect(page.locator(".knowledge-review")).to_contain_text("Run the UI tests before packaging.")

        with sqlite3.connect(next((tmp_path/"data").glob("*.db"))) as db:
            artifact = dict(id="abc"*10+"ab", title="Build package", kind="file", filename=filename,
                            size_bytes=32, created_at="2026-01-01", description="UI test build")
            db.execute("INSERT INTO artifacts VALUES(?,?,?)", (artifact["id"],json.dumps(artifact),artifact["created_at"]))
        page.get_by_role("button", name="Apps & artifacts", exact=True).click()
        expect(page.get_by_role("link", name="Download")).to_have_attribute("href",
            workspace_url+"/artifacts/"+artifact["id"]+"/content")
        page.evaluate("""() => { window.koreNext = {downloadArtifact: (id,mode) => new Promise((resolve,reject) => {
            window.finishDownload = resolve; window.failDownload = reject; window.downloadMode = mode
        })} }""")
        page.get_by_role("button", name="Memory", exact=True).click()
        page.get_by_role("button", name="Apps & artifacts", exact=True).click()
        actions = page.locator(".artifact-download-actions")
        download = actions.get_by_role("button", name="Download", exact=True)
        save_as = actions.get_by_role("button", name="Save as…", exact=True)
        # Document layout excludes the entry animation's temporary transform.
        dimensions = "el => [el.offsetWidth, el.offsetHeight, el.offsetTop, el.closest('article').offsetHeight]"
        before = actions.evaluate(dimensions)
        download.click()
        expect(save_as).to_be_disabled()
        assert page.evaluate("window.downloadMode") == "download"
        page.evaluate("path => window.finishDownload(path)", path)
        receipt = page.get_by_role("status").filter(has_text="Download complete")
        expect(receipt.locator(".toast-detail")).to_have_text(filename)
        expect(receipt.locator(".toast-detail")).to_have_attribute("title", path)
        expect(download).to_have_attribute("title","Last saved to "+path)
        assert actions.evaluate(dimensions) == before
        receipt.get_by_role("button",name="Dismiss notification").click()
        save_as.click()
        assert page.evaluate("window.downloadMode") == "saveAs"
        page.evaluate("window.finishDownload(null)")
        expect(page.get_by_role("status").filter(has_text="Save canceled")).to_be_visible()
        download.click()
        page.evaluate("window.failDownload(new Error('Disk full'))")
        expect(page.get_by_role("status").filter(has_text="Download failed")).to_contain_text("Disk full")
        save_as.click()
        long_name = "release-notes-"*12+"v2.zip"
        page.get_by_role("button",name="Memory",exact=True).click()
        page.evaluate("path => window.finishDownload(path)", "/tmp/"+long_name)
        note = page.locator(".toast-detail").filter(has_text=long_name)
        expect(note).to_have_text(long_name)
        assert note.evaluate("el => el.scrollWidth > el.clientWidth && getComputedStyle(el).textOverflow === 'ellipsis'")

def test_goal_intervention_reaches_approval_in_chat(workspace_url):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page(viewport={"width": 1280, "height": 860})
        page.goto(workspace_url)
        page.get_by_role("button", name="工作台", exact=True).click()
        page.get_by_text("数值目标与提醒", exact=True).click()
        page.get_by_role("button", name="创建目标", exact=True).click()
        page.get_by_label("目标名称").fill("构建队列")
        page.get_by_label("观测键").fill("queue")
        page.get_by_label("目标条件").select_option("lte")
        page.get_by_label("目标值", exact=True).fill("5")
        page.get_by_label("静默开始").fill("00:00")
        page.get_by_label("静默结束").fill("00:00")
        page.get_by_label("触发后").select_option("ask")
        page.get_by_label("跟进事项").fill("检查等待时间最长的构建")
        page.get_by_role("button", name="保存目标").click()
        page.get_by_label("当前值").fill("12")
        page.get_by_label("来源", exact=True).fill("CI queue")
        page.get_by_role("button", name="记录并评估").click()
        page.get_by_text("判断依据", exact=True).click()
        expect(page.locator(".proactive-decision details")).to_contain_text("CI queue")
        page.get_by_role("button", name="打开任务所在对话").click()
        expect(page.locator(".plan-decision")).to_contain_text("检查等待时间最长的构建")
        expect(page.locator(".plan-decision footer button")).to_have_count(2)
