#!/usr/bin/env python3
"""Design DNA: the checkable identity of one Design, stored inside its HTML.

A Design's DNA is a small JSON object with two kinds of fields:

- computed fields, derived from the file's CSS by this module (``palette``, ``colors``,
  ``fonts``, ``radius``, ``shadow_levels``, ``structure``);
- declared fields, stated by the worker that made the Design and validated here
  (``brief``, ``layout_type``, ``style_expression_score``, ``material``, ``motif``,
  ``imagery``);
- lineage, for a derived Design (``derived_from``, ``action``, ``kind``): which file it came
  from and whether it is a ``version`` of it (one edit) or a ``sibling`` (a batch under the
  same mood) — the gallery stacks and groups by it; never inherited from the source;
- the verdict ``check_dna.py`` writes after a check (``kept``, ``changed``: trait names).

It lives in the HTML as an inert block that browsers ignore:

    <script type="application/json" id="BuildDev.Bot-design-dna">{...}</script>

so it travels with the file into favorites, downloads and remixes. ``finalize_design.py``
(builddev-bot-frontend-design) writes it when a Design is finished; ``extract_dna.py`` and
``check_dna.py`` (revise-design) read, backfill and compare it.

Two identical copies of this module exist, one beside each of those scripts, so that neither
Skill reaches into the other's directory; the block is one format, so a change to this file is
made in both copies (a test keeps them byte-equal).

Standard library only; static analysis of the text, no rendering.
"""
from __future__ import annotations

import colorsys
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

DNA_VERSION = 1
BLOCK_ID = "BuildDev.Bot-design-dna"
BLOCK_RE = re.compile(
    r"[ \t]*<script\s+type=[\"']application/json[\"']\s+id=[\"']" + BLOCK_ID + r"[\"']\s*>"
    r"(.*?)</script>[ \t]*\n?",
    re.IGNORECASE | re.DOTALL,
)
LAYOUT_TYPES = ("strict-grid", "split-asymmetric", "centered-minimal", "fullscreen-immersive", "dense-dashboard")
DECLARED_FIELDS = ("brief", "layout_type", "style_expression_score", "material", "motif", "imagery")
# Lineage: where a derived Design came from and what made it. Not a trait — never inherited from
# the source (a version's ``derived_from`` is its own) and never reported as missing on a first
# Design. The gallery reads it to stack versions on their source and to group siblings into a batch.
# ``batch`` names the fanout run a first Design was made in, so a later batch of directions is
# shown apart from the first even when nothing else landed between them.
LINEAGE_FIELDS = ("derived_from", "action", "kind", "batch")
BATCH_RE = re.compile(r"[A-Za-z0-9_.:-]{1,80}")
ACTIONS = ("warmer", "night", "quiet", "bolder", "point", "axis:layout", "axis:palette", "axis:expression",
           "neighbors", "wildcard")
KINDS = ("version", "sibling")
# Verdict: what ``check_dna.py`` found kept and changed, written into the result after a check.
VERDICT_FIELDS = ("kept", "changed")
PALETTE_ROLES = ("ground", "ink", "accent", "secondary")

HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b")
RULE_RE = re.compile(r"([^{}]+)\{([^{}]*)\}")
CUSTOM_PROP_RE = re.compile(r"(--[A-Za-z0-9_-]+)\s*:\s*([^;}]+)")
FONT_RE = re.compile(r"font-family\s*:\s*([^;}]+)", re.IGNORECASE)
RADIUS_RE = re.compile(r"border(?:-[a-z]+-[a-z]+)?-radius\s*:\s*([^;}]+)", re.IGNORECASE)
SHADOW_RE = re.compile(r"box-shadow\s*:\s*([^;}]+)", re.IGNORECASE)
LENGTH_RE = re.compile(r"(-?\d*\.?\d+)(px|rem|em|%)")
# system-stack aliases carry no identity of their own; a CJK face or a generic class keyword does
SYSTEM_FONTS = {
    "system-ui", "ui-serif", "ui-sans-serif", "ui-monospace", "ui-rounded", "-apple-system",
    "blinkmacsystemfont", "segoe ui", "roboto", "helvetica", "helvetica neue", "arial", "inherit", "initial",
    "unset", "emoji", "math", "apple color emoji", "segoe ui emoji", "segoe ui symbol", "noto color emoji",
    "sans", "liberation sans", "dejavu sans", "courier new", "menlo", "consolas", "monaco", "sfmono-regular",
}
GENERIC_CLASSES = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "fangsong"}
GENERIC_FONTS = SYSTEM_FONTS | GENERIC_CLASSES
GROUND_NAMES = ("ground", "background", "bg", "surface", "paper", "canvas", "page", "base")
INK_NAMES = ("ink", "text", "foreground", "fg", "on-surface", "body")
ACCENT_NAMES = ("accent", "primary", "brand", "highlight", "cta")
SECONDARY_NAMES = ("secondary", "support", "muted", "sub", "tertiary")
SECTION_TAGS = {"section", "main", "header", "footer", "nav", "article", "aside", "dialog", "form"}


class DnaError(ValueError):
    """Bad DNA input (declared field out of contract, unreadable file)."""


# --------------------------------------------------------------------------- reading

class _CssCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.css: list[str] = []
        self.inline: list[str] = []
        self.sections: list[str] = []
        self._stack: list[str] = []
        self._anon: Counter[str] = Counter()

    def handle_starttag(self, tag, attrs):
        attrs_d = {k: (v or "") for k, v in attrs}
        self._stack.append(tag)
        if attrs_d.get("style"):
            self.inline.append(attrs_d["style"])
        if tag in SECTION_TAGS:
            ident = attrs_d.get("id") or ""
            if not ident:
                cls = " ".join(sorted(attrs_d.get("class", "").split()))
                ident = f"{tag}.{cls}" if cls else tag
                self._anon[ident] += 1
                ident = f"{ident}#{self._anon[ident]}"
            self.sections.append(ident)

    def handle_endtag(self, tag):
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i] == tag:
                del self._stack[i:]
                break

    def handle_data(self, data):
        if self._stack and self._stack[-1] == "style":
            self.css.append(data)


def read_block(html: str) -> dict[str, Any] | None:
    """The DNA block already in ``html``, or None when there is none or it is unreadable."""
    match = BLOCK_RE.search(html)
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def strip_block(html: str) -> str:
    return BLOCK_RE.sub("", html)


