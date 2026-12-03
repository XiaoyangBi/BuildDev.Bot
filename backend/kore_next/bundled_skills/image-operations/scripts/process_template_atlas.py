#!/usr/bin/env python3
"""Cut a sheet painted over a known grid template, and accept it by measurement."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from io import BytesIO
import json
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

from prepare_subject import atomic_write


# Every acceptance rule is a number measured on the returned sheet. A failed
# rule is retryable: the same template usually passes on the next generation.
RATIO_TOLERANCE = 0.02
MIN_GUTTER_KEPT = 0.85
MAX_EDGE_CONTACT = 0.02
MIN_SUBJECT_AREA = 0.03
MAX_TILE_UNFILLED = 0.03
GUTTER_MATCH = 90
BACKDROP_MATCH = 8
PURE_BACKDROP_MATCH = 3
TILE_UNFILLED_MATCH = 24
FRAME_MATCH = 28
FRAME_LINE_COVERAGE = 0.92
FRAME_END_COVERAGE = 0.5
# A painted margin ends over a few soft pixels, not on one line.
FRAME_EDGE_SOFTNESS = 4
MIN_FRAME_PIXELS = 3
MAX_FRAME_SHARE = 0.06
# Cell and gutter meet in a few antialiased pixels that match neither colour.
CELL_INSET = 5
# An enclosed pocket counts as backdrop only when a flat region this wide fits in it,
# which keeps specular highlights and thin white details.
HOLE_CORE = 9
CUTOUT_PADDING = 32


class TemplateAtlasError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class TemplateLayout:
    kind: str
    width: int
    height: int
    boxes: tuple[tuple[int, int, int, int], ...]
    cell_color: tuple[int, int, int]
    gutter_color: tuple[int, int, int]

    @classmethod
    def load(cls, path: Path) -> "TemplateLayout":
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw.get("kind") not in {"cutout", "tile"} or not raw.get("boxes"):
            raise TemplateAtlasError("INVALID_LAYOUT", "layout file is not a series layout")
        return cls(
            kind=raw["kind"],
            width=int(raw["width"]),
            height=int(raw["height"]),
            boxes=tuple(tuple(int(value) for value in box) for box in raw["boxes"]),
            cell_color=tuple(raw["cell_color"]),
            gutter_color=tuple(raw["gutter_color"]),
        )


class TemplateAtlas:
    """One generated sheet measured and cut against the template it was painted over."""

    def __init__(self, sheet: Image.Image, layout: TemplateLayout) -> None:
        self.sheet = sheet.convert("RGB")
        self.layout = layout
        self.scale_x = self.sheet.width / layout.width
        self.scale_y = self.sheet.height / layout.height

    @staticmethod
    def _near(image: Image.Image, color: tuple[int, int, int], tolerance: int) -> Image.Image:
        """Mask (L, 0/255) of pixels within `tolerance` of `color` on every channel."""
        difference = ImageChops.difference(image, Image.new("RGB", image.size, color))
        red, green, blue = difference.split()
        worst = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        return worst.point(lambda value: 255 if value <= tolerance else 0)

    @staticmethod
    def _coverage(mask: Image.Image) -> float:
        return ImageStat.Stat(mask).mean[0] / 255

    @staticmethod
    def _reaching_border(mask: Image.Image) -> Image.Image:
        """Pixels of `mask` connected to the image border through `mask`."""
        framed = Image.new("L", (mask.width + 2, mask.height + 2), 255)
        framed.paste(mask, (1, 1))
        ImageDraw.floodfill(framed, (0, 0), 128)
        reached = framed.point(lambda value: 255 if value == 128 else 0)
        return reached.crop((1, 1, mask.width + 1, mask.height + 1))

    def require_template_kept(self) -> None:
        expected = self.layout.width / self.layout.height
        actual = self.sheet.width / self.sheet.height
        if abs(actual - expected) / expected > RATIO_TOLERANCE:
            raise TemplateAtlasError(
                "SHEET_RATIO_MISMATCH",
                f"sheet aspect {actual:.3f} differs from template aspect {expected:.3f}",
            )
        gutters = Image.new("L", (self.layout.width, self.layout.height), 255)
        draw = ImageDraw.Draw(gutters)
        for left, top, right, bottom in self.layout.boxes:
            # Skip the antialiased rim so only unambiguous gutter pixels are counted.
            draw.rectangle(
                (left - CELL_INSET, top - CELL_INSET, right + CELL_INSET, bottom + CELL_INSET),
                fill=0,
            )
        gutters = gutters.resize(self.sheet.size, Image.NEAREST)
        # What the cut needs is gutters with nothing painted in them. The model sometimes
        # repaints them as a flat paper margin, which is as good as the template colour.
        # What the cut needs is gutters with no artwork in them. The model often repaints
        # part of them as one flat paper margin, which leaves the cells where they were;
        # real sheets show the template colour, that margin colour, or both.
        flat = ImageChops.lighter(
            self._near(self.sheet, self.layout.gutter_color, GUTTER_MATCH),
            self._near(self.sheet, self._median_color(gutters), FRAME_MATCH),
        )
        share = self._coverage(ImageChops.multiply(flat, gutters)) / max(
            self._coverage(gutters), 1e-9
        )
        if share < MIN_GUTTER_KEPT:
            raise TemplateAtlasError(
                "GRID_MOVED",
                f"artwork covers {1 - share:.0%} of the template gutters; the cells were re-laid out",
            )

    def _median_color(self, region: Image.Image) -> tuple[int, int, int]:
        step = max(1, min(self.sheet.size) // 160)
        pixels = [
            self.sheet.getpixel((x, y))
            for y in range(0, self.sheet.height, step)
            for x in range(0, self.sheet.width, step)
            if region.getpixel((x, y))
        ]
        if not pixels:
            return self.layout.gutter_color
        return tuple(sorted(p[channel] for p in pixels)[len(pixels) // 2] for channel in range(3))

    def _cell(self, box: tuple[int, int, int, int]) -> Image.Image:
        left, top, right, bottom = box
        return self.sheet.crop(
            (
                int(left * self.scale_x) + CELL_INSET,
                int(top * self.scale_y) + CELL_INSET,
                int(right * self.scale_x) - CELL_INSET,
                int(bottom * self.scale_y) - CELL_INSET,
            )
        )

    def cut(self) -> list[Image.Image]:
        self.require_template_kept()
        cutter = self._cutout if self.layout.kind == "cutout" else self._tile
        return [cutter(index, self._cell(box)) for index, box in enumerate(self.layout.boxes)]

    def _cutout(self, index: int, cell: Image.Image) -> Image.Image:
        backdrop = ImageChops.lighter(
            self._near(cell, self.layout.cell_color, BACKDROP_MATCH),
            self._near(cell, self.layout.gutter_color, GUTTER_MATCH),
        )
        removed = self._reaching_border(backdrop)
        # Pockets the subject encloses (a mug handle, gaps between leaves) never reach
        # the border. Only exact-backdrop regions with a flat core count, so highlights stay.
        pure = ImageChops.multiply(
            self._near(cell, self.layout.cell_color, PURE_BACKDROP_MATCH),
            ImageChops.invert(removed),
        )
        cores = pure.filter(ImageFilter.MinFilter(HOLE_CORE))
        pockets = ImageChops.multiply(cores.filter(ImageFilter.MaxFilter(HOLE_CORE + 2)), pure)
        alpha = ImageChops.invert(ImageChops.lighter(removed, pockets))
        alpha = alpha.filter(ImageFilter.MinFilter(3))
        bounds = alpha.getbbox()
        if bounds is None or self._coverage(alpha) < MIN_SUBJECT_AREA:
            raise TemplateAtlasError("EMPTY_CELL", f"cell {index} holds no subject")
        ring = Image.new("L", alpha.size, 255)
        ImageDraw.Draw(ring).rectangle((1, 1, alpha.width - 2, alpha.height - 2), fill=0)
        contact = self._coverage(ImageChops.multiply(alpha, ring)) / self._coverage(ring)
        if contact > MAX_EDGE_CONTACT:
            raise TemplateAtlasError(
                "SUBJECT_TOUCHES_EDGE", f"cell {index} subject runs into the cell edge"
            )
        subject = cell.convert("RGBA")
        subject.putalpha(alpha)
        subject = subject.crop(bounds)
        padded = Image.new(
            "RGBA",
            (subject.width + 2 * CUTOUT_PADDING, subject.height + 2 * CUTOUT_PADDING),
            (0, 0, 0, 0),
        )
        padded.paste(subject, (CUTOUT_PADDING, CUTOUT_PADDING))
        return padded

    def _tile(self, index: int, cell: Image.Image) -> Image.Image:
        unfilled = self._coverage(self._near(cell, self.layout.cell_color, TILE_UNFILLED_MATCH))
        if unfilled > MAX_TILE_UNFILLED:
            raise TemplateAtlasError(
                "TILE_UNFILLED", f"cell {index} left {unfilled:.0%} of its rectangle unpainted"
            )
        return cell.crop(self._inside_frame(cell))

    def _inside_frame(self, cell: Image.Image) -> tuple[int, int, int, int]:
        """Box without the flat margins the model left along the cell's sides."""
        width, height = cell.size

        def band(lines: list[tuple[int, int, int, int]]) -> int:
            # A margin is a flat band that ends close to the edge. Sky or sea that stays
            # flat past the cap is picture, so it is left alone.
            pixels = list(cell.crop(lines[0]).getdata())
            reference = tuple(
                sorted(pixel[channel] for pixel in pixels)[len(pixels) // 2] for channel in range(3)
            )
            match = self._near(cell, reference, FRAME_MATCH)
            for depth, line in enumerate(lines):
                coverage = self._coverage(match.crop(line))
                if coverage >= FRAME_LINE_COVERAGE:
                    continue
                # A margin stops at one hard line across the whole side. A motif entering
                # a flat ground thins the match gradually, and that ground is picture.
                ahead = lines[depth : depth + FRAME_EDGE_SOFTNESS]
                hard_stop = min(self._coverage(match.crop(item)) for item in ahead) < FRAME_END_COVERAGE
                return depth if hard_stop and depth >= MIN_FRAME_PIXELS else 0
            return 0

        reach_x, reach_y = int(width * MAX_FRAME_SHARE), int(height * MAX_FRAME_SHARE)
        top = band([(0, y, width, y + 1) for y in range(reach_y)])
        bottom = band([(0, height - 1 - y, width, height - y) for y in range(reach_y)])
        left = band([(x, 0, x + 1, height) for x in range(reach_x)])
        right = band([(width - 1 - x, 0, width - x, height) for x in range(reach_x)])
        return (left, top, width - right, height - bottom)


def process_template_atlas(source: Path, layout_path: Path, output_dir: Path) -> dict[str, object]:
    try:
        if source.is_symlink() or not source.is_file():
            raise TemplateAtlasError("SOURCE_NOT_FOUND", "sheet image is missing")
        layout = TemplateLayout.load(layout_path)
        with Image.open(source) as opened:
            cells = TemplateAtlas(opened, layout).cut()
        output_dir.mkdir(parents=True, exist_ok=True)
        if output_dir.is_symlink():
            raise TemplateAtlasError("INVALID_OUTPUT_DIR", "output directory must not be a symlink")
        paths = []
        for index, cell in enumerate(cells):
            path = output_dir / f"cell-{index}.png"
            buffer = BytesIO()
            cell.save(buffer, format="PNG")
            atomic_write(path, buffer.getvalue())
            paths.append(str(path.resolve()))
    except TemplateAtlasError as error:
        return {"ok": False, "error": {"stage": "process", "code": error.code, "message": str(error)}}
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {
            "ok": False,
            "error": {"stage": "process", "code": "TEMPLATE_ATLAS_FAILED", "message": str(error)},
        }
    return {"ok": True, "kind": layout.kind, "usage_paths": paths}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="process_template_atlas.py")
    parser.add_argument("--input", required=True)
    parser.add_argument("--layout", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args(argv)
    result = process_template_atlas(Path(args.input), Path(args.layout), Path(args.output_dir))
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
