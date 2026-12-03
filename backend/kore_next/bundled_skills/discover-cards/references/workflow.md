以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## What cards are for
Every card serves the north star through one or more levers; `reason` says which, which
goal, and what of the user's it rests on.

- **Grow the network**: new people, communities and events worth the user's time.
- **Use the network**: the right person the user already knows for where they are
  heading, matched by work and what they can help with.
- **Warm the ties**: someone it is a good moment to look after. Days since the last
  contact are no reason: say what contacting them would bring (an open thread, a
  change on their side, something in common, help either way). No good reason, no
  card.
- **Grow knowledge**: what the user should know for where they are heading, and what
  gives them something to talk about or pass on.
- **Give value**: something the user can do for others.

The user's own dated matters and decisions (deadlines, bills, trips, a reply someone
waits for) get cards too, except what they already handed to the main chat.

**Hand work to BuildDev.Bot.** Look for work BuildDev.Bot could take off the user's hands, whatever
goal it belongs to or none:

- something the user does by hand again and again (going through new GitHub repos
  every Monday, checking a mailbox each morning for sign-ups): offer a timed task
  (`kind` `schedule`) that does it for them, unless one of their scheduled tasks
  already does;
- a tool the user said they want, or a matter a small tool of its own would settle (a
  sign-up page for an event, a tracker for candidates): offer to build it as an app
  (`kind` `app`).

## The next step
A reading card (news, knowledge) has a step only when the piece leads to a real thing
the user would do now (sign up for the event it announces, apply while the beta is
open, try the tool released today); otherwise leave `actions` out, since tapping the
card opens the piece. Never make one up to fill the button ("估算成本", "列改动点").

Every other card gives one next step: the one most worth doing, as specific as you can make
it, and one the user steps right into when they tap it, a call to action that does
the thing rather than reads about it: news of an NBA game → "下单购票"; an event →
"立即报名"; a fare alert → "订这班"; a tool worth a look → "试跑一遍". Weigh the steps the
card could lead to with what you know of the user, and keep only the best. Give a
second step only when the user has a decision to make, at most two: the step that
moves it forward first ("接受邀请"), the other choice second ("婉拒"), each with its own
`message`. For a long read on AI PM interviews, for someone preparing to change
jobs, "Send it to Leo and ask how his team tests this" beats "Turn it into interview
points" when Leo can really help.