def write_block(html: str, dna: dict[str, Any]) -> str:
    """``html`` with exactly one DNA block, placed before ``</body>`` when there is one."""
    html = strip_block(html)
    payload = json.dumps(dna, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    payload = payload.replace("<", "\\u003c")  # never close the script element early
    block = f'<script type="application/json" id="{BLOCK_ID}">{payload}</script>\n'
    close = re.search(r"</body\s*>", html, re.IGNORECASE)
    if close:
        return html[: close.start()] + block + html[close.start():]
    return html.rstrip("\n") + "\n" + block


# --------------------------------------------------------------------------- colours

def normalize_hex(value: str) -> str | None:
    """``#rgb``/``#rgba``/``#rrggbb``/``#rrggbbaa`` → ``#rrggbb`` lowercase; None for other text."""
    value = value.strip().lower()
    if not HEX_RE.fullmatch(value):
        return None
    digits = value[1:]
    if len(digits) in (3, 4):
        digits = "".join(ch * 2 for ch in digits[:3])
    return "#" + digits[:6]


def _hls(hex6: str) -> tuple[float, float, float]:
    r, g, b = (int(hex6[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)


def _from_hls(h: float, l: float, s: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, min(max(l, 0.0), 1.0), min(max(s, 0.0), 1.0))
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def hue_distance(a: str, b: str) -> float:
    """Degrees between two colours' hues (0–180)."""
    ha, hb = _hls(a)[0] * 360, _hls(b)[0] * 360
    d = abs(ha - hb) % 360
    return min(d, 360 - d)


def _split_rules(css: str) -> list[tuple[str, str]]:
    """(selector, declarations) pairs; nested blocks are unwrapped innermost-first."""
    rules: list[tuple[str, str]] = []
    text = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    for _ in range(6):
        found = False
        for match in RULE_RE.finditer(text):
            found = True
            selector = match.group(1).strip().split("}")[-1].strip()
            if selector and not selector.startswith("@"):
                rules.append((selector, match.group(2)))
        text = RULE_RE.sub(" ", text)
        if not found:
            break
    return rules


def _resolve_vars(value: str, props: dict[str, str], depth: int = 0) -> str:
    if depth > 4 or "var(" not in value:
        return value

    def repl(match):
        name = match.group(1).strip()
        fallback = (match.group(2) or "").strip()
        return props.get(name, fallback or "")

    return _resolve_vars(re.sub(r"var\(\s*(--[A-Za-z0-9_-]+)\s*(?:,\s*([^()]*))?\)", repl, value), props, depth + 1)


def _role_from_props(props: dict[str, str], names: tuple[str, ...]) -> str | None:
    """A palette role read from custom properties whose name carries one of ``names``."""
    for name in names:
        for key, value in props.items():
            k = key[2:].lower()
            if k == name or k.startswith(name + "-") or k.endswith("-" + name) or f"-{name}-" in k:
                color = normalize_hex(_resolve_vars(value, props))
                if color:
                    return color
    return None


def derive_palette(css_text: str, props: dict[str, str], colors: Counter[str]) -> dict[str, str]:
    """ground / ink / accent / secondary from custom properties first, frequency second."""
    palette: dict[str, str | None] = {
        "ground": _role_from_props(props, GROUND_NAMES),
        "ink": _role_from_props(props, INK_NAMES),
        "accent": _role_from_props(props, ACCENT_NAMES),
        "secondary": _role_from_props(props, SECONDARY_NAMES),
    }
    body_bg = body_fg = None
    for selector, decls in _split_rules(css_text):
        if re.fullmatch(r"(html\s*,\s*)?body|body\s*,\s*html|:root\s*,\s*body", selector.strip()):
            for prop, value in re.findall(r"([a-z-]+)\s*:\s*([^;]+)", decls, flags=re.IGNORECASE):
                color = normalize_hex(_resolve_vars(value.strip(), props).split()[0] if value.strip() else "")
                if prop.lower() in ("background", "background-color") and color:
                    body_bg = color
                if prop.lower() == "color" and color:
                    body_fg = color
    palette["ground"] = palette["ground"] or body_bg
    palette["ink"] = palette["ink"] or body_fg

    ranked = [c for c, _ in colors.most_common()]
    used = {v for v in palette.values() if v}

    def pick(pred, key):
        best = None
        for color in ranked:
            if color in used or not pred(color):
                continue
            score = key(color)
            if best is None or score > best[0]:
                best = (score, color)
        return best[1] if best else None

    if not palette["ground"]:
        palette["ground"] = pick(lambda c: _hls(c)[1] >= 0.72, lambda c: colors[c] * (1 + _hls(c)[1])) or pick(
            lambda c: True, lambda c: _hls(c)[1])
        used.add(palette["ground"] or "")
    if not palette["ink"]:
        palette["ink"] = pick(lambda c: _hls(c)[1] <= 0.35, lambda c: colors[c] * (1.4 - _hls(c)[1])) or pick(
            lambda c: True, lambda c: -_hls(c)[1])
        used.add(palette["ink"] or "")
    if not palette["accent"]:
        palette["accent"] = pick(lambda c: _hls(c)[2] >= 0.35 and 0.18 <= _hls(c)[1] <= 0.82,
                                 lambda c: _hls(c)[2] * (1 + min(colors[c], 12) / 12))
        used.add(palette["accent"] or "")
    if not palette["secondary"]:
        palette["secondary"] = pick(lambda c: _hls(c)[2] >= 0.12 and 0.15 <= _hls(c)[1] <= 0.85,
                                    lambda c: colors[c] * (0.5 + _hls(c)[2])) or pick(lambda c: True, lambda c: colors[c])
    return {role: palette[role] or "" for role in PALETTE_ROLES}


def dominant_role(palette: dict[str, str]) -> str:
    """The role whose colour covers the most area and reads as the Design's colour.

    A chromatic ground (a saturated blue, a deep green, a warm terracotta) is what a viewer
    names as the colour of the page; a neutral ground (cream, white, near-black) leaves that to
    the accent. "Dominant" is therefore the ground when it carries a hue, else the accent.
    """
    ground = palette.get("ground") or ""
    if normalize_hex(ground):
        r, g, b = (int(ground[i:i + 2], 16) / 255 for i in (1, 3, 5))
        chroma = max(r, g, b) - min(r, g, b)  # HLS saturation misleads on very light colours
        _, l, _ = _hls(ground)
        if chroma >= 0.06 and 0.10 <= l <= 0.88:
            return "ground"
    return "accent" if normalize_hex(palette.get("accent") or "") else "ground"


def dominant_color(palette: dict[str, str]) -> str:
    return palette.get(dominant_role(palette)) or ""


def derive_variant(palette: dict[str, str], direction: str) -> dict[str, str]:
    """A palette moved from ``palette`` in one direction: ``dark``, ``warm`` or ``cool``.

    dark: ground and ink swap lightness bands, accent keeps its hue one step lighter, secondary
    desaturates a little. warm/cool: a move a viewer notices — chromatic colours rotate up to
    40° toward orange (warm) or blue (cool) and gain saturation, near-neutrals take on that
    tint outright, and the ink leans brown (warm) or slate (cool); lightness stays so the
    contrast of the source survives.
    """
    out: dict[str, str] = {}
    if direction == "dark":
        for role in PALETTE_ROLES:
            h, l, s = _hls(palette[role])
            if role == "ground":
                out[role] = _from_hls(h, 0.10 + 0.04 * (1 - l), min(s, 0.35))
            elif role == "ink":
                out[role] = _from_hls(h, 0.90, min(s, 0.25))
            elif role == "accent":
                out[role] = _from_hls(h, min(l + 0.08, 0.68), s)
            else:
                out[role] = _from_hls(h, min(max(l, 0.45), 0.62), s * 0.85)
        return out
    target = 28 / 360 if direction == "warm" else 215 / 360
    steps = {"ground": 32, "ink": 30, "accent": 25, "secondary": 30}  # degrees of hue rotation; the ground carries the identity, so it turns least
    for role in PALETTE_ROLES:
        h, l, s = _hls(palette[role])
        delta = (target - h + 0.5) % 1.0 - 0.5
        if s < 0.15:
            # a near-neutral takes the tint outright: cream / warm grey, or cool slate
            nh, ns = target, (0.22 if l > 0.5 else 0.16)
        else:
            step = steps[role] / 360
            nh = h + max(-step, min(step, delta))
            ns = min(s + 0.12, 1.0)
        if role == "ink":
            ns = min(ns, 0.30)
        out[role] = _from_hls(nh, l, ns)
    return out


# --------------------------------------------------------------------------- fonts / shape

def _families(decl: str) -> list[str]:
    """Named faces in a font-family stack, then the generic class keyword that closes it.

    System-stack aliases are skipped; a CJK face (PingFang SC, Noto Serif SC) counts as a named
    face, and the closing class keyword (serif / sans-serif / monospace) is kept as a family of its
    own so a stack of nothing but system faces still says whether the page is serif or sans.
    """
    fams: list[str] = []
    classes: list[str] = []
    for fam in decl.split(","):
        fam = fam.strip().strip("'\"").lower()
        if not fam or fam.startswith("var(") or fam.startswith("--") or fam in SYSTEM_FONTS:
            continue
        if fam in GENERIC_CLASSES:
            if fam not in classes:
                classes.append(fam)
            continue
        fams.append(fam)
    return fams + classes


def derive_fonts(css_text: str, props: dict[str, str]) -> dict[str, Any]:
    display = body = None
    families: Counter[str] = Counter()
    for selector, decls in _split_rules(css_text):
        for decl in FONT_RE.findall(decls):
            fams = _families(_resolve_vars(decl, props))
            if not fams:
                continue
            families[fams[0]] += 1
            sel = selector.lower()
            if body is None and re.search(r"(^|[\s,])(html|body|:root)($|[\s,{])", sel):
                body = fams[0]
            if display is None and re.search(r"(^|[\s,>+~])(h1|h2|\.hero|\.display|\.title|\.headline)\b", sel):
                display = fams[0]
    for name in ("--font-display", "--font-heading", "--display-font", "--heading-font", "--font-title"):
        if display is None and name in props:
            fams = _families(_resolve_vars(props[name], props))
            display = fams[0] if fams else None
    for name in ("--font-body", "--body-font", "--font-text", "--font-sans", "--font-base"):
        if body is None and name in props:
            fams = _families(_resolve_vars(props[name], props))
            body = fams[0] if fams else None
    ranked = [f for f, _ in families.most_common()]
    body = body or (ranked[0] if ranked else None)
    display = display or next((f for f in ranked if f != body), body)
    return {"display": display, "body": body, "families": sorted(families)}


def _to_px(token: str) -> int | None:
    match = LENGTH_RE.fullmatch(token.strip())
    if not match:
        return None
    number, unit = float(match.group(1)), match.group(2)
    if unit == "px":
        return round(number)
    if unit in ("rem", "em"):
        return round(number * 16)
    return None


def derive_shape(css_text: str, props: dict[str, str]) -> dict[str, Any]:
    radii: set[int] = set()
    pill = False
    for decl in RADIUS_RE.findall(css_text):
        for token in _resolve_vars(decl, props).replace("/", " ").split():
            if token.endswith("%") or token.strip() in ("9999px", "999px", "100vmax", "9999rem"):
                pill = True
                continue
            px = _to_px(token)
            if px is not None:
                radii.add(px)
    shadows = {re.sub(r"\s+", " ", _resolve_vars(s, props)).strip().lower() for s in SHADOW_RE.findall(css_text)}
    shadows.discard("none")
    return {"radius": sorted(radii)[:8], "pill": pill, "shadow_levels": len(shadows)}


# --------------------------------------------------------------------------- source summary

URL_IN_CSS_RE = re.compile(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", re.IGNORECASE)
HEADLINE_TAGS = {"h1", "h2"}
SKIP_TEXT = {"script", "style", "noscript", "template", "svg"}


class _SummaryCollector(HTMLParser):
    """Headlines, the first nav's items and image references, in DOM order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.headlines: list[str] = []
        self.nav_items: list[str] = []
        self.images: list[str] = []
        self._stack: list[str] = []
        self._headline: list[str] | None = None
        self._nav_depth = 0
        self._nav_done = False
        self._item: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        attrs_d = {k: (v or "") for k, v in attrs}
        self._stack.append(tag)
        if tag in HEADLINE_TAGS and self._headline is None:
            self._headline = []
        if tag == "nav" and not self._nav_done:
            self._nav_depth += 1
        if self._nav_depth and tag in ("a", "button") and self._item is None:
            self._item = []
        if tag in ("img", "source", "video") and attrs_d.get("src") and not attrs_d["src"].startswith("data:"):
            self.images.append(attrs_d["src"].split("?", 1)[0])
        style = attrs_d.get("style", "")
        for ref in URL_IN_CSS_RE.findall(style):
            if not ref.startswith("data:"):
                self.images.append(ref.split("?", 1)[0])

    def handle_endtag(self, tag):
        if tag in HEADLINE_TAGS and self._headline is not None:
            text = re.sub(r"\s+", " ", " ".join(self._headline)).strip()
            if text and len(self.headlines) < 3:
                self.headlines.append(text[:80])
            self._headline = None
        if self._nav_depth and tag in ("a", "button") and self._item is not None:
            text = re.sub(r"\s+", " ", " ".join(self._item)).strip()
            if text and len(self.nav_items) < 6:
                self.nav_items.append(text[:30])
            self._item = None
        if tag == "nav" and self._nav_depth:
            self._nav_depth -= 1
            if self._nav_depth == 0:
                self._nav_done = True
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i] == tag:
                del self._stack[i:]
                break

    def handle_data(self, data):
        if any(t in SKIP_TEXT for t in self._stack):
            return
        if self._headline is not None:
            self._headline.append(data)
        if self._item is not None:
            self._item.append(data)


def source_summary(path: Path) -> dict[str, Any]:
    """What a sibling must know about the source without opening it: its voice and its bones."""
    target = path / "index.html" if path.is_dir() else path
    collector = _SummaryCollector()
    css_images: list[str] = []
    if target.is_file():
        html = target.read_text(encoding="utf-8", errors="replace")
        collector.feed(html)
        for match in re.finditer(r"<style[^>]*>(.*?)</style>", html, flags=re.IGNORECASE | re.DOTALL):
            for ref in URL_IN_CSS_RE.findall(match.group(1)):
                if not ref.startswith("data:"):
                    css_images.append(ref.split("?", 1)[0])
    images: list[str] = []
    for ref in collector.images + css_images:
        if ref not in images:
            images.append(ref)
    structure = computed_fields(path)["structure"] if target.is_file() else []
    return {
        "headlines": collector.headlines,
        "nav_items": collector.nav_items,
        "first_section": structure[0] if structure else None,
        "section_order": structure[:12],
        "images": images[:8],
        "hero_image": images[0] if images else None,
    }


# --------------------------------------------------------------------------- whole file

def _collect_css(path: Path) -> tuple[str, list[str]]:
    """All stylesheet text of one HTML file or a static project directory, plus section order."""
    collector = _CssCollector()
    chunks: list[str] = []
    if path.is_dir():
        files = sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in {".html", ".htm", ".css"}
                       and not any(part in {"node_modules", ".git"} for part in p.relative_to(path).parts[:-1]))
        index = [p for p in files if p.name == "index.html"]
        for file in index + [p for p in files if p not in index]:
            text = file.read_text(encoding="utf-8", errors="replace")
            if file.suffix.lower() == ".css":
                chunks.append(text)
            else:
                collector.feed(text)
    else:
        collector.feed(path.read_text(encoding="utf-8", errors="replace"))
    chunks = collector.css + chunks + collector.inline
    return "\n".join(chunks), collector.sections


def computed_fields(path: Path) -> dict[str, Any]:
    """Everything the CSS says about the Design's identity."""
    css_text, sections = _collect_css(path)
    props: dict[str, str] = {}
    for name, value in CUSTOM_PROP_RE.findall(css_text):
        props[name] = re.sub(r"\s+", " ", value).strip()
    colors: Counter[str] = Counter()
    for match in HEX_RE.finditer(css_text):
        color = normalize_hex(match.group(0))
        if color:
            colors[color] += 1
    fonts = derive_fonts(css_text, props)
    shape = derive_shape(css_text, props)
    palette = derive_palette(css_text, props, colors)
    return {
        "palette": palette,
        "dominant": {"role": dominant_role(palette), "hex": dominant_color(palette)},
        "colors": [c for c, _ in colors.most_common(40)],
        "fonts": fonts,
        "radius": shape["radius"],
        "pill": shape["pill"],
        "shadow_levels": shape["shadow_levels"],
        "structure": sections[:40],
    }


def validate_declared(fields: dict[str, Any]) -> dict[str, Any]:
    """Declared fields checked against the contract; unknown keys dropped, empty values dropped."""
    out: dict[str, Any] = {}
    for key in DECLARED_FIELDS:
        value = fields.get(key)
        if value is None or value == "":
            continue
        if key == "layout_type":
            if value not in LAYOUT_TYPES:
                raise DnaError(f"layout_type must be one of {', '.join(LAYOUT_TYPES)}; got {value!r}")
            out[key] = value
        elif key == "style_expression_score":
            try:
                score = float(value)
            except (TypeError, ValueError):
                raise DnaError(f"style_expression_score must be a number; got {value!r}") from None
            if not 0.5 <= score <= 1.0:
                raise DnaError(f"style_expression_score must be within 0.5–1.0; got {score}")
            out[key] = round(score, 2)
        else:
            text = re.sub(r"\s+", " ", str(value)).strip()
            out[key] = text
    return out


def validate_lineage(fields: dict[str, Any] | None) -> dict[str, Any]:
    """Lineage fields checked against the contract; empty values dropped."""
    out: dict[str, Any] = {}
    if not fields:
        return out
    derived_from = fields.get("derived_from")
    if derived_from not in (None, ""):
        text = str(derived_from).strip()
        if not text.startswith("/") or len(text) > 300:
            raise DnaError(f"derived_from must be the source Design's absolute path; got {derived_from!r}")
        out["derived_from"] = text
    action = fields.get("action")
    if action not in (None, ""):
        if action not in ACTIONS:
            raise DnaError(f"action must be one of {', '.join(ACTIONS)}; got {action!r}")
        out["action"] = action
    kind = fields.get("kind")
    if kind not in (None, ""):
        if kind not in KINDS:
            raise DnaError(f"kind must be one of {', '.join(KINDS)}; got {kind!r}")
        out["kind"] = kind
    batch = fields.get("batch")
    if batch not in (None, ""):
        text = str(batch).strip()
        if not BATCH_RE.fullmatch(text):
            raise DnaError(f"batch must be a short id of letters, digits, _ . : -; got {batch!r}")
        out["batch"] = text
    if ("action" in out or "kind" in out) and "derived_from" not in out:
        raise DnaError("action and kind need derived_from: the source Design this one came from")
    if "derived_from" in out and "kind" not in out:
        raise DnaError("derived_from needs kind: version (an edit of the source) or sibling (a new design under its mood)")
    return out


def lineage_of(block: dict[str, Any] | None) -> dict[str, Any]:
    """The lineage fields a block already carries."""
    return {k: block[k] for k in LINEAGE_FIELDS if block and block.get(k) not in (None, "")}


def write_verdict(path: Path, kept: list[str], changed: list[str]) -> dict[str, Any] | None:
    """Record a check's verdict in the result's DNA block; None when the file has no block."""
    target = path / "index.html" if path.is_dir() else path
    if not target.is_file():
        return None
    html = target.read_text(encoding="utf-8", errors="replace")
    block = read_block(html)
    if block is None:
        return None
    block["kept"] = list(kept)
    block["changed"] = list(changed)
    target.write_text(write_block(html, block), encoding="utf-8")
    return block


def build_dna(path: Path, declared: dict[str, Any] | None = None, inherit: dict[str, Any] | None = None,
              palette: dict[str, str] | None = None, lineage: dict[str, Any] | None = None) -> dict[str, Any]:
    """The full DNA for ``path``: computed fields, plus declared fields layered inherit → declared,
    plus the lineage given (never inherited). A verdict is never built here: ``check_dna.py``
    writes it after the fact, so re-finalizing a file drops a stale one."""
    dna: dict[str, Any] = {"version": DNA_VERSION}
    base: dict[str, Any] = {}
    for source in (inherit or {}, declared or {}):
        base.update({k: v for k, v in source.items() if k in DECLARED_FIELDS and v not in (None, "")})
    dna.update(validate_declared(base))
    dna.update(validate_lineage(lineage))
    dna.update(computed_fields(path))
    if palette:
        for role in PALETTE_ROLES:
            color = normalize_hex(palette.get(role, ""))
            if not color:
                raise DnaError(f"palette.{role} must be a hex colour like #a1b2c3")
            dna["palette"][role] = color
        dna["dominant"] = {"role": dominant_role(dna["palette"]), "hex": dominant_color(dna["palette"])}
    return dna


def parse_palette(text: str) -> dict[str, str]:
    """``ground,ink,accent,secondary`` → role dict; raises DnaError on bad input."""
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 4 or not all(normalize_hex(p) for p in parts):
        raise DnaError("palette must be four hex values: ground,ink,accent,secondary")
    return {role: normalize_hex(p) or "" for role, p in zip(PALETTE_ROLES, parts)}
