#!/usr/bin/env python3
"""Check a derived Design against its source, trait by trait, using the Design DNA.

    python3 check_dna.py --source <html or project dir> --result <html or project dir> \
        (--axis layout|palette|expression | --action neighbors|bolder|warmer|quiet|night|wildcard) \
        [--result <another html>]...

Every trait is either locked (must stay as in the source), required to change (the axis or
the action's own trait), or free. The report lists each trait's state and a summary:
``kept k of n locked traits``. ``ok`` is true when nothing locked was lost and everything
that had to change did. Prints one JSON object; exits 0 when ok, 1 when not, 2 on bad input.

Traits: palette (every colour and colour token identical), palette_roles (the four palette
roles identical, extra tints allowed), palette_core (the four role colours in use and ground and
accent still leading — for a page designed from scratch), palette_hue (accent hue and ground
lightness band kept),
accent (the source accent colour still used), dominant (the colour covering the most area — a
chromatic ground, else the accent — is still the one covering the most area), fonts, radius,
material, motif, imagery, layout
(declared layout_type and section order), expression (declared score), images (image
references), copy (visible text identical), copy_subset (no new visible text), sections.

Declared traits (material, motif, imagery, layout_type, expression) are read from the DNA block;
a side without the block reports ``unverified`` instead of a verdict. Standard library only.

Unless ``--no-write`` is given, each result's DNA block gets the verdict written back as two
lists of trait names, ``kept`` and ``changed`` — the gallery shows them as chips under the batch
header and beside a version.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
try:
    import _design_dna as dna_lib  # noqa: E402
except ImportError:  # pragma: no cover - only when the bundle is cut in half
    print(json.dumps({"ok": False, "error": "_design_dna.py is missing beside this script"}))
    sys.exit(2)

STRING_LITERAL_RE = re.compile(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"|`((?:[^`\\]|\\.)*)`")
CJK_RE = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
URL_RE = re.compile(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", re.IGNORECASE)
GRID_RE = re.compile(r"grid-template-(?:columns|areas)\s*:\s*([^;}]+)", re.IGNORECASE)
SECTION_TAGS = {"section", "main", "header", "footer", "nav", "article", "aside", "dialog", "form"}
SKIP_TEXT_TAGS = {"script", "style", "noscript", "template", "svg"}
TEXT_SUFFIXES = {".html", ".htm", ".css", ".js", ".mjs", ".json"}

TRAIT_LABELS = {
    "palette": "palette", "palette_roles": "palette", "palette_core": "palette", "palette_hue": "palette hue family", "accent": "accent colour",
    "dominant": "dominant colour",
    "fonts": "fonts", "radius": "corner radius", "material": "material", "motif": "signature elements",
    "imagery": "image treatment", "layout": "layout", "expression": "expression", "images": "images",
    "copy": "copy", "copy_subset": "copy", "sections": "sections",
}
ALL_TRAITS = ("palette", "fonts", "radius", "material", "motif", "imagery", "layout", "images", "copy", "sections")
PRESETS = {
    # menu path — one axis, the "Stays fixed" column of revise-design §4
    "layout": {"change": ["layout"], "lock": ["palette", "fonts", "radius", "material", "motif", "imagery", "images", "copy", "sections"]},
    "palette": {"change": ["palette"], "lock": ["layout", "radius", "imagery", "images", "copy", "sections"]},
    "expression": {"change": ["expression"], "lock": ["palette_hue", "fonts", "layout", "motif", "imagery", "images", "copy_subset", "sections"]},
    # quick actions on a design card — the contracts of revise-design §3a
    # re-skins: one style trait moves, all content stays
    "warmer": {"change": ["palette"], "lock": ["fonts", "radius", "material", "motif", "imagery", "layout", "images", "copy", "sections"]},
    "night": {"change": ["palette"], "lock": ["fonts", "radius", "material", "motif", "imagery", "layout", "images", "copy", "sections"]},
    "quiet": {"change": ["expression"], "lock": ["palette_roles", "fonts", "material", "motif", "imagery", "layout", "images", "copy_subset", "sections"]},
    # bolder pushes the same colours harder (the hue family stays, the tints may deepen or brighten)
    # and regenerates the hero at the stronger treatment, so the image set is free
    "bolder": {"change": ["expression"], "lock": ["palette_hue", "fonts", "material", "motif", "imagery", "layout", "copy_subset", "sections"], "free": ["images"]},
    # a sibling is a new page under the source's mood: palette core, material, imagery treatment and motif kept, every form trait its own
    "neighbors": {"change": ["layout"], "lock": ["palette_core", "material", "motif", "imagery"], "free": ["fonts", "radius", "images", "copy", "sections"]},
    # a leap keeps the two recognisable traits — the colour that covers the most area, and the motif — and frees the rest
    "wildcard": {"change": [], "lock": ["dominant", "motif"], "free": ["palette", "fonts", "radius", "material", "imagery", "layout", "images", "copy", "sections"]},
}


class Extractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.css_chunks: list[str] = []
        self.script_chunks: list[str] = []
        self.texts: list[str] = []
        self.images: set[str] = set()
        self.sections: set[str] = set()
        self._stack: list[str] = []
        self._anon: Counter[str] = Counter()

    def handle_starttag(self, tag, attrs):
        attrs_d = {k: (v or "") for k, v in attrs}
        self._stack.append(tag)
        if tag in ("img", "source", "video", "audio"):
            for key in ("src", "poster"):
                if attrs_d.get(key):
                    self.images.add(_norm_ref(attrs_d[key]))
            for cand in attrs_d.get("srcset", "").split(","):
                cand = cand.strip().split(" ")[0]
                if cand:
                    self.images.add(_norm_ref(cand))
        if attrs_d.get("style"):
            self.css_chunks.append(attrs_d["style"])
        if tag in SECTION_TAGS:
            ident = attrs_d.get("id") or ""
            if not ident:
                cls = " ".join(sorted(attrs_d.get("class", "").split()))
                ident = f"{tag}.{cls}" if cls else tag
                self._anon[ident] += 1
                ident = f"{ident}#{self._anon[ident]}"
            self.sections.add(ident)

    def handle_endtag(self, tag):
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i] == tag:
                del self._stack[i:]
                break

    def handle_data(self, data):
        if not self._stack:
            return
        top = self._stack[-1]
        if top == "style":
            self.css_chunks.append(data)
            return
        if top == "script":
            self.script_chunks.append(data)
            return
        if any(t in SKIP_TEXT_TAGS for t in self._stack):
            return
        text = re.sub(r"\s+", " ", data).strip()
        if text:
            self.texts.append(text)


def _norm_ref(ref: str) -> str:
    return ref.strip().split("?", 1)[0].split("#", 1)[0]


def _copy_like(literal: str) -> bool:
    if len(literal) < 2 or any(ch in literal for ch in "<>{}=/();$"):
        return False
    if CJK_RE.search(literal):
        return True
    return len([w for w in literal.split() if re.search(r"[A-Za-z]", w)]) >= 2


def _project_files(root: Path) -> list[Path]:
    files = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if any(part in {"node_modules", ".git", "assets", "media"} for part in path.relative_to(root).parts[:-1]):
            continue
        files.append(path)
    return files


def _json_strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _json_strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _json_strings(v)]
    return []


def extract(path: Path) -> dict:
    """Locked-property view of one HTML file or a static project directory, plus its DNA."""
    parser = Extractor()
    html_text = ""
    if path.is_dir():
        for file in _project_files(path):
            text = file.read_text(encoding="utf-8", errors="replace")
            suffix = file.suffix.lower()
            if suffix in {".html", ".htm"}:
                parser.feed(text)
                if file.name == "index.html":
                    html_text = text
            elif suffix == ".css":
                parser.css_chunks.append(text)
            elif suffix in {".js", ".mjs"}:
                parser.script_chunks.append(text)
            elif suffix == ".json":
                try:
                    data = json.loads(text)
                except ValueError:
                    continue
                for literal in _json_strings(data):
                    literal = re.sub(r"\s+", " ", literal).strip()
                    if _copy_like(literal):
                        parser.texts.append(literal)
    else:
        html_text = path.read_text(encoding="utf-8", errors="replace")
        parser.feed(html_text)
    css = "\n".join(parser.css_chunks)
    props = {}
    for name, value in dna_lib.CUSTOM_PROP_RE.findall(css):
        props[name] = re.sub(r"\s+", " ", value).strip().lower()
    images = set(parser.images)
    for ref in URL_RE.findall(css):
        if not ref.startswith("data:"):
            images.add(_norm_ref(ref))
    copy = Counter(parser.texts)
    for chunk in parser.script_chunks:
        for m in STRING_LITERAL_RE.finditer(chunk):
            literal = next(g for g in m.groups() if g is not None)
            literal = re.sub(r"\s+", " ", literal).strip()
            if _copy_like(literal):
                copy[literal] += 1
    grids = sorted({re.sub(r"\s+", " ", g).strip().lower() for g in GRID_RE.findall(css)})
    computed = dna_lib.computed_fields(path)
    declared = dna_lib.read_block(html_text) or {}
    return {
        "props": props, "images": images, "copy": copy, "sections": parser.sections, "grids": grids,
        "dna": computed, "declared": {k: declared.get(k) for k in dna_lib.DECLARED_FIELDS},
    }


def _norm_text(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def _lightness_band(color: str) -> str:
    return "light" if dna_lib._hls(color)[1] >= 0.5 else "dark"


def judge_layout(src: dict, res: dict) -> tuple[bool, bool, str]:
    """(same, different, detail) from the declared layout_type and the page's bones together.

    Bones are the section order plus the grid-template declarations. Same needs both to agree
    that nothing moved; different needs both to agree that the page was recomposed — a new
    declared layout_type over identical bones is not a change, and identical declarations over
    moved bones are not a kept layout.
    """
    sl, rl = src["declared"].get("layout_type"), res["declared"].get("layout_type")
    bones_same = src["dna"]["structure"] == res["dna"]["structure"] and src["grids"] == res["grids"]
    detail = f"structure {'same' if bones_same else 'differs'}"
    if sl and rl:
        return (sl == rl and bones_same), (sl != rl and not bones_same), f"layout_type {sl} → {rl}; {detail}"
    return bones_same, not bones_same, f"{detail} (layout_type undeclared)"


def judge(trait: str, src: dict, res: dict) -> tuple[bool | None, str]:
    """(same, detail) — same=True when the trait is identical, False when it differs, None when unverifiable.

    ``layout`` is the one trait with a third answer: when the declared ``layout_type`` and the
    page's bones disagree, ``same`` is False for a lock (something moved) but ``different`` is
    withheld for a change — see ``judge_layout``.
    """
    s, r = src["dna"], res["dna"]
    if trait == "palette":
        changed = {k: (src["props"][k], res["props"][k]) for k in src["props"] if k in res["props"] and src["props"][k] != res["props"][k]}
        added, removed = sorted(set(r["colors"]) - set(s["colors"])), sorted(set(s["colors"]) - set(r["colors"]))
        same = not changed and not added and not removed
        return same, f"tokens changed {len(changed)}, colours added {len(added)}, removed {len(removed)}"
    if trait == "palette_roles":
        diff = [role for role in dna_lib.PALETTE_ROLES if s["palette"].get(role) != r["palette"].get(role)]
        return not diff, ("roles differ: " + ", ".join(diff)) if diff else "four roles identical"
    if trait == "palette_core":
        # a page designed from scratch names its tokens its own way: the source's four role colours
        # must all be in use, and ground and accent must still be what the page leads with
        missing = [role for role in dna_lib.PALETTE_ROLES if s["palette"].get(role) and s["palette"][role] not in r["colors"]]
        lead = [role for role in ("ground", "accent") if s["palette"].get(role) and s["palette"][role] != r["palette"].get(role)]
        same = not missing and not lead
        detail = "four role colours in use, ground and accent lead" if same else \
            (("missing: " + ", ".join(missing) + "; ") if missing else "") + (("not leading: " + ", ".join(lead)) if lead else "")
        return same, detail.strip("; ")
    if trait == "palette_hue":
        sa, ra = s["palette"].get("accent"), r["palette"].get("accent")
        sg, rg = s["palette"].get("ground"), r["palette"].get("ground")
        if not (sa and ra and sg and rg):
            return None, "palette not derivable"
        hue = dna_lib.hue_distance(sa, ra)
        same = hue <= 20 and _lightness_band(sg) == _lightness_band(rg)
        return same, f"accent hue moved {hue:.0f}°, ground {_lightness_band(sg)} → {_lightness_band(rg)}"
    if trait == "accent":
        accent = s["palette"].get("accent")
        if not accent:
            return None, "source accent not derivable"
        return accent in r["colors"], f"source accent {accent} {'kept' if accent in r['colors'] else 'gone'}"
    if trait == "dominant":
        # the colour that covers the most area (a chromatic ground, else the accent) must still be
        # the colour that covers the most area — an accent promoted to the ground is a lost trait
        sd, rd = dna_lib.dominant_color(s["palette"]), dna_lib.dominant_color(r["palette"])
        if not sd:
            return None, "source dominant colour not derivable"
        same = sd == rd or (sd in r["colors"] and rd and dna_lib.hue_distance(sd, rd) <= 12 and abs(dna_lib._hls(sd)[1] - dna_lib._hls(rd)[1]) <= 0.12)
        return same, f"source dominant {sd} ({dna_lib.dominant_role(s['palette'])}) → result dominant {rd or 'none'} ({dna_lib.dominant_role(r['palette'])})"
    if trait == "fonts":
        sf, rf = set(s["fonts"]["families"]), set(r["fonts"]["families"])
        return sf == rf, f"added {sorted(rf - sf)}, removed {sorted(sf - rf)}"
    if trait == "radius":
        same = s["radius"] == r["radius"] and s["pill"] == r["pill"]
        return same, f"{s['radius']}{' +pill' if s['pill'] else ''} → {r['radius']}{' +pill' if r['pill'] else ''}"
    if trait in ("material", "motif", "imagery"):
        sv, rv = src["declared"].get(trait), res["declared"].get(trait)
        if not sv or not rv:
            return None, f"{'source' if not sv else 'result'} declares no {trait}"
        return _norm_text(sv) == _norm_text(rv), f"{sv!r} → {rv!r}"
    if trait == "layout":
        same, _, detail = judge_layout(src, res)
        return same, detail
    if trait == "expression":
        sv, rv = src["declared"].get("style_expression_score"), res["declared"].get("style_expression_score")
        if sv is None or rv is None:
            return None, "style_expression_score undeclared"
        try:
            same = abs(float(sv) - float(rv)) < 0.05
        except (TypeError, ValueError):
            return None, "style_expression_score unreadable"
        return same, f"score {sv} → {rv}"
    if trait == "images":
        added, removed = sorted(res["images"] - src["images"]), sorted(src["images"] - res["images"])
        return not added and not removed, f"added {added[:6]}, removed {removed[:6]}"
    if trait == "copy":
        added = sorted((res["copy"] - src["copy"]).elements())
        removed = sorted((src["copy"] - res["copy"]).elements())
        return not added and not removed, f"added {len(added)} {added[:4]}, removed {len(removed)} {removed[:4]}"
    if trait == "copy_subset":
        added = sorted((res["copy"] - src["copy"]).elements())
        return not added, f"added {len(added)} {added[:4]}"
    if trait == "sections":
        added, removed = sorted(res["sections"] - src["sections"]), sorted(src["sections"] - res["sections"])
        return not added and not removed, f"added {added[:6]}, removed {removed[:6]}"
    raise ValueError(f"unknown trait {trait}")


# What a verdict calls a trait: the palette variants are one thing to a reader, and so is copy.
VERDICT_TRAIT = {"palette_roles": "palette", "palette_core": "palette", "palette_hue": "palette", "copy_subset": "copy"}


def _verdict_trait(trait: str) -> str:
    return VERDICT_TRAIT.get(trait, trait)


def run(source: Path, results: list[Path], preset: str, write: bool = True) -> dict:
    spec = PRESETS[preset]
    src = extract(source)
    ress = [extract(r) for r in results]
    items = []
    locked = kept = 0
    changed_labels: list[str] = []
    ok = True
    # per result: which locked traits it kept and which required traits it changed, for its DNA block
    per_result = [{"kept": [], "changed": []} for _ in results]
    for mode, traits in (("lock", spec["lock"]), ("change", spec["change"]), ("free", spec.get("free", []))):
        for trait in traits:
            if mode == "free":
                items.append({"trait": trait, "label": TRAIT_LABELS[trait], "mode": "free", "state": "free"})
                continue
            verdicts = [judge(trait, src, res) for res in ress]
            details = "; ".join(f"{r.name}: {d}" for r, (_, d) in zip(results, verdicts)) if len(results) > 1 else verdicts[0][1]
            sames = [v for v, _ in verdicts]
            if mode == "change" and trait == "layout":
                differents = [judge_layout(src, res)[1] for res in ress]
            else:
                differents = [None if v is None else not v for v in sames]
            for i, (same, different) in enumerate(zip(sames, differents)):
                bucket = "kept" if mode == "lock" and same else "changed" if mode == "change" and different else None
                if bucket and _verdict_trait(trait) not in per_result[i][bucket]:
                    per_result[i][bucket].append(_verdict_trait(trait))
            if any(v is None for v in sames):
                state = "unverified"
            elif mode == "lock":
                locked += 1
                state = "kept" if all(sames) else "lost"
                kept += state == "kept"
                ok = ok and state == "kept"
            else:
                state = "changed" if all(differents) else "unchanged"
                ok = ok and state == "changed"
                if state == "changed":
                    changed_labels.append(TRAIT_LABELS[trait])
            items.append({"trait": trait, "label": TRAIT_LABELS[trait], "mode": mode, "state": state, "detail": details})
    summary = f"kept {kept} of {locked} locked traits"
    if changed_labels:
        summary += "; " + ", ".join(changed_labels) + " changed"
    lost = [i["label"] for i in items if i["state"] == "lost"]
    unchanged = [i["label"] for i in items if i["state"] == "unchanged"]
    if lost:
        summary += "; lost: " + ", ".join(lost)
    if unchanged:
        summary += "; did not change: " + ", ".join(unchanged)
    verdicts = []
    for path, verdict in zip(results, per_result):
        written = bool(dna_lib.write_verdict(path, verdict["kept"], verdict["changed"])) if write else False
        verdicts.append({"result": str(path), "kept": verdict["kept"], "changed": verdict["changed"], "written": written})
    return {"ok": ok, "preset": preset, "source": str(source), "results": [str(r) for r in results],
            "kept": kept, "locked": locked, "summary": summary, "items": items, "verdicts": verdicts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True)
    parser.add_argument("--result", required=True, action="append", help="a result file or directory; repeat for a batch")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--axis", choices=["layout", "palette", "expression"])
    group.add_argument("--action", choices=[k for k in PRESETS if k not in ("layout", "palette", "expression")])
    parser.add_argument("--no-write", action="store_true",
                        help="report only; by default the verdict (kept / changed traits) is written into each result's DNA block")
    args = parser.parse_args()
    source, results = Path(args.source), [Path(r) for r in args.result]
    for p in [source, *results]:
        if not (p.is_file() or p.is_dir()):
            print(json.dumps({"ok": False, "error": f"not a file or directory: {p}"}))
            return 2
    report = run(source, results, args.axis or args.action, write=not args.no_write)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
