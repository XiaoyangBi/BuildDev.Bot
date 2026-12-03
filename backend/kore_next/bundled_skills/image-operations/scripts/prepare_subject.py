#!/usr/bin/env python3
"""Deterministically prepare and slice local image assets."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFilter


MAX_SOURCE_IMAGE_BYTES = 25 * 1024 * 1024
MAX_SOURCE_IMAGE_PIXELS = 10_000_000
MAX_PROCESSED_IMAGE_PIXELS = 16_000_000
DEFAULT_PADDING_RATIO = 0.08
CHROMA_THRESHOLD = 105.0
RECOVERED_BACKGROUND_DISTANCE = 60.0
MIN_KEYED_FRACTION = 0.02
CHROMA_KEY = re.compile(r"^#?([0-9a-fA-F]{6})$")


@dataclass(frozen=True, slots=True)
class ProcessedImage:
    png_bytes: bytes
    width: int
    height: int
    operations_applied: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AtlasCell:
    index: int
    png_bytes: bytes
    width: int
    height: int
    background_key: tuple[int, int, int] | None = None


def _open_rgba(payload: bytes, *, max_pixels: int) -> Image.Image:
    if not payload or len(payload) > MAX_SOURCE_IMAGE_BYTES:
        raise ValueError("source image is empty or exceeds the byte-size limit")
    try:
        with Image.open(BytesIO(payload)) as opened:
            if opened.width <= 0 or opened.height <= 0:
                raise ValueError("source image dimensions are invalid")
            if opened.width * opened.height > max_pixels:
                raise ValueError("source image dimensions exceed the pixel limit")
            opened.load()
            return opened.convert("RGBA")
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("source image could not be decoded") from exc


def _png_bytes(image: Image.Image) -> bytes:
    if image.width * image.height > MAX_PROCESSED_IMAGE_PIXELS:
        raise ValueError("processed image dimensions exceed the pixel limit")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _detect_chroma_key(image: Image.Image) -> tuple[int, int, int] | None:
    width, height = image.size
    border: list[tuple[int, int, int]] = []
    step_x = max(1, width // 64)
    step_y = max(1, height // 64)
    for x in range(0, width, step_x):
        border.append(image.getpixel((x, 0))[:3])
        border.append(image.getpixel((x, height - 1))[:3])
    for y in range(0, height, step_y):
        border.append(image.getpixel((0, y))[:3])
        border.append(image.getpixel((width - 1, y))[:3])
    if not border:
        return None
    quantum = 24
    buckets = Counter(
        (red // quantum, green // quantum, blue // quantum)
        for red, green, blue in border
    )
    (red_i, green_i, blue_i), count = buckets.most_common(1)[0]
    if count < len(border) * 0.5:
        return None
    key = (
        red_i * quantum + quantum // 2,
        green_i * quantum + quantum // 2,
        blue_i * quantum + quantum // 2,
    )
    if key[1] <= key[0] + 25 or key[1] <= key[2] + 25 or key[1] < 90:
        return None
    return key


def parse_chroma_key(value: str | None) -> tuple[int, int, int] | None:
    if not value:
        return None
    matched = CHROMA_KEY.fullmatch(value.strip())
    if matched is None:
        raise ValueError("chroma key must be a six-digit hex color")
    encoded = matched.group(1)
    return tuple(int(encoded[index : index + 2], 16) for index in (0, 2, 4))


def _sentinel_for_key(key: tuple[int, int, int]) -> tuple[int, int, int]:
    for candidate in ((255, 0, 255), (0, 255, 0), (0, 255, 255), (255, 255, 0)):
        if math.dist(candidate, key) > CHROMA_THRESHOLD:
            return candidate
    return 1, 2, 3


def _mask_less_than(band: Image.Image, threshold: int) -> Image.Image:
    return band.point(lambda value: 255 if value < threshold else 0)


def _mask_greater_equal(band: Image.Image, threshold: int) -> Image.Image:
    return band.point(lambda value: 255 if value >= threshold else 0)


def _apply_chroma_key(
    image: Image.Image,
    key: tuple[int, int, int] | None = None,
) -> tuple[Image.Image, bool]:
    key = key or _detect_chroma_key(image)
    if key is None:
        return image, False

    output = image.convert("RGBA")
    width, height = output.size
    red, green, blue, alpha = output.split()
    original = output.convert("RGB")
    marked = original.copy()
    sentinel = _sentinel_for_key(key)
    seeds = (
        (0, 0),
        (width - 1, 0),
        (0, height - 1),
        (width - 1, height - 1),
        (width // 2, 0),
        (width // 2, height - 1),
        (0, height // 2),
        (width - 1, height // 2),
    )
    for seed in seeds:
        if math.dist(marked.getpixel(seed), key) <= CHROMA_THRESHOLD:
            ImageDraw.floodfill(marked, seed, sentinel, thresh=CHROMA_THRESHOLD)

    difference = ImageChops.difference(
        marked,
        Image.new("RGB", (width, height), sentinel),
    ).convert("L")
    backdrop = difference.point(lambda value: 255 if value == 0 else 0)
    original_sentinel = ImageChops.difference(
        original,
        Image.new("RGB", (width, height), sentinel),
    ).convert("L")
    original_sentinel = original_sentinel.point(lambda value: 255 if value == 0 else 0)
    backdrop = ImageChops.subtract(backdrop, original_sentinel)

    tolerance = 48
    red_gap, green_gap, blue_gap = ImageChops.difference(
        original,
        Image.new("RGB", (width, height), key),
    ).split()
    enclosed = _mask_less_than(red_gap, tolerance)
    enclosed = ImageChops.multiply(enclosed, _mask_less_than(green_gap, tolerance))
    enclosed = ImageChops.multiply(enclosed, _mask_less_than(blue_gap, tolerance))
    keyed = ImageChops.lighter(backdrop, enclosed)
    if keyed.histogram()[255] < width * height * MIN_KEYED_FRACTION:
        return image, False

    keyed_alpha = ImageChops.subtract(alpha, keyed)
    max_red_blue = ImageChops.lighter(red, blue)
    ring = keyed.filter(ImageFilter.MaxFilter(5))
    for mask in (
        ImageChops.invert(keyed),
        _mask_greater_equal(keyed_alpha, 1),
        _mask_greater_equal(ImageChops.subtract(green, max_red_blue), 1),
    ):
        ring = ImageChops.multiply(ring, mask)
    green = Image.composite(ImageChops.darker(green, max_red_blue), green, ring)
    return Image.merge("RGBA", (red, green, blue, keyed_alpha)), True


def _remove_recovered_background(
    image: Image.Image, key: tuple[int, int, int],
) -> tuple[Image.Image, bool]:
    # Unlike an explicitly reserved chroma key, the inferred ground color may
    # also occur inside a subject. Only erase regions connected to the border.
    width, height = image.size
    alpha = image.getchannel("A")
    candidates = Image.new("L", image.size)
    pixels = image.load()
    candidates.putdata([
        255 if pixels[x, y][3] == 0 or math.dist(pixels[x, y][:3], key) <= RECOVERED_BACKGROUND_DISTANCE else 0
        for y in range(height) for x in range(width)
    ])
    for x in range(width):
        for y in (0, height - 1):
            if candidates.getpixel((x, y)) == 255:
                ImageDraw.floodfill(candidates, (x, y), 128)
    for y in range(height):
        for x in (0, width - 1):
            if candidates.getpixel((x, y)) == 255:
                ImageDraw.floodfill(candidates, (x, y), 128)
    removed = candidates.point(lambda value: 255 if value == 128 else 0)
    visible_removed = ImageChops.multiply(removed, alpha)
    if sum(value * count for value, count in enumerate(visible_removed.histogram())) < width * height * 255 * MIN_KEYED_FRACTION:
        return image, False
    output = image.copy()
    output.putalpha(ImageChops.subtract(alpha, removed))
    return output, True


def process_png(
    payload: bytes,
    *,
    chroma_key: tuple[int, int, int] | None,
    trim: bool,
    padding_ratio: float = DEFAULT_PADDING_RATIO,
    padding_pixels: int | None = None,
    background_key: tuple[int, int, int] | None = None,
) -> ProcessedImage:
    image = _open_rgba(payload, max_pixels=MAX_SOURCE_IMAGE_PIXELS)
    operations: list[str] = []
    if chroma_key is not None:
        image, applied = _apply_chroma_key(image, chroma_key)
        if applied:
            operations.append("chroma_key")
        if background_key is not None and math.dist(background_key, chroma_key) > CHROMA_THRESHOLD:
            image, recovered = _remove_recovered_background(image, background_key)
            if recovered:
                operations.append("recovered_background")
    if trim:
        alpha = image.getchannel("A")
        bounds = alpha.point(lambda value: 255 if value >= 8 else 0).getbbox()
        if bounds:
            image = image.crop(bounds)
        operations.append("trim_bounds")
    if padding_pixels is not None:
        pad_x = pad_y = max(0, int(padding_pixels))
    else:
        ratio = max(0.0, min(float(padding_ratio), 0.25))
        pad_x = max(1, int(image.width * ratio)) if ratio else 0
        pad_y = max(1, int(image.height * ratio)) if ratio else 0
    if pad_x or pad_y:
        width = image.width + pad_x * 2
        height = image.height + pad_y * 2
        if width * height > MAX_PROCESSED_IMAGE_PIXELS:
            raise ValueError("processed image dimensions exceed the pixel limit")
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        canvas.alpha_composite(image, (pad_x, pad_y))
        image = canvas
        operations.append("normalize_padding")
    payload = _png_bytes(image)
    return ProcessedImage(
        png_bytes=payload,
        width=image.width,
        height=image.height,
        operations_applied=tuple(operations),
    )


def slice_grid(payload: bytes, *, rows: int, cols: int) -> list[AtlasCell]:
    if rows < 1 or cols < 1:
        raise ValueError("grid rows and columns must be positive")
    image = _open_rgba(payload, max_pixels=MAX_PROCESSED_IMAGE_PIXELS)
    cells: list[AtlasCell] = []
    for row in range(rows):
        for column in range(cols):
            box = (
                round(column * image.width / cols),
                round(row * image.height / rows),
                round((column + 1) * image.width / cols),
                round((row + 1) * image.height / rows),
            )
            if box[2] <= box[0] or box[3] <= box[1]:
                raise ValueError("grid cell dimensions are empty")
            cropped = image.crop(box)
            cells.append(
                AtlasCell(
                    index=row * cols + column,
                    png_bytes=_png_bytes(cropped),
                    width=cropped.width,
                    height=cropped.height,
                )
            )
    return cells


def atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError("image output path must not use symlinks")
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=path.parent,
            prefix=f".{path.name}.",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def prepare(
    source: Path,
    output: Path,
    asset_id: str,
    padding: int = 32,
    chroma_key: str | None = None,
) -> dict:
    if not asset_id.strip():
        return {"ok": False, "error": {"stage": "input", "code": "INVALID_ASSET_ID"}}
    if source.is_symlink() or not source.is_file():
        return {
            "ok": False,
            "error": {"stage": "input", "code": "SOURCE_NOT_FOUND", "path": str(source)},
        }
    try:
        parsed_chroma_key = parse_chroma_key(chroma_key)
        processed = process_png(
            source.read_bytes(),
            chroma_key=parsed_chroma_key,
            trim=True,
            padding_pixels=max(0, padding),
        )
        if parsed_chroma_key is not None and "chroma_key" not in processed.operations_applied:
            raise ValueError("requested chroma backdrop was not detected")
        atomic_write(output, processed.png_bytes)
    except (OSError, ValueError) as exc:
        return {
            "ok": False,
            "error": {
                "stage": "prepare",
                "code": "IMAGE_PREPARE_FAILED",
                "message": str(exc),
            },
        }
    return {
        "ok": True,
        "asset_id": asset_id.strip(),
        "source_path": str(source.resolve()),
        "prepared_path": str(output.resolve()),
        "uploaded": False,
        "width": processed.width,
        "height": processed.height,
        "operations_applied": list(processed.operations_applied),
    }


def main() -> int:
    parser = argparse.ArgumentParser(prog="prepare_subject.py")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--asset-id", required=True)
    parser.add_argument("--padding", type=int, default=32)
    parser.add_argument("--chroma-key")
    args = parser.parse_args()
    result = prepare(
        args.input,
        args.output,
        args.asset_id,
        max(args.padding, 0),
        args.chroma_key,
    )
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "AtlasCell",
    "ProcessedImage",
    "atomic_write",
    "prepare",
    "parse_chroma_key",
    "process_png",
    "slice_grid",
]
