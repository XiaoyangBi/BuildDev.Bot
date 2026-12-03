以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## Axis & scope
A canvas is one set of screens running along **one axis**. Only a full prototype nests two: modules outside, and inside each module the axis that tells its story.

| Ask | Axis | Screen names |
| --- | --- | --- |
| Full prototype | module → page / step / state | `01 Home` |
| One flow | flow step | `03 Confirm payment` |
| One screen's behavior | state | `02 Empty` |
| Layouts for one page | variant | `B Compact` |
| A change | version | `Before` / `After` |
| Phone vs desktop | surface | `Phone` / `Desktop` |
| A gesture or transition | moment | `m2 Expanding` |

Often the axis is outcomes rather than pages: `01 Start game / 02 In play / 03 Challenge won / 04 Challenge lost`.

**Scope follows the ask.** Pointed at something specific — draw exactly that; one screen is a valid canvas. Vague, or just "a prototype" — means every screen needed to understand it.

Outline first, then build every line of it. When the axis is modules, that means each nav entry or major function module, and inside it only the screens that change the story. One-screen tools and linear flows stay flat — do not invent a module tier. Compress an overgrown group out loud, in its description.

## Screens
Each screen shows its real domain machinery, not a generic list-and-card shell: player controls for media, a streak grid for habits, cart and coupons for commerce.

If the user pointed at a design or variant this turn, read that source and copy its visual tokens exactly across every screen — no homage, no nearby hue. Otherwise prefer serif + sans pairings and a restrained palette, and avoid generic purple-gradient AI chrome.

Use `dark="{{ true }}"` / `keyboard="{{ true }}"` on `IOSDevice` when the scene needs them; set `tabTitle` / `url` or `title` on web/Mac frames when helpful. Local files under `/workspace` load in the canvas — reference them by absolute path (`/workspace/media/images/…`, `/workspace/media/videos/…`); the host rewrites those paths at render time.

## Labels
Annotate unless the ask says otherwise. Every tier — canvas, group, screen — carries the same three parts: a marker, a name, and a line of context (how you got here, what just happened). Drop the context line when the name already says it: `04 Payment failed` earns one, `B Compact` does not.

Depth follows the axis. A short one-axis canvas needs only its own header and screen labels; add group headers once the list runs long or the axis nests two levels. `SECTION · 01` is the module default — otherwise mark the tier with the axis you actually picked, `STATE · 02`, `VARIANT · B`, or nothing at all.

Give each label block a `min-height` with `justify-content: flex-end`, so one talkative caption cannot shove its frame out of line.

**Tag every screen column with `data-screen="…"`** matching its printed label — `01 Start game`, `02 Empty`, `Before`. One file holds many screens, and a CSS path alone cannot separate two screens built from the same markup (empty vs filled, win vs lose, before vs after). The comment locator carries this value back to you.

## Iteration
- Follow-ups edit the existing page file(s) in place.
- Add another `.dc.html` for a separate flow/page.
- **Prototype comments** arrive as a `<selected_elements file="/workspace/design/prototypes/name.dc.html">` block, one numbered line per picked node carrying `screen="…"` (when the column is tagged), `selector="…"`, `tag`, and any `id` / `class` / `text`. Edit only that screen and element; do not regenerate the canvas.