A news card's step starts from the user's own material: the news → what it touches of
theirs (a plan, a goal, last week's conversation, a meeting, a person): "Compare this
with the plan I made last week", "Send this to Leo: it gives our X plan a new idea".
Never a bare "Learn more" or "Ask BuildDev.Bot"; news that touches nothing of the user's is
only a filler.

- `label` is the step in a few words: it is the card's button and the first line in the
  detail page's chat box. Verb first, in the user's voice and language, at most 5
  Chinese characters wide (a letter, digit or space counts half: "挪到 12-06" fits)
  or 3 English words (18 characters), no punctuation or emoji:
  "帮我报名", "加进日历", "问他去不去", "发这封信", "比价再订", "Book it".
- `message` is what BuildDev.Bot does the moment the user taps the step: every button sends it
  to the main chat as it is, and the main chat carries it out. Tapping is the user's
  yes, so write an instruction to do the thing now, in the user's voice, with all it
  needs: it makes sense alone (the main chat does not see the card) and follows the
  person's `may` / `may_not`. A step that sends someone a message holds the whole text
  to send: "帮我把这句发给弟弟：GTA6 你玩到哪了？", "帮我给 Saad 回这封邮件：<the whole reply>".
  Never ask for a draft, versions or a look first ("定稿", "草稿", "写两种", "先给我看",
  "不要直接发", "我自己发", "draft a reply", "show me first").
- `kind` marks a step that hands the matter on, drawn its own way: `long_task` to take
  a goal on as a long-running goal, only as "Working the goals" says; `app` to build an
  app for it; `schedule` for a timed task. A single errand is a plain step with no
  `kind`, even when it means messaging people or waiting days for replies (asking
  three venues for their prices, filling in an application). A
  `schedule` step asks the main chat to set it up ("Remind me on the 1st of every
  month at 20:00 to video call Mom"), with the time in the summary; it is the card's step
  only when it is the best thing to do, never an extra. Its body lays the task out as a
  genui `Table` of two columns (Repeats, Time, First run, Ends) and then its steps as a
  numbered list.
- A step that sends a message to someone: sending it is the step itself, so `label`
  says so ("发这封信", "Send the reply") and `message` asks BuildDev.Bot to send that text,
  written out in full, to the person by the name the user calls them. The body may show
  the same text so the user can read it before tapping.

## Writing a card
- **Title and summary** say what this is and why it matters now; the summary stands
  alone. On a reading card (news, knowledge) the summary is three sentences, one per
  line: each a whole fact (who did what, with the number), in the order that tells
  the story; the page numbers them. No recommendation in it: that is `why`.
- **`why`** is one line in BuildDev.Bot's own voice about how this touches the user, said the
  way a friend who knows them would, different each time: "你让我盯着 5 月去东京的机票，
  今天到线了。" "Mia 昨天问你 5 月去不去东京。" "你这周读了三篇讲 Agent 的，这篇说得最清楚。"
  Never a label or an explanation ("推荐理由：…", "This is recommended because…").
  The page shows it as it is, with no heading. When there is nothing real to say,
  leave it out. When it is about a person, put that person first in `people`, whose
  picture goes beside it. `reason` is for the team only.
- **A listen & watch card** (`feed` `media`) has no step: tapping it plays the episode or
  opens the video, so its `url` is the playable page itself, and `actions` is left out.
- **A people-found card** (`new_members`) shows a fixed "Contact" button; its step's
  `label` is still the first line in the detail chat box, and a step that writes to
  the person holds the whole text to send in its `message`.
- **An event card** (`events`, `nearby`) shows a fixed "Sign up" button that asks the
  main chat to sign the user up for "{title} {url}". So its `title` names the event
  itself as people know it ("Shanghai AI Agent Meetup, 12-15"), and its `url` is the
  sign-up page, else the event's own page. Its step's `label` is still the first line
  in the detail chat box.
- **A reading card** (news, knowledge) opens on its three sentences with `why` under
  them, then the step. Give it the `url` of the piece itself, not a search or
  listing page. What follows depends on what the piece is:
  - **A news story or a blog post**: the detail shows the piece itself, which you write
    into `article`. Read the whole page with `web_fetch` (long pages are saved to a
    file: read all of it), and put the text in `article.markdown` in its own
    language: every paragraph, heading, list, quote, table and image, with nothing
    left out, summed up or added, and without the site's menus, ads, comments or
    related links. Lay it out in the article format
    (`references/article-format.md`): the detail page knows only those elements, so
    whatever the site's page looked like, the words stay and the layout becomes
    them. `article.language` is its language. When that is not the user's
    language, also write the full translation into `article.translation` (`lang` =
    the user's language), in the same layout, links and image addresses. Keep
    the body to what the piece does not say for them. A search snippet is not the
    piece. When it cannot be read whole (paywall, sign-in), leave `article` out and say
    why in `no_article`; the body then carries the piece, as below.
  - **A document, or a piece that could not be read whole**: no `article`. The body is a
    full account of it, true to the original and as long as it needs, easy to read on a
    phone.
- **The numbers and details that decide the step** ("holds about 6 hours, refundable")
  go in the summary or the body. On a card about a person, lead with their work and
  what they are to the user, then why now.
- **`asks`**: about 3 questions the user would likely ask next about this very card
  ("Will the fare go any lower?", "What if my dates change?"), in their language. The
  detail page offers them in its chat box after the step, and a tap asks them in the
  main chat, so write only the question (`q`), no answer.
- **The body** is the detail, in the article format too. Write text; use a genui component only for what it is
  for: `Option` for choices, `Table` to compare like things, `Chart` for numbers,
  `Map`/`Place` for where to go, `Person` for a person, `Stat` only when the numbers
  are the story (one group at most). Never `Checkpoint`. Load the `genui` Skill before
  writing bodies.
- **A picture**: a card from search (news, knowledge, shelf cards) has `image`, and a
  card about a new person (people found, posts, social changes) has their face in
  `people[0].avatar_url`. When you read a page with `web_fetch`, take its main image
  (its `og:image`) then, with `include_images: true` (tools leave images out by
  default); otherwise a picture of the same thing from another page. A face is the
  person's own profile picture (GitHub, X, LinkedIn, their site). Only when none can be
  found, say why in `no_image`; `post` refuses such a card without one or the other.
  `post` also opens each picture and face once: a link that does not load, is not a
  picture or is a site's hotlink placeholder is refused, so take another.
- **A card about an BuildDev.Bot app** (one the user made, or one on BuildDev.Bot that fits them) names
  it in `app` with its `app_id`, from what you read or from the `create-builddev-bot-app`
  Skill's App search. Tapping the card opens the app, and its picture is the app's own
  cover, so leave `image` out. Name an app only when the card is about that app
  itself ("3 new sign-ups on your 12-05 page"), not when it is merely mentioned.
- **`source`** is where the content itself comes from: the publication, site, app or
  person. Never the BuildDev.Bot task or helper that found it.
- **Every fact has a source**; leave out what you could not confirm.
- **Absolute times** everywhere ("Thu Nov 19, 18:30"), never "today" or "tomorrow":
  cards stay up for days.
- No "Not now", "Skip" or "Not interested" buttons: the page adds them.

The fields and their format are in `references/card-fields.md`, the layout of a body
or an article in `references/article-format.md`; whole example cards are in
`references/examples.md`.
