"""Real Chromium interaction in two isolated chat contexts, using only local test data."""
import asyncio
import os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread

import pytest
from kore_next.browser_work import BrowserWork


@pytest.mark.skipif(not os.getenv("BUILDDEV_BROWSER_QA"),reason="requires an installed Chrome browser")
def test_render_read_click_fill_and_close():
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            body=b"""<title>Tracker</title><label>Project<input id=q></label><button onclick="document.querySelector('p').textContent=document.querySelector('input').value">Save</button><p>Ready</p>"""
            self.send_response(200)
            self.send_header("Content-Type","text/html")
            self.end_headers()
            self.wfile.write(body)
    server=ThreadingHTTPServer(("127.0.0.1",0),Page)
    worker=Thread(target=server.serve_forever,daemon=True)
    worker.start()
    url=f"http://127.0.0.1:{server.server_port}/"
    async def only_fixture(destination):
        if not destination.startswith(url):raise ValueError("outside test site")
    async def exercise():
        work=BrowserWork(only_fixture)
        try:
            view=await work.act("one",{"action":"open","url":url})
            field=next(c["ref"] for c in view["controls"] if c["label"]=="Project")
            view=await work.act("one",{"action":"fill","ref":field,"value":"Portfolio"})
            button=next(c["ref"] for c in view["controls"] if c["label"]=="Save")
            view=await work.act("one",{"action":"click","ref":button})
            assert "Portfolio" in view["text"]
            assert (await work.preview("one"))["image"]
            assert (await work.preview("two"))=={"open":False}
            with pytest.raises(ValueError):await work.act("one",{"action":"click","ref":button})
            await work.close_chat("one")
            assert not (await work.preview("one"))["open"]
        finally:
            await work.close()
    try:asyncio.run(exercise())
    finally:
        server.shutdown()
        server.server_close()
