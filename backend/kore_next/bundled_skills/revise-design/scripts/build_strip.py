#!/usr/bin/env python3
"""Build the revise-design option strip from assets/options-strip.html in one step.

Usage:
  build_strip.py --axis layout     --out /workspace/viz/revise-options-1.html \
      --tile "strict-grid|Strict grid" --tile "split-asymmetric|Magazine split" \
      --tile "fullscreen-immersive|Full-bleed immersive"
  build_strip.py --axis palette    --out /workspace/viz/revise-options-2.html \
      --tile "#fbf7f1,#3a2a22,#d9603a,#f2d8c6|Apricot cream" --tile "..." --tile "..."
  build_strip.py --axis expression --out /workspace/viz/revise-options-3.html \
      --layout-type split-asymmetric \
      --tile "0.60|Simpler · 0.60" --tile "0.70|Current · 0.70" --tile "0.85|Livelier · 0.85"

Each --tile is "<value>|<label>", three of them, in menu order. Values:
  layout      a layout-type: strict-grid, split-asymmetric, centered-minimal,
              fullscreen-immersive, dense-dashboard
  palette     four hex values: ground,ink,accent,secondary
  expression  the style_expression_score; tiles get x1..x3 from lowest to highest score,
              drawn on the source's layout-type (--layout-type, default split-asymmetric)
The label goes under the tile and must be identical to the label in the ask_user option.
Prints the output path; exit 2 on bad input.
"""
import argparse
import html
import pathlib
import re
import sys

LAYOUTS = {"strict-grid", "split-asymmetric", "centered-minimal", "fullscreen-immersive", "dense-dashboard"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
ASSET = pathlib.Path(__file__).resolve().parent.parent / "assets" / "options-strip.html"


def die(msg: str) -> None:
    print(f"build_strip: {msg}", file=sys.stderr)
    sys.exit(2)


def wf(n: int, cls: str, label: str, extra: str = "") -> str:
    blocks = "".join(f'<i class="{c}"></i>' for c in ("a", "b", "c", "d", "e", "tag", "badge"))
    return (
        f'  <div class="ro-tile">\n    <span class="ro-n">{n}</span>\n'
        f'    <div class="ro-vis ro-wf {cls}"{extra}>{blocks}</div>\n'
        f'    <div class="ro-l">{html.escape(label)}</div>\n  </div>\n'
    )


def pal(n: int, g: str, k: str, a: str, s: str, label: str) -> str:
    return (
        f'  <div class="ro-tile">\n    <span class="ro-n">{n}</span>\n'
        f'    <div class="ro-vis ro-pal" style="--g:{g};--k:{k};--a:{a};--s:{s}">'
        f'<i class="t"></i><i class="p"></i><i class="q"></i><i class="btn"></i></div>\n'
        f'    <div class="ro-l">{html.escape(label)}</div>\n  </div>\n'
    )


def main() -> None:
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--axis", required=True, choices=["layout", "palette", "expression"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--tile", action="append", default=[], help='"<value>|<label>", three times')
    ap.add_argument("--layout-type", default="split-asymmetric", help="expression axis: the source's layout-type")
    args = ap.parse_args()

    if len(args.tile) != 3:
        die("exactly three --tile entries are required")
    tiles = []
    for t in args.tile:
        if "|" not in t:
            die(f'tile "{t}" must be "<value>|<label>"')
        value, label = t.split("|", 1)
        value, label = value.strip(), label.strip()
        if not label or len(label) > 30:
            die(f'label "{label}" must be 1–30 characters')
        tiles.append((value, label))
    if len({l for _, l in tiles}) != 3:
        die("the three labels must differ")

    if not ASSET.exists():
        die(f"asset not found: {ASSET}")
    src = ASSET.read_text(encoding="utf-8")
    m = re.search(r"<style>.*?</style>", src, flags=re.S)
    if not m:
        die("asset has no <style> block")
    css = m.group(0)

    body = ""
    if args.axis == "layout":
        for i, (value, label) in enumerate(tiles, 1):
            if value not in LAYOUTS:
                die(f"unknown layout-type {value!r}; use one of {sorted(LAYOUTS)}")
            body += wf(i, value, label)
    elif args.axis == "palette":
        for i, (value, label) in enumerate(tiles, 1):
            parts = [p.strip() for p in value.split(",")]
            if len(parts) != 4 or not all(HEX.match(p) for p in parts):
                die(f'palette "{value}" must be four hex values: ground,ink,accent,secondary')
            body += pal(i, *parts, label)
    else:
        if args.layout_type not in LAYOUTS:
            die(f"unknown --layout-type {args.layout_type!r}")
        scores = []
        for value, _ in tiles:
            try:
                scores.append(float(value))
            except ValueError:
                die(f'expression value "{value}" must be a number')
        order = sorted(range(3), key=lambda i: scores[i])
        level = {idx: f"x{rank + 1}" for rank, idx in enumerate(order)}
        for i, (value, label) in enumerate(tiles):
            body += wf(i + 1, f"{args.layout_type} {level[i]}", label, f' data-v="{value}"')

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f'<div id="revise-options-1" class="ro">\n{body}</div>\n{css}\n', encoding="utf-8")
    print(str(out))


if __name__ == "__main__":
    main()
