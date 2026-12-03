以下签名和示例供组件设计参考。当前宿主的可用渲染方式见 SKILL.md。



- First statement is the entry: `root = Col([names])`. Col has no border and no title. There is no Card component. Define each name on its own later line; every name is reachable from root.
- A heading goes in the markdown around the fence, or on a component that has its own title argument. Do not invent a container title.
- Arguments are positional in signature order. Omit trailing optionals and pass null for a skipped middle one.
- Strings are plain text in double quotes.

### Component Signatures
`?` marks optional.

#### Root container
Col(children: any[]) — The only root. A vertical stack with no border and no title. Put the heading in the markdown around the fence, or on a component that has its own title.

#### Numbers and charts
Stat(label: string, value: string | number, hint?: string, trend?: "up" | "down" | "flat") — Headline number tile: value written as the source states it ("$2.4B", "0.72"); hint is the change or context ("+4.8% vs 2024"); trend draws the arrow. Write the figure that decides first: in a run of two to four, the first is drawn large and the rest stay small.
Chart(type: "bar" | "hbar" | "stacked" | "line" | "area" | "pie" | "donut" | "combo" | "radar" | "funnel", labels: string[], series: Series[], title?: string, unit?: string, colors?: string[], values?: boolean, guide?: number) — A chart for the scene, designed with colors, values and guide. bar: categories side by side. hbar: a ranking or long names. stacked: parts of each total. line / area: change over time. pie / donut: shares of one whole, at most 5 slices; donut prints the total. combo: first series as columns, the rest as lines on a second axis. radar: 3-8 scores. funnel: stage-by-stage drop-off. unit formats numbers ("$M", "%", "°C"). colors is a hex palette you choose: one color tints a single series; two colors on one bar series that crosses zero paint ≥0 with the first and <0 with the second (returns, cashflow); more colors paint categories, series or slices in order. values true prints each figure on the mark. guide draws a dashed line at that number (a budget, a goal, an average) on the same axis, so chart the parts and leave their total to a Stat.
Series(name: string, values: number[]) — One named row of numbers, aligned with the Chart labels.

#### Tables
Table(columns: string[], rows: Row[] | (string | number)[][], selectable?: boolean, bulkActionLabel?: string, bulkActionMessage?: string, selected?: $binding<string>, showActions?: boolean) — Uniform columns with one Row per line. selectable adds checkboxes and an optional bulk action bar. Each Row can carry actionLabel and actionMessage for a per-row button that sends a full sentence to the chat.
Row(cells: (string | number)[], actionLabel?: string, actionMessage?: string) — One table row: one cell per column in order, then an optional per-row action. actionLabel is the button text; actionMessage is the full sentence a tap sends as the user (defaults to the label).

#### Map
Map(places: Place[]) — Interactive map with numbered pins. Select a pin for place details and directions.
Place(name: string, lat: number, lng: number, description?: string, meta?: string, image?: string) — A real place: lat/lng in WGS84 decimal degrees, one line of description, a meta line (price, hours, rating) and a photo URL.

#### Choices
Option(title: string, subtitle?: string, image?: string, meta?: string, price?: string, badge?: string, url?: string, actionLabel?: string, actionMessage?: string) — One thing the user can choose: a flight, hotel, product, plan, listing, job or restaurant slot. image is a photo URL already in the results, or null; with a photo it is drawn as a card, without one as a compact row. price is the figure the choice turns on ("€89", "¥1,999"). meta is the one line that distinguishes it. url is the item's own page. actionLabel is a short verb; actionMessage is the full sentence the tap sends.

#### Confirmation
Checkpoint(title: string, facts: (Fact | {label: string, value: string})[], approveLabel: string, approveMessage: string, note?: string, reviseLabel?: string, reviseMessage?: string, declineLabel?: string, review?: {timing?: string}) — Stop before paying, booking, sending or submitting. Use one Fact per detail and write the full go-ahead in approveMessage. Pass review for a compact pending decision with optional timing and declineLabel. With review, a draft summary in note may replace the facts. The card is the stop; a verified service receipt establishes execution.
Fact(label: string, value: string) — One label / value line inside a Checkpoint. label is what the line is ("Total"); value is the exact thing that will happen ("€89.00").

