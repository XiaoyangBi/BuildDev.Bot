#!/usr/bin/env python3
"""Slice and validate an existing local image atlas without network access."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Sequence

from prepare_subject import (
    AtlasCell,
    RECOVERED_BACKGROUND_DISTANCE,
    atomic_write,
    parse_chroma_key,
    process_png,
    slice_grid,
)
from PIL import Image
import io as _io
import math


GRID = re.compile(r"^([1-3])x([1-3])$")

# 切割模式回滚开关: "content" 按连通域认主体切割; "grid" 恢复旧的按网格均分切割。
SPLIT_MODE = "content"
_CHROMA_DISTANCE = 105.0
_CORNER_DISTANCE = RECOVERED_BACKGROUND_DISTANCE
_CORNER_PATCH = 12
_MASK_MAX_WIDTH = 640
_FRAGMENT_RATIO = 0.10
_ABSORB_RATIO = 0.35
_LATTICE_DENSITY = 0.10
_LATTICE_SPAN = 0.60
_BBOX_PADDING = 8


def _corner_background(pixels, width: int, height: int) -> tuple[int, int, int]:
    # The sheet's real background is whatever color owns the corners. Generators
    # that ignore the chroma-key instruction (green gridlines on a pink or grey
    # ground, alternating panels) still leave that ground in the corners, so a
    # quantized majority vote over four corner patches recovers it.
    patch = min(_CORNER_PATCH, width, height)
    counts: dict[tuple[int, int, int], list[int]] = {}
    corners = ((0, 0), (width - patch, 0), (0, height - patch), (width - patch, height - patch))
    for cx, cy in corners:
        for x in range(cx, cx + patch):
            for y in range(cy, cy + patch):
                r, g, b = pixels[x, y]
                acc = counts.setdefault((r // 24, g // 24, b // 24), [0, 0, 0, 0])
                acc[0] += r; acc[1] += g; acc[2] += b; acc[3] += 1
    acc = max(counts.values(), key=lambda a: a[3])
    return (acc[0] // acc[3], acc[1] // acc[3], acc[2] // acc[3])


def _subject_mask(
    image: Image.Image, key: tuple[int, int, int],
) -> tuple[list[list[bool]], float, float, tuple[int, int, int]]:
    scale = min(1.0, _MASK_MAX_WIDTH / image.width)
    small = image.convert("RGB")
    if scale < 1.0:
        small = small.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))))
    pixels = small.load()
    corner = _corner_background(pixels, small.width, small.height)
    mask = [[math.dist(pixels[x, y], key) > _CHROMA_DISTANCE
             and math.dist(pixels[x, y], corner) > _CORNER_DISTANCE
             for x in range(small.width)]
            for y in range(small.height)]
    return mask, image.width / small.width, image.height / small.height, corner


def _components(mask: list[list[bool]]) -> list[dict]:
    height, width = len(mask), len(mask[0])
    seen = [[False] * width for _ in range(height)]
    found: list[dict] = []
    for sy in range(height):
        for sx in range(width):
            if not mask[sy][sx] or seen[sy][sx]:
                continue
            stack = [(sx, sy)]
            seen[sy][sx] = True
            area, min_x, min_y, max_x, max_y = 0, sx, sy, sx, sy
            while stack:
                x, y = stack.pop()
                area += 1
                min_x, max_x = min(min_x, x), max(max_x, x)
                min_y, max_y = min(min_y, y), max(max_y, y)
                for nx in range(max(0, x - 1), min(width, x + 2)):
                    for ny in range(max(0, y - 1), min(height, y + 2)):
                        if mask[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = True
                            stack.append((nx, ny))
            found.append({"area": area, "box": (min_x, min_y, max_x, max_y)})
    return found


def _drop_lattices(components: list[dict], width: int, height: int) -> list[dict]:
    # A separator grid the background test failed to absorb connects into one
    # sprawling component: huge bounding box, almost no filled area. Subjects
    # are compact. Drop sprawling near-empty components instead of letting one
    # masquerade as a subject spanning the whole sheet.
    kept = []
    for component in components:
        min_x, min_y, max_x, max_y = component["box"]
        box_area = (max_x - min_x + 1) * (max_y - min_y + 1)
        sprawling = (max_x - min_x + 1) > width * _LATTICE_SPAN or (max_y - min_y + 1) > height * _LATTICE_SPAN
        if sprawling and component["area"] < box_area * _LATTICE_DENSITY:
            continue
        kept.append(component)
    return kept


def _absorb(subjects: list[dict], fragment: dict) -> None:
    fx = (fragment["box"][0] + fragment["box"][2]) / 2
    fy = (fragment["box"][1] + fragment["box"][3]) / 2
    nearest = min(subjects, key=lambda s: math.dist(
        (fx, fy), (((s["box"][0] + s["box"][2]) / 2), ((s["box"][1] + s["box"][3]) / 2))))
    nearest["area"] += fragment["area"]
    nearest["box"] = (
        min(nearest["box"][0], fragment["box"][0]), min(nearest["box"][1], fragment["box"][1]),
        max(nearest["box"][2], fragment["box"][2]), max(nearest["box"][3], fragment["box"][3]))


def _merge_fragments(components: list[dict]) -> list[dict]:
    if not components:
        return components
    largest = max(component["area"] for component in components)
    subjects = [dict(component) for component in components if component["area"] >= largest * _FRAGMENT_RATIO]
    for fragment in (component for component in components if component["area"] < largest * _FRAGMENT_RATIO):
        _absorb(subjects, fragment)
    return subjects


def _reading_order(subjects: list[dict]) -> list[dict]:
    if not subjects:
        return subjects
    heights = sorted(s["box"][3] - s["box"][1] + 1 for s in subjects)
    row_gap = max(1.0, heights[len(heights) // 2] / 2)
    remaining = sorted(subjects, key=lambda s: (s["box"][1] + s["box"][3]) / 2)
    rows: list[list[dict]] = []
    for subject in remaining:
        center_y = (subject["box"][1] + subject["box"][3]) / 2
        if rows and abs(center_y - rows[-1][0]["_row_y"]) <= row_gap:
            subject["_row_y"] = rows[-1][0]["_row_y"]
            rows[-1].append(subject)
        else:
            subject["_row_y"] = center_y
            rows.append([subject])
    ordered: list[dict] = []
    for row in rows:
        ordered.extend(sorted(row, key=lambda s: (s["box"][0] + s["box"][2]) / 2))
    return ordered


def split_content(payload: bytes, *, expected: int, chroma_key: tuple[int, int, int]) -> list[AtlasCell]:
    image = Image.open(_io.BytesIO(payload)).convert("RGBA")
    mask, scale_x, scale_y, background_key = _subject_mask(image, chroma_key)
    components = _drop_lattices(_components(mask), len(mask[0]), len(mask))
    subjects = _merge_fragments(components)
    # A sheet can carry one detached accessory per subject (a tail, a prop)
    # that is too large for the fragment sweep. The requested count is ground
    # truth: absorb the smallest leftover boxes into their nearest subject
    # while they stay clearly below subject size. Subjects split apart by a
    # background-colored panel stop this loop at the ratio gate and mismatch.
    while len(subjects) > expected:
        smallest = min(subjects, key=lambda s: s["area"])
        largest = max(s["area"] for s in subjects)
        if smallest["area"] > largest * _ABSORB_RATIO:
            break
        subjects.remove(smallest)
        _absorb(subjects, smallest)
    subjects = _reading_order(subjects)
    if len(subjects) != expected:
        raise ValueError(
            f"ATLAS_SUBJECT_COUNT_MISMATCH: sheet has {len(subjects)} subjects, requested {expected}")
    cells: list[AtlasCell] = []
    for index, subject in enumerate(subjects):
        min_x, min_y, max_x, max_y = subject["box"]
        box = (
            max(0, int(min_x * scale_x) - _BBOX_PADDING),
            max(0, int(min_y * scale_y) - _BBOX_PADDING),
            min(image.width, int((max_x + 1) * scale_x) + _BBOX_PADDING),
            min(image.height, int((max_y + 1) * scale_y) + _BBOX_PADDING),
        )
        cropped = image.crop(box)
        buffer = _io.BytesIO()
        cropped.save(buffer, format="PNG")
        cells.append(AtlasCell(index=index, png_bytes=buffer.getvalue(),
                               width=cropped.width, height=cropped.height,
                               background_key=background_key))
    return cells


def process_atlas(
    source: Path,
    output_dir: Path,
    asset_id: str,
    grid: str,
    chroma_key: str | None = None,
    padding: int = 0,
) -> dict[str, object]:
    if not asset_id.strip():
        return {"ok": False, "error": {"stage": "input", "code": "INVALID_ASSET_ID"}}
    if source.is_symlink() or not source.is_file():
        return {
            "ok": False,
            "error": {"stage": "input", "code": "SOURCE_NOT_FOUND", "path": str(source)},
        }
    matched = GRID.fullmatch(grid.strip())
    if matched is None:
        return {
            "ok": False,
            "error": {"stage": "input", "code": "INVALID_GRID", "grid": grid},
        }

    try:
        rows, columns = (int(value) for value in matched.groups())
        parsed_chroma_key = parse_chroma_key(chroma_key)
        if parsed_chroma_key is not None and SPLIT_MODE == "content":
            cells = split_content(
                source.read_bytes(), expected=rows * columns, chroma_key=parsed_chroma_key)
        else:
            cells = slice_grid(source.read_bytes(), rows=rows, cols=columns)
        output_dir.mkdir(parents=True, exist_ok=True)
        if output_dir.is_symlink():
            raise ValueError("atlas output directory must not be a symlink")
        cell_results: list[dict[str, object]] = []
        operations_applied: list[str] = []
        for cell in cells:
            processed = process_png(
                cell.png_bytes,
                chroma_key=parsed_chroma_key,
                trim=parsed_chroma_key is not None,
                padding_pixels=max(0, padding),
                background_key=cell.background_key,
            )
            removed_background = {"chroma_key", "recovered_background"}.intersection(processed.operations_applied)
            if parsed_chroma_key is not None and not removed_background:
                raise ValueError(f"requested chroma backdrop was not detected in cell {cell.index}")
            path = output_dir / f"cell-{cell.index}.png"
            atomic_write(path, processed.png_bytes)
            operations_applied = list(processed.operations_applied)
            cell_results.append(
                {
                    "index": cell.index,
                    "path": str(path.resolve()),
                    "width": processed.width,
                    "height": processed.height,
                }
            )
    except (OSError, ValueError) as exc:
        return {
            "ok": False,
            "error": {"stage": "process", "code": "ATLAS_PROCESSING_FAILED", "message": str(exc)},
        }

    return {
        "ok": True,
        "asset_id": asset_id.strip(),
        "source_path": str(source.resolve()),
        "grid": grid.strip(),
        "atlas_cells": cell_results,
        "usage_paths": [cell["path"] for cell in cell_results],
        "operations_applied": operations_applied,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="process_atlas.py")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--asset-id", required=True)
    parser.add_argument("--grid", required=True)
    parser.add_argument("--chroma-key")
    parser.add_argument("--padding", type=int, default=0)
    args = parser.parse_args(argv)
    result = process_atlas(
        args.input,
        args.output_dir,
        args.asset_id,
        args.grid,
        args.chroma_key,
        max(args.padding, 0),
    )
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
