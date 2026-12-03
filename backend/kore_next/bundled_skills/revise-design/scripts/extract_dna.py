#!/usr/bin/env python3
"""Read, backfill or derive the Design DNA of one Design file.

    python3 extract_dna.py --html <variant.html | project dir>
        prints the DNA (compact: palette roles, fonts, radius, declared traits; add --full for
        the colour list and section order) plus a ``source`` summary — headlines, nav items,
        first section, section order, image paths and the hero image — so a revision or a
        derivation never has to open the file itself. The block stored in the file is refreshed
        from the CSS; an older file without a block gets computed fields only.
    python3 extract_dna.py --html <file> --set layout_type=split-asymmetric \
        --set material="paper grain" --set motif="ticket-stub cards" --set imagery="warm duotone" \
        --set style_expression_score=0.7 --set brief="<creator's request>" --write
        backfills the declared fields into an older file and writes the block into it.
    python3 extract_dna.py --html <file> --derive dark
        also prints a palette moved from the source's in that direction (dark, warm, cool),
        ready to pass as ``palette=<ground>,<ink>,<accent>,<secondary>``.

Prints one JSON object with ``ok``; exits 0 when ok, 2 on bad input. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _design_dna as dna_lib  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--html", required=True, help="a Design HTML file, or a static project directory")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                        help="declare a field: " + ", ".join(dna_lib.DECLARED_FIELDS))
    parser.add_argument("--palette", help="override the computed palette: ground,ink,accent,secondary")
    parser.add_argument("--derive", action="append", default=[], choices=["dark", "warm", "cool"],
                        help="also print a palette moved in this direction")
    parser.add_argument("--write", action="store_true", help="write the block into the file (index.html for a directory)")
    parser.add_argument("--out", help="also save the DNA JSON to this path")
    parser.add_argument("--full", action="store_true", help="print the whole DNA (colour list, structure) instead of the compact view")
    args = parser.parse_args()

    path = Path(args.html)
    if not (path.is_file() or path.is_dir()):
        print(json.dumps({"ok": False, "error": f"not a file or directory: {path}"}))
        return 2
    target = path / "index.html" if path.is_dir() else path
    html = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
    existing = dna_lib.read_block(html)

    declared = {}
    for item in args.set:
        if "=" not in item:
            print(json.dumps({"ok": False, "error": f"--set expects KEY=VALUE, got {item!r}"}))
            return 2
        key, value = item.split("=", 1)
        key = key.strip().replace("-", "_")
        if key not in dna_lib.DECLARED_FIELDS:
            print(json.dumps({"ok": False, "error": f"unknown field {key!r}; use one of {', '.join(dna_lib.DECLARED_FIELDS + dna_lib.LINEAGE_FIELDS)}"}))
            return 2
        declared[key] = value.strip()
    # lineage and a verdict already in the file stay unless --set overrides the lineage
    lineage = {**dna_lib.lineage_of(existing), **{k: declared.pop(k) for k in dna_lib.LINEAGE_FIELDS if k in declared}}

    try:
        palette = dna_lib.parse_palette(args.palette) if args.palette else None
        if palette is None and existing and isinstance(existing.get("palette"), dict) and not args.set:
            # keep a palette a worker declared earlier rather than re-deriving it
            stored = {r: existing["palette"].get(r, "") for r in dna_lib.PALETTE_ROLES}
            palette = stored if all(dna_lib.normalize_hex(v or "") for v in stored.values()) else None
        dna = dna_lib.build_dna(path, declared=declared, inherit=existing, palette=palette, lineage=lineage)
    except dna_lib.DnaError as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 2
    for key in dna_lib.VERDICT_FIELDS:
        if existing and isinstance(existing.get(key), list):
            dna[key] = existing[key]

    shown = dna if args.full else {k: v for k, v in dna.items() if k not in ("colors", "structure", "version")}
    result = {
        "ok": True,
        "path": str(target),
        "had_block": existing is not None,
        "declared_missing": [k for k in dna_lib.DECLARED_FIELDS if k not in dna],
        "dna": shown,
        # what a derivation needs to know about the source without anyone opening the file
        "source": dna_lib.source_summary(path),
    }
    if args.derive:
        result["derived"] = {d: dna_lib.derive_variant(dna["palette"], d) for d in args.derive}
        result["derived_as_palette"] = {
            d: ",".join(result["derived"][d][r] for r in dna_lib.PALETTE_ROLES) for d in args.derive
        }
    if args.write:
        if not target.is_file():
            print(json.dumps({"ok": False, "error": f"cannot write: {target} is not a file"}))
            return 2
        target.write_text(dna_lib.write_block(html, dna), encoding="utf-8")
        result["written"] = True
    if args.out:
        Path(args.out).write_text(json.dumps(dna, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