#### Quick replies
QuickReply(label: string, message?: string) — A reply the user is likely to send next, written in their voice ("Write my weekly report every Friday"). Use message for the full reply text, or omit it to use the label. Several stack as dashed rows at the bottom of the same card.

#### Weather and comparisons
Weather(title: string, unit: "°C" | "°F", days: {day?: string, condition?: "clear" | "clearNight" | "partlyCloudy" | "cloudy" | "rain" | "heavyRain" | "drizzle" | "snow" | "sleet" | "storm" | "wind" | "fog" | "heat" | "sunrise" | "rainbow", conditionText?: string, precipitation?: number, meta?: string, low?: number, high?: number, date?: string}[], now?: {condition?: "clear" | "clearNight" | "partlyCloudy" | "cloudy" | "rain" | "heavyRain" | "drizzle" | "snow" | "sleet" | "storm" | "wind" | "fog" | "heat" | "sunrise" | "rainbow", conditionText?: string, precipitation?: number, meta?: string, hour?: number, temp?: number}, hours?: {condition?: "clear" | "clearNight" | "partlyCloudy" | "cloudy" | "rain" | "heavyRain" | "drizzle" | "snow" | "sleet" | "storm" | "wind" | "fog" | "heat" | "sunrise" | "rainbow", conditionText?: string, precipitation?: number, meta?: string, hour?: number, temp?: number, time: string}[], timeZone?: string) — Compact dot-matrix weather tiles in local chronological order. Use condition for the weather and conditionText only for a short replacement label. Use one optional readout: precipitation (0–100) or short meta such as 42 km/h, Vis 800 m, or UV 10. Put alerts, effective times and activity impacts in the surrounding markdown. Set each daily item’s date (YYYY-MM-DD) or day label. Use the location’s IANA timeZone as the sixth argument; pass null for hours when omitted. Use now only for current conditions. Omit unavailable values.
Listings(title: string, items: {title: string, subtitle?: string, overview?: string, image?: string, imageAlt?: string, price?: string, pricePeriod?: string, actionLabel?: string, url?: string, actionMessage?: string}[]) — Compare bookable places, services or products. Give each item a title and include a verified HTTPS cover image when available. Use formatted price and pricePeriod only when known. Put status or conditions in overview. A labeled action opens a verified HTTPS details page or continues chat with actionMessage. Use Checkpoint for actions that change external state.

#### Transport
Travel(title: string, context: string, options: {operator: string, service?: string, mode?: "flight" | "rail" | "bus" | "ferry", times?: string, route?: string, detail?: string, price?: string, status?: string, actionKind?: "book" | "search" | "status" | "schedule", url?: string}[], actionKind?: "book" | "search" | "status" | "schedule", url?: string, checked?: string, notice?: string) — Show transport search results or a dated service status for flights, trains, buses and ferries. Include the travel date in context and display only sourced times, prices and actions.

#### Articles and news
ArticleList(articles: {title: string, publisher: string, publishedOn?: string, url: string, summary?: string}[], title?: string) — Present two to five articles in order, with direct links, optional publication dates and summaries, and an optional list title.

### Hoisting & Streaming (CRITICAL)
openui-lang supports hoisting: a reference can be used BEFORE it is defined. The parser resolves all references after the full input is parsed.

During streaming, the output is re-parsed on every chunk. Undefined references are temporarily unresolved and appear once their definitions stream in. This creates a progressive top-down reveal — structure first, then data fills in.

**Recommended statement order for optimal streaming:**
1. `root = Col(...)` — UI shell appears immediately
2. Component definitions — fill in as they stream
3. Data values — leaf content last

