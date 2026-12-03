import asyncio
import json
import tempfile
import unittest
from datetime import date,timedelta
from pathlib import Path

import httpx

from kore_next.application import Application
from kore_next.config import Settings
from kore_next.discover_news import FEEDS, article, github_news, stack_news, stable
from kore_next.session_work import MAIN_SESSION


class DiscoverNewsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root=Path(directory.name)
        self.app=Application(Settings(data_dir=root/"data",workspace_dir=root/"work",user_skills_dir=root/"skills",api_key=""))
        await self.app.db.initialize()
        await self.app.session_work.ensure_main()
        self.api=self.app.methods()

    async def test_read_feedback_and_article_context_survive_reopening(self):
        feed=await self.api["discover.list"]({})
        self.assertFalse(feed["cards"])
        self.assertTrue(any(x["kind"]=="template" for x in feed["news"]))
        source,url=next(iter(FEEDS.items()))
        entries=[article(source,t,"https://example.com/"+t,"2026-12-01",t,[topic]) for t,topic in
                 (("first","design"),("second","design"),("third","storage"))]
        await self.app.db.set_json("news/cache/"+stable(source+url),{"items":entries})
        first,second,third=entries
        args={"id":first["id"]}
        chats=await asyncio.gather(self.api["discover.discuss"](args),self.api["discover.discuss"](args))
        self.assertEqual(chats[0],chats[1])
        row=await self.app.db.fetchone("SELECT count(*) n,content FROM messages WHERE conversation_id=?",(chats[0]["chat"],))
        self.assertEqual(row["n"],1)
        self.assertIn(first["source"],row["content"])
        seen=next(x for x in (await self.api["discover.list"]({}))["news"] if x["id"]==first["id"])
        self.assertTrue(seen["seen"])
        await self.api["discover.less"](args)
        ids=[x["id"] for x in (await self.api["discover.list"]({}))["news"]]
        self.assertNotIn(first["id"],ids)
        self.assertLess(ids.index(third["id"]),ids.index(second["id"]))

    async def test_public_evidence_ranks_news_and_retired_fact_stops_recommending(self):
        profile=self.app.memory_service.profile
        url="https://github.com/example"
        profile.append_fact("profile","Public profiles",url,source="user",ref="onboarding")
        origin,feed_url=next(iter(FEEDS.items()))
        relevant=article(origin,"Testing accessible forms","https://example.org/forms","2026-11-01","",["accessibility"])
        unrelated=article(origin,"Release schedule","https://example.org/releases","2026-12-01","",["releases"])
        await self.app.db.set_json("news/cache/"+stable(origin+feed_url),{"items":[unrelated,relevant]})
        summary="GitHub 公开资料：公开仓库包括 a11y-kit。a11y-kit 的仓库说明：Web accessibility toolkit."
        saved=profile.append_fact("profile","Public source notes",summary,source=url,source_type="found",ref=url)
        view=await self.api["discover.list"]({})
        action=next(c for c in view["cards"] if c["kind"]=="profile")
        self.assertIn("a11y-kit",action["title"])
        self.assertEqual(action["source"],url)
        ids=[n["id"] for n in view["news"]]
        self.assertLess(ids.index(relevant["id"]),ids.index(unrelated["id"]))
        guide=next(n for n in view["news"] if n["kind"]=="guide")
        self.assertEqual(guide["profile_source"],url)
        await self.api["discover.less"]({"id":guide["id"]})
        self.assertNotIn(guide["id"],[n["id"] for n in (await self.api["discover.list"]({}))["news"]])
        self.assertEqual(await self.app.news.sources(),{"github":"","stack":""})
        profile.supersede_fact("profile",saved["fact_id"],"User corrected this")
        after=await self.api["discover.list"]({})
        self.assertFalse(any(c["kind"] in {"profile","guide"} or c.get("profile_source") for c in after["cards"]+after["news"]))
        self.assertNotIn(summary,profile.render_one_pager())
        self.assertIn(summary,(profile.directory/"profile.md").read_text(encoding="utf-8"))

    async def test_eval_guide_outweighs_generic_model_news(self):
        profile=self.app.memory_service.profile
        url="https://github.com/example"
        profile.append_fact("profile","Public profiles",url,source="user",ref="onboarding")
        profile.append_fact("profile","Public source notes","Agent benchmark with model traces and scoring rules.",
                            source=url,source_type="found",ref=url)
        origin,feed_url=next(iter(FEEDS.items()))
        generic=article(origin,"Organization model rules","https://example.org/rules","2026-12-01","Model rules have changed.")
        agent=article(origin,"Retiring an API","https://example.org/api","2026-12-01","May affect agents.")
        await self.app.db.set_json("news/cache/"+stable(origin+feed_url),{"items":[generic,agent]})
        news=(await self.api["discover.list"]({}))["news"]
        self.assertEqual(news[0]["title"],"Demystifying evals for AI agents")
        self.assertNotIn("profile_source",next(n for n in news if n["id"]==generic["id"]))

    async def test_recommended_app_opens_once_and_real_edits_reach_news(self):
        a,b=await asyncio.gather(*(self.api["discover.use_template"]({"id":"template/job-tracker"}) for _ in range(2)))
        self.assertEqual(a,b)
        params=dict(conversation_id=a["chat"],title="Design engineer",detail="Interview next week",request_id="row-1")
        await asyncio.gather(*(self.api["goal.add_record"](params) for _ in range(2)))
        goal=(await self.api["goal.boards"]({"conversation_id":a["chat"]}))["goals"][0]
        self.assertEqual(goal["revision"],2)
        self.assertEqual(goal["records"]["row-1"]["status"],"Interview next week")
        updates=[c for c in (await self.api["discover.list"]({}))["news"] if c["kind"]=="app_update"]
        self.assertEqual([(c["chat"],c["body"]) for c in updates],[(a["chat"],"更新记录：Design engineer")])

    async def test_relationships_and_authorized_sources(self):
        await self.api["discover.configure"]({"stack":"https://stackoverflow.com/users/42/test"})
        await self.api["discover.configure"]({"github":"octocat"})
        self.assertEqual(await self.api["discover.sources"]({}),{"github":"octocat","stack":"42"})
        with self.assertRaises(ValueError):
            await self.api["discover.configure"]({"stack":"https://example.com/users/42/"})
        fake=article("Stack Overflow","Python","https://stackoverflow.com/questions/42","2026-12-01","Data")
        await self.app.db.set_json("news/cache/"+stable("stack42"),{"items":[fake]})
        self.assertIn(fake["id"],[x["id"] for x in (await self.api["discover.list"]({}))["news"]])
        await self.api["discover.configure"]({"stack":""})
        self.assertNotIn(fake["id"],[x["id"] for x in (await self.api["discover.list"]({}))["news"]])
        await self.api["discover.contact"]({"name":"Test Contact","last":(date.today()-timedelta(days=45)).isoformat()})
        await self.api["discover.contact"]({"name":"Follow up","due":date.today().isoformat()})
        cards=(await self.api["discover.list"]({}))["cards"]
        self.assertEqual({c["kind"] for c in cards},{"followup","reconnect"})
        await self.api["discover.contact"]({"name":"Test Contact","last":date.today().isoformat()})
        self.assertEqual([c["kind"] for c in (await self.api["discover.list"]({}))["cards"]],["followup"])

    async def test_github_following_and_stack_tags_are_real_inputs(self):
        def respond(request):
            uri=request.url.path
            if uri.endswith("/repos"):body=[{"full_name":"tester/app","html_url":"https://github.com/tester/app","pushed_at":"2026-12-01","language":"Python"}]
            elif uri.endswith("/following"):body=[{"login":"pat"}]
            elif uri.endswith("/events/public"):body=[{"id":"event","type":"ReleaseEvent","repo":{"name":"pat/widget"},"created_at":date.today().isoformat()+"T09:00:00Z"}]
            elif uri.endswith("/tags"):body={"items":[{"name":"typescript"}]}
            elif uri.endswith("/questions"):
                self.assertEqual(request.url.params["tagged"],"typescript")
                body={"items":[{"question_id":13,"title":"Typed arrays","link":"https://stackoverflow.com/questions/13","last_activity_date":1796083200}]}
            else:raise AssertionError(uri)
            return httpx.Response(200,json=body)
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            github=await github_news(client,"tester")
            stack=await stack_news(client,"42")
        self.assertEqual([c["kind"] for c in github],["connector","person"])
        self.assertEqual(github[1]["person"],"pat")
        self.assertIn("typescript",stack[0]["why"])

    async def test_reply_suggestions_use_this_conversation_and_reviewed_preferences(self):
        chat=(await self.app.conversation_create({}))["conversation"]["id"]
        await self.app._add_message(chat,{"role":"user","content":"比较一下「版本检测」的两个方案"})
        await self.app._add_message(chat,{"role":"assistant","content":"我们可以先校验现有更新器。"}) 
        await self.app._add_message(chat,{"role":"user","content":"好，继续"})
        await self.app._add_message(chat,{"role":"assistant","content":"接着验证刚才的取舍。"})
        self.app.memory_service.profile.append_fact("preferences","Layout","我偏好表格。")
        other=(await self.app.conversation_create({}))["conversation"]["id"]
        await self.app._add_message(other,{"role":"assistant","content":"unrelated-private-value"})
        choices=(await self.api["conversation.suggestions"]({"conversation_id":chat}))["items"]
        self.assertEqual([x["intent"] for x in choices], ["act","check","explore"])
        self.assertEqual(len({x["prompt"][:6] for x in choices}), 3)
        self.assertTrue(any(x["source"]=="memory" for x in choices))
        self.assertTrue(any("方案" in x["prompt"] or "版本检测" in x["prompt"] for x in choices))
        self.assertNotIn("unrelated-private-value",json.dumps(choices,ensure_ascii=False))
        goal = await self.app.session_work.goal(chat, dict(title="准备发布", instruction="先做发布检查",
            stages=[dict(title="核验下载包",due="2026-12-09")]), True)
        await self.app._add_message(chat,{"role":"assistant","content":"比如把版本差异做个对照表，或者整理成说明。"})
        choices=(await self.api["conversation.suggestions"]({"conversation_id":chat}))["items"]
        self.assertEqual([c["source"] for c in choices], ["conversation","conversation","goal"])
        self.assertEqual(sum("对照表" in c["prompt"] for c in choices),1)
        self.assertIn("版本差异",choices[0]["prompt"])
        self.app.memory_service.profile.append_fact("preferences","Design","我偏好本地优先。")
        await self.app._add_message(chat,{"role":"assistant","content":"这是一个本地优先的项目。比如把版本差异做个对照表。"})
        choices=(await self.api["conversation.suggestions"]({"conversation_id":chat}))["items"]
        self.assertEqual([c["source"] for c in choices], ["conversation","memory","goal"])
        self.assertIn("迁移",choices[1]["prompt"])
        self.assertIn("核验下载包",choices[2]["prompt"])
        await self.app.session_work.goal(chat, dict(goal_id=goal["id"],kind="result",content="检查完成"),False)
        choices=(await self.api["conversation.suggestions"]({"conversation_id":chat}))["items"]
        self.assertNotIn("goal",[c["source"] for c in choices])
