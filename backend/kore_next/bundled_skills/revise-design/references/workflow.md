以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## 4. Axes and their built-in options
An axis is one group of properties that vary together while every other group stays identical to
the source file.

| Axis | Varies | Stays fixed | Options come from |
|---|---|---|---|
| **layout** | the layout pattern, section order and placement, grid, size hierarchy, spacing scale, primary-action position | palette, type families and weights, imagery, copy, section set | the five layout patterns below |
| **palette** | color tokens, type family and weight mood, texture and material cues | layout pattern, section order and placement, imagery, copy, section set | three palettes written as four hex values each (ground, ink, accent, secondary), derived from the source tokens in the requested direction |
| **expression** | `style_expression_score` in the requested direction: decoration density, type-size contrast, motion cues, texture strength | layout pattern, section order and placement, palette hue family, imagery, copy, section set | `style_expression_score` values within 0.5–1.0 |
| **imagery** | hero and supporting images, image treatment | layout pattern, placement, palette, type, copy | — (handled as **point**: replace the named image) |

Properties pinned by the brief (§2) are removed from "Varies" for that project.

The five layout patterns (this Skill's own vocabulary; the design batch no longer classifies pages
this way, so the source's pattern is read from the page itself):

- `centered-minimal` — one centered focus, low information density, generous surrounding space;
- `dense-dashboard` — dense data, tables, metrics, filters, controls, or operational information;
- `fullscreen-immersive` — a full-screen canvas, map, 3D view, media surface, or spatial experience;
- `split-asymmetric` — two primary regions with an unequal main-and-supporting relationship;
- `strict-grid` — cards, catalogs, content collections, or repeated modules organized by a firm grid.

Message cues per axis: layout — scattered, crowded, nothing stands out, can't find the action,
"the layout is off", "like a magazine"; palette — cold, warm, cute, serious, dark, dull, "livelier
colors", "don't like the colors"; expression — simpler, cleaner, calmer, quieter (down) /
livelier, bolder, more fun, more energy (up). "Livelier" alone names palette when it follows a
color word and expression otherwise.