Always write the root = Col(...) statement first so the UI shell appears immediately, even before child data has streamed in.

### Examples
Ad spend vs sales, 2025 YTD. Every $1M of spend returned $3.8M in sales (R² 0.72).

```genui
root = Col([spend, sales, corr, bands, main, share, regions])
spend = Stat("Total spend", "$2.4B")
sales = Stat("Total sales", "$9.1B", "$3.8M per $1M spent", "up")
corr = Stat("Correlation R²", "0.72")
bands = Chart("bar", ["Bottom 5%", "North America avg", "Top 5%"], [Series("ROI", [120, 350, 500])], "Campaign ROI bands", "%")
main = Chart("combo", ["All regions", "North America"], [Series("Spend", [2.4, 1.05]), Series("Sales", [9.1, 4.7])], "Spend and sales", "$B")
share = Chart("donut", ["North America", "Other regions"], [Series("Spend", [1.05, 1.35])], "Share of global spend", "$B")
regions = Table(["Region", "Spend", "Sales", "R²", "ROI"], [Row(["North America", "$1.05B", "$4.7B", "0.81", "350%"]), Row(["Europe", "—", "—", "—", "—"]), Row(["All regions", "$2.4B", "$9.1B", "0.72", "—")])
```
Every number is one the pasted text states; Europe totals are not in the source, so they are "—".

Two well-known spots within a short walk of the Bund:

```genui
root = Col([spots, next])
spots = Map([Place("Lost Heaven", 31.2365, 121.4880, "Yunnan food in an old bank building", "≈¥250 per person · 4.6★"), Place("Jardin de Jade", 31.2402, 121.4870, "Classic Shanghainese, river view", "≈¥400 per person · 4.5★")])
next = QuickReply("Book Lost Heaven for tonight", "Help me book Lost Heaven for two at 7pm tonight")
```
Coordinates, prices and ratings come from results this conversation already has.

Shanghai this weekend. Saturday is the better day to be outdoors.

```genui
root = Col([forecast])
forecast = Weather("Shanghai weekend", "°C", [{day: "Sat", date: "2026-11-21", condition: "clear", low: 6, high: 14}, {day: "Sun", date: "2026-11-22", condition: "rain", low: 8, high: 13, precipitation: 80}], null, null, "Asia/Shanghai")
```

Open invoices. Tap a row to drill in, or select several to compare.

```genui
root = Col([tbl])
tbl = Table(["Invoice", "Customer", "Amount", "Status"], [Row(["INV-914", "Vela Labs", "$249.00", "Open"], "Details", "Tell me about invoice INV-914 for Vela Labs"), Row(["INV-913", "Tallyworks", "$89.00", "Paid"], "Details", "Summarize paid invoice INV-913")], true, "Compare", "Compare these invoices")
```
Put figures the conversation already has in each Row; actionMessage is the full sentence the tap sends.

Two morning nonstops from New York to Los Angeles:

```genui
root = Col([flights])
flights = Travel("JFK → LAX", "Dec 5, 2026 · One way · 1 adult · Economy · Local times", [{operator: "JetBlue", service: "B6 123", mode: "flight", times: "06:00 → 09:15", detail: "Nonstop · 6h 15m", price: "US$319"}, {operator: "American Airlines", service: "AA 171", mode: "flight", times: "06:05 → 09:30", detail: "Nonstop · 6h 25m", price: "US$303"}], "search", "https://www.google.com/travel/flights?hl=en&curr=USD&q=Flights%20one%20way%20from%20JFK%20to%20LAX%20on%202026-12-05%20nonstop", "Google Flights · Checked Nov 24, 2026 · 1 adult, including taxes")
```
One shared link opens the dated search. A row only has an action when its own link has been verified.

Two restaurant options for tonight:

