以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## Pinned traits (a sibling of an existing Design)
An instruction with a `pinned=` block and a `derive-from=` line asks for a **sibling**: a
different page from the same brand. Not a revision — the normal pipeline runs in full (Reference
search, structure, image generation, copy, Finalize Design) under these hard constraints:

- `palette`: the four hex values are the colour tokens; tints and shades derive from them; no
  other hue family enters. References are translated into this palette, never their own colours.
- `dominant` (pinned instead of a palette): that colour covers the most area in this Design too
  — the ground when it carries a hue, otherwise the accent; the other colours are this Design's
  own, and the source's accent never becomes the colour that covers the page.
- `material`, `imagery`, `motif`: kept as stated; the image art direction is written from them
  and the palette, so the hero belongs to the same world as the source's — a different subject,
  angle or moment.
- `voice`: match the register of the headlines quoted in `source summary=` with new lines; never
  reuse them.

Everything not pinned is this Design's own call and should differ from the source: type families
and scale, radius, rhythm and density, the first screen's hierarchy, the hero treatment, the
navigation and control forms. The `source summary=` block (first section, nav items, section
order) is the list of things not to repeat. Do not open the `derive-from` file or extract its
traits: the pinned block and the summary carry everything a sibling takes from the source, and a
worker that reads the source tends to copy its screen.

Images: exactly one — this Design's hero, in the pinned treatment and palette, in whichever scene
the composition calls for. Other imagery comes from the `reuse-assets=` paths, placed as they
are, or is left out. Finalize with `--material`, `--motif`, `--imagery` and `--brief` from the
pinned block, this Design's own `--layout` and `--style-expression-score`, and
`--derived-from "<the derive-from path>" --action <the instruction's action> --kind sibling`.

## Reference Axes
Commit `style_expression_score` before searching for references.

### `style_expression_score`

`style_expression_score` measures how completely the direction commits to the brief's own visual
world. It controls composition, typography, shape, material, imagery, and purposeful motion. It
does not change the product, user task, required capability, or interaction complexity.

`style_expression_score` runs from `0.0` to `1.0`:

- `0.0`: a visually appealing design built to get the job done. Colour, type, and imagery serve
  the task inside a composition users read at once.
- `1.0`: the boldest, most committed version of THIS brief's own world — maximal within its
  concept, unusual composition, experimental without losing usability. High expression means
  committing harder to the concept and to the Reference's own intensity.

Use a value from `0.5` to `1.0`.

Honor an explicit value from `0.5` to `1.0`. Otherwise commit a value that rises with how much
of the experience the brief gives the visual world to carry. Use `0.70` when the brief says nothing
about its visual world.
