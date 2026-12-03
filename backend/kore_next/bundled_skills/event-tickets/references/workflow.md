以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## Find the right event and seats
- Establish the exact event, venue, city, local date and the number of tickets. Give event times in the venue's local time with the city named, such as "7:00 pm San Francisco time". A request for three options does not mean three seats. For "the Warriors' next game", check whether the user means any game or the next home game when the two differ.

- Read [Tickets](references/tickets.md) before searching. Search one name at a time: a single team, artist, show or venue, narrowed by dates.

- For "what's on at this venue" or "when do they play", the catalog search answers in one free call with every marketplace link. Check the venue's official calendar only to confirm a detail the catalog lacks, not to rebuild the schedule.

- When you answer when or where an event is, give the event's marketplace link from `sources` with it, so the user can reach the seller without asking again.

- Never infer accessibility needs and never go over a stated budget.

## Compare available tickets
- Capture one marketplace per question: the official primary seller listed for the event (often Ticketmaster) first. Add a resale marketplace only when the user asks for resale or a comparison, or the primary seller has nothing that fits. Label primary and resale tickets clearly.

- When the event is not listed on any seller here, give the venue or artist's official ticket page.

- Compare specific listings by the total for the whole party: section, row, quantity that can be bought together, price per ticket with fees, and any listing notes. Write each price with its currency and seller, such as "US$38.94 on Ticketmaster". Prices include fees but not sales tax; say so instead of calling them all-in. A section name alone does not prove the view or cover from weather.

- When the user narrows the request (more tickets, a budget, a section), filter the capture you already saved first. Capture again only when those listings cannot answer it or the capture is more than about 15 minutes old. Saved listings are the cheapest ones, so when the budget is well above the dearest saved listing and the user may want better seats, capture once more with a higher `--limit` and say why.

- When a capture has no listings, read `event_note`: sold out, canceled and not yet on sale are different answers. A future on-sale date is not sold out; report it as the on-sale date.

- Each price capture is paid. Capture only the event and marketplace the user cares about, not every source.