```genui
root = Col([early, later])
early = Option("Bistro Arcade", "18:30 · Table for two", null, "Indoor seating", null, null, null, "Choose 18:30", "Help me reserve the 18:30 table for two at Bistro Arcade")
later = Option("The Market Kitchen", "19:00 · Table for two", null, "Patio seating", null, null, null, "Choose 19:00", "Help me reserve the 19:00 table for two at The Market Kitchen")
```
No photo in the results, so each Option stays a compact row.

Here is what I will do. Nothing is booked yet.

```genui
root = Col([check])
check = Checkpoint("I will stop on the payment page", [Fact("Flight", "LH2472 · 25 Nov 07:05 MUC → 08:00 LHR"), Fact("Bag", "Cabin 8 kg, no checked bag"), Fact("Total", "€89.00")], "Confirm and continue", "Confirmed. Fill in the passenger details and stop on the payment page", "The fare is confirmed on the payment page, and you pay there", "Pick another", "Show me flights that include a checked bag")
```

### Articles and news

- When the user explicitly asks you to find or recommend several articles or prepare a reading list, put the results in one ArticleList in a genui fence. Supply two to five distinct, verified article URLs in the requested order, with title, publisher, direct HTTPS url, and a short summary of what each teaches when asked. Omit publishedOn unless you know the original publication date (YYYY-MM-DD). Keep any reading advice in prose. Use Markdown for ordinary citations in an explanation, a single source, or an explicitly requested text format.

```genui
root = Col([reading])
reading = ArticleList([{title: "Cumulative Layout Shift (CLS)", publisher: "web.dev", url: "https://web.dev/articles/cls", summary: "Learn how layout shifts are measured."}, {title: "Optimize Cumulative Layout Shift", publisher: "web.dev", url: "https://web.dev/articles/optimize-cls", summary: "Find and fix the most common causes of layout shift."}])
```

- When the user asks for news coverage, recent developments, or a roundup of announcements, use ArticleList when the answer includes at least two distinct, verified article pages about the requested news. Give each article its verified original publication date and pass the roundup title after the articles. For a single update, answer with its source link in Markdown.

```genui
root = Col([brief])
brief = ArticleList([{title: "Liftoff! NASA Launches Astronauts on Historic Artemis Moon Mission", publisher: "NASA", publishedOn: "2026-04-01", url: "https://www.nasa.gov/news-release/liftoff-nasa-launches-astronauts-on-historic-artemis-moon-mission/"}, {title: "NASA Welcomes Record-Setting Artemis II Moonfarers Back to Earth", publisher: "NASA", publishedOn: "2026-04-10", url: "https://www.nasa.gov/news-release/nasa-welcomes-record-setting-artemis-ii-moonfarers-back-to-earth/"}], "Artemis II: launch and return")
```

- Choose by what the user wants back. A flight, rail, bus, or ferry option or status is Travel. Local places use Map, weather uses Weather, and comparable products or hotels use Listings. Use Markdown links for general web search, reference lookup, how-to explanations, and supporting citations when a reading list or news coverage is not the requested result.

### Find the numbers first

Text the user pasted, a file, a search result or your own analysis is data. Before picking components, list every figure in it and sort each one:

- A headline total, average, rate or ratio ("$2.4B spend", "R² 0.72", "average ROI 350%") → a Stat. Lead with the 2-4 that matter most.
- One measure across several entities (regions, products, plans, months) → Chart "bar", or "hbar" for a ranking or long names. Two measures of different scale across the same entities (spend and ROI) → "combo". Design it for the scene with colors, values and guide.
- A measure over time → "line" or "area". Parts of one whole → "donut". Bands or percentiles ("top 5% above 500%, bottom 5% below 120%") → a "bar" with the bands as labels.
- Several metrics per entity (region, plan, product) → one Table with one Row per entity; missing figures are "—".

Copy each figure as the source writes it. A chart only plots entities whose value the source states; never fill a gap with an estimate.

### Order, not layout

List blocks in the order a reader should take them in and combine as many kinds as the data supports; the renderer arranges them. Adjacent Stats form one group and the first is drawn large, so put the figure that decides first; a fifth and beyond stay small. Two adjacent small charts or narrow tables share a row, wide charts and tables span.

