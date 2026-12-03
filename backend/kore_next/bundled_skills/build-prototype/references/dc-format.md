# Design Component (`.dc.html`) format

Prototype files are **Design Components** (`.dc.html`). The Creator host injects their
`<x-dc>` body into a built-in dc-runtime; you do not ship `support.js`.

## Shell

```html
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body>
<x-dc>
  <helmet>
    <meta name="design_doc_mode" content="canvas">
    <!-- optional Google Fonts links + page CSS -->
  </helmet>

  <!-- canvas body -->
</x-dc>

<!-- optional logic -->
<script type="text/x-dc" data-dc-script data-props='{"showKeyboard":{"editor":"boolean","default":false,"tsType":"boolean"}}'>
class Component extends DCLogic {
  renderVals() {
    return {
      showKeyboard: this.props.showKeyboard ?? false,
      true: true,
    };
  }
}
</script>
</body>
</html>
```

Notes:

- Outer `<!DOCTYPE html>` is fine; the host parses `<x-dc>` and the `data-dc-script` block.
- `design_doc_mode=canvas` is required so the panel uses canvas layout/background.
- The page colour goes on `body` inside `<helmet>`, and **only** there. The board is
  `width:max-content`, so a board narrower than the panel leaves gutters; a background on
  the outer board `<div>` paints only the board and the gutters show a different colour —
  two visible layers of background. One surface, one colour.
- Keep a stub `<script src="./support.js">` out of your file — the host viewer already boots
  the runtime. Including it is harmless only if the host strips it; prefer omitting it.

## Canvas body

Typical layout: document header, then one block per module — a `SECTION · NN` header followed by
a horizontal row of framed screens, each screen's number/title/description above its frame. The
example below shows that shape; `SKILL.md` → Axis & scope says when to depart from it.

Pick the host-provided frame for the product surface:

| Surface | Component | Import | Default `hint-size` |
|---------|-----------|--------|---------------------|
| Mobile app | `IOSDevice` | `./ios-frame.jsx` | `402px,874px` |
| Desktop web / PC browser | `ChromeFrame` | `./chrome-frame.jsx` | `1280px,800px` |
| Mac desktop app | `MacFrame` | `./mac-frame.jsx` | `1024px,640px` |

Mobile example:

```html
<!-- No background here: <helmet> already painted body. See Notes above. -->
<div style="min-height:100vh;padding:72px 80px 120px;…">
  <div>…document header: kicker + product name + promise…</div>

  <div style="margin-bottom:88px;">
    <!-- level 1: the module -->
    <div style="margin-bottom:36px;">
      <div style="font-family:'IBM Plex Mono',monospace;font-size:11px;letter-spacing:.18em;…">SECTION · 01</div>
      <div style="display:flex;align-items:baseline;gap:20px;">
        <div style="font-size:24px;…">Primary navigation</div>
        <div style="font-size:14px;…">Main entry points and core screens of the app.</div>
      </div>
      <div style="height:1px;background:#D6D0C4;margin-top:20px;"></div>
    </div>

    <div style="display:flex;gap:72px;flex-wrap:wrap;align-items:flex-start;">
      <div data-screen="01 Home" style="display:flex;flex-direction:column;width:402px;">
        <!-- level 2: this screen. min-height + flex-end aligns every frame in the row.
             data-screen is the id a prototype comment reports back. -->
        <div style="min-height:76px;display:flex;flex-direction:column;justify-content:flex-end;gap:6px;margin-bottom:18px;">
          <div style="display:flex;align-items:baseline;gap:10px;">
            <span style="font-family:'IBM Plex Mono',monospace;font-size:12px;…">01</span>
            <span style="font-size:15px;font-weight:600;">Home</span>
          </div>
          <div style="font-size:13px;line-height:1.6;…">Default landing screen — today's overview and primary actions.</div>
        </div>
        <x-import
          component-from-global-scope="IOSDevice"
          from="./ios-frame.jsx"
          hint-size="402px,874px">
          <div style="height:100%;background:#FAF8F4;padding:62px 0 0;…">
            <!-- screen UI -->
          </div>
        </x-import>
      </div>
    </div>
  </div>
</div>
```

Desktop web example:

```html
<x-import
  component-from-global-scope="ChromeFrame"
  from="./chrome-frame.jsx"
  tabTitle="Analytics"
  url="https://app.example.com/dashboard"
  hint-size="1280px,800px">
  <div style="height:100%;padding:32px;box-sizing:border-box;">
    <!-- web app UI -->
  </div>
</x-import>
```

Mac app example:

```html
<x-import
  component-from-global-scope="MacFrame"
  from="./mac-frame.jsx"
  title="Notes"
  hint-size="1024px,640px">
  <div style="height:100%;padding:24px;box-sizing:border-box;">
    <!-- Mac app UI -->
  </div>
</x-import>
```

## `IOSDevice` props

| Prop | Type | Meaning |
|------|------|---------|
| `dark` | boolean | Dark status bar / home indicator |
| `keyboard` | boolean | Show iOS keyboard chrome at bottom |
| `title` | string | Optional large nav title (usually omit; draw your own chrome) |
| `hint-size` | `"402px,874px"` | Placeholder size while loading (always set) |

Bind dynamic props with `{{ expr }}`, where `expr` comes from `renderVals()`:

```html
<x-import … keyboard="{{ showKeyboard }}" dark="{{ true }}">
```

Expose literals via `renderVals()` (`true: true`) when you need `{{ true }}`.

## `ChromeFrame` props

| Prop | Type | Meaning |
|------|------|---------|
| `tabTitle` | string | Active browser tab label |
| `url` | string | Address bar text |
| `hint-size` | `"1280px,800px"` | Placeholder size while loading (always set) |

## `MacFrame` props

| Prop | Type | Meaning |
|------|------|---------|
| `title` | string | Centered window title in the title bar |
| `hint-size` | `"1024px,640px"` | Placeholder size while loading (always set) |

## Expressions

- Text: `{{ name }}`
- Attributes: `keyboard="{{ showKeyboard }}"`
- Logic class must extend `DCLogic` and implement `renderVals()`.

## Multiple pages

Each `.dc.html` under `/workspace/design/prototypes/` is a separate host page. You choose the
basename. Prefer keeping screens inline in one page file unless a second page is clearly
a different flow.

## Assets

- Local files under `/workspace` render in the canvas: the host rewrites `src` / `href` / `poster` /
  `srcset` / CSS `url()` to sandbox URLs before injecting the page. Absolute paths are unambiguous
  (`/workspace/media/images/<asset-id>/prepared.png`); relative paths resolve against the
  `.dc.html` file's own directory.
- Inline SVG, CSS gradients, emoji/glyph icons, and data URIs need no rewrite and work as-is.
