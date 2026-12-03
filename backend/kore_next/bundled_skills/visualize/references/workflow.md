以下是原始工作方法和示例。工具名称、运行环境和交付方式以本 Skill 的 BuildDev.Bot 入口及当前连接为准。

## Composition
Choose the smallest composition that answers the request.

- Add only the controls the creator asked for; search, filter, and reset controls belong only when
  requested. Prefer interaction detail over permanent toolbars, repeated legends, or stacked panels.
- Put key values on the chart marks, axes, or in a single short summary line, and treat maxima as
  ceilings, not targets. Add KPI rows, status cards, or secondary fact grids only when they carry the
  answer.
- Keep filters, selections, and other presentation-only interactions local to the fragment. Make the
  first render useful before any input changes.

### UI mockups

- "In the widget" means this in-conversation visualization, not a widget inside the depicted product.
- Match the depicted product's own chrome, navigation, typography, colors, and content, using context
  already in the conversation rather than searching the project.
- Inside a mockup, define root-scoped, product-specific colors, typography, surfaces, and controls
  rather than the host visualization CSS variables or utility classes (for example `--card`,
  `--font-size-base`, `.card`, `.btn`). This rule overrides all other visualization guidance.
- Keep only the surrounding conversation surface transparent. Give product windows, cards, menus, and
  popovers opaque backgrounds, and stack overlays above the product content.
- Follow the host's active appearance with product-specific `light-dark(<light>, <dark>)` colors
  unless a fixed theme is requested. Frame a component, dialog, or mobile screen as a compact product
  surface; render a desktop window or full page at full width without an extra visualization card.

### Graphs and plots

- Use D3 for data-rich Cartesian or statistical plots and handwritten SVG for simple, directly
  labeled values. Load the version-pinned approved-CDN script
  `https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js`.
- Render the figure, legend, and subplots directly on the transparent host surface. Frame only the
  SVG plot area, leaving charts unwrapped by `.card`, rounded panels, filled backgrounds, or shadows.
- Give the figure one concise visible title and label axes with quantities and units. Size every SVG
  from its own measured container, redraw with `ResizeObserver`, reserve at least 64px for the y
  axis, and keep the `viewBox` at its measured width rather than scaling a fixed one down.
- Prefer `--viz-series-1` through `--viz-series-6` for chart series and `--foreground`/`--border` for
  neutrals, drawing colors from these tokens rather than literals or fallbacks. Give SVG labels
  `fill: var(--foreground)` and keep visible text at least 11 screen pixels. At 360px show at most
  four x ticks and stack panels.
- Share one root-relative, pointer-transparent tooltip; interpolate each visible series at the cursor
  x and show one aligned marker and tooltip row per series. Verify real marks, tooltip behavior, and
  light and dark themes at 736px and 360px before responding (and 1,024px for wide layouts).

### Maps

- Let the map dominate; use at most one compact selection/detail area and only requested controls.
- Project published GeoJSON/TopoJSON or sourced longitude/latitude with `d3-geo` rather than
  hand-drawn outlines. Include the verified geometry in the final fragment and open it before
  replying to fix blank basemaps, failed imports, missing labels, or unprojected points.

## Layout and accessibility
- Use semantic HTML, native keyboard-accessible controls, and concise labels. Keep the native tab
  order, browser/utility focus styles, and native controls as they come.
- Keep the top-level surface transparent and unframed and fill the available conversation width.
  Design for ~736px (up to ~1,024px in wide mode) and reflow down to ~320px by stacking or wrapping.
  Keep the layout flexible: let content fit without fixed outer widths, horizontal overflow, internal
  scrolling, `position: fixed`, or viewport-height layouts, and it stays free of overlap or clipping.
- Give every SVG, canvas, and widget a concise screen-reader summary via a role and accessible name,
  SVG `<title>`/`<desc>`, fallback text, or an `.sr-only` heading.

## Color and theme
- Make every fill, stroke, text, border, shadow, chart, and canvas color theme-aware, drawn from the
  theme variables rather than hardcoded light/dark palettes (white panels, off-white backgrounds,
  black text, Tailwind color literals).
- Available theme variables include `--background`, `--foreground`, `--card`, `--card-foreground`,
  `--popover`, `--popover-foreground`, `--primary`, `--primary-foreground`, `--secondary`,
  `--secondary-foreground`, `--muted`, `--muted-foreground`, `--accent`, `--accent-foreground`,
  `--destructive`, `--border`, `--input`, `--ring`, and `--viz-series-1`…`--viz-series-6`. Use
  `currentColor` inside SVG. Resolve theme colors before passing them to canvas or chart APIs that
  cannot parse CSS variables, and redraw when the theme changes.
- Use `--viz-series-1` for one measure or active state; use the other series tokens only for
  important persistent category identity. Keep values, axis text, and direct labels in `--foreground`
  or `--muted-foreground`, and keep chart grids and inactive structure thin and neutral.