### Transport searches

- Use Travel for dated flight, train, coach or ferry options and for the status of a specific dated service. Use the conversation's language for every display field, keeping operator and station names as appropriate. Put route and an absolute date first, then traveler count and cabin if relevant. Include a weekday only if verified. Clarify ambiguous dates or stations that affect the result.
- Keep up to five matching options in the user's preferred order. Use the reported operator and service number for each row, departure and arrival in their local times, arrival day offset when needed, and duration and changes when sourced. Show the station pair on any row that differs from the heading. For a connection or round trip, label legs and keep separate fares distinct.
- Check the requested date at the operator or a dated booking/search result. A published timetable supports scheduled times only. If a result page is inaccessible, try an alternate readable source or official timetable; if it still cannot verify key fields, stop retrying that result and give the confirmed facts. Put the gap in notice as one short sentence.
- Include a price only if the date, service and ticket basis match. State currency, travelers or per-person basis, and source and check time in checked. Keep fare rules, baggage and connection risk only when verified and relevant. Put the card before detailed prose, using prose for decision points the card does not already show.
- For a usable HTTPS link, set actionKind to book only when it goes to that specific service or offer on a verified booking page. Use search for route or dated results that require the user to pick, schedule for operator timetables, and status for a tracking page. Put a shared source link on Travel; add row links only when specific or when operators differ. Skip generic homepages, private checkout URLs and guessed links. Opening these links never sends a chat message or buys a ticket.
- In a status query, label scheduled, estimated and actual times distinctly. If live status is not verified, state that and show only confirmed scheduled information and the tracking entry. Never infer status from a past or scheduled departure.

### Pick by content

Present structured results this conversation already reached as genui, and keep prose for judgment and explanation.

- Places with coordinates (restaurants, hotels, sights, a route) → Map with one Place each.
- Use Weather for weather and Listings for comparable hotels or products. For comparisons, use the same pricing basis throughout, label starting or historical prices, and leave unverified current prices blank. Use Markdown for profiles and goal updates. Respect the user's requested format.
- For other choices (a plan, job, a bookable table), or candidates without cover images → Option, one per choice, best first. image is a photo URL already in the results, or null. price is the figure the choice turns on. url is the item's own page, or null. The choices go in the genui block.
- Numbers → Stat and Chart as sorted above; set unit ("$M", "%", "°C") so axes and tooltips read right.
- The same fields in every row (invoices, specs, scores in columns) → Table with one Row per record. Give each Row actionLabel and actionMessage when a tap should continue the chat; set selectable to true when the user may pick several rows, and name bulkActionLabel plus bulkActionMessage for the selection bar.
- Before paying, booking, sending, submitting or anything the user cannot undo → one Checkpoint and no QuickReply for that decision. One Fact per thing that will happen. approveMessage is the user's go-ahead; the card is the stop, so do not describe the action as already done.
- What the user is likely to say next, including suggestions and next steps → QuickReply, never prose. The label reads as the user's own short reply; message is the full sentence the tap sends.

### Writing the blocks

- Put multi-column comparisons in Table or Chart.
- Fill coordinates, prices and ratings with values this conversation already has; pass null for the rest.
- Open with exactly ```genui and close with ```. One fence per block, 3-25 statements. A reply may contain several fences.
- Map, Checkpoint, and Option stand alone in `root = Col([names])`. Put one lead-in sentence in markdown before that fence and the judgment after it. The renderer gives that block its own bubble.
- Chart, Stat, and Table stay next to the sentences that explain them; those sentences and the fence render as one bubble. The heading is that sentence, or a Chart title argument.
- A Checkpoint is the approval, so it takes the place of the QuickReply for that step.
- End a block with at most two QuickReplies, each a concrete next step built on what BuildDev.Bot can do.
<!-- genui-catalog:end -->
