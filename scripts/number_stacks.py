#!/usr/bin/env python3
"""Render numbered stacks of the pinned 2D Noto emoji listed in the grid data."""

from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parent.parent
NOTO_COMMIT = "99701e07d3d1fe1bdbcdb14964547f0fd592966f"
NOTO_TREE = f"https://github.com/googlefonts/noto-emoji/tree/{NOTO_COMMIT}"
NOTO_RAW = f"https://raw.githubusercontent.com/googlefonts/noto-emoji/{NOTO_COMMIT}"
SVG_NS = "http://www.w3.org/2000/svg"
LINK_NS = "http://www.w3.org/1999/xlink"
SVG = f"{{{SVG_NS}}}"
LINK = f"{{{LINK_NS}}}"
CANVAS = 128
SIZE = 534
PROBE = 384
ART_SPAN = 114
UNIT_ID = "number-stack-art"
SLUG_PATTERN = re.compile(r"u[0-9a-f]{4,6}(?:-u[0-9a-f]{4,6})*")
NOTO_PATH_PATTERN = re.compile(r"2D/svg/emoji_u[0-9a-f]{4,6}(?:_[0-9a-f]{4,6})*\.svg")
NUMBER_CODES = {**{count: f"u{ord(str(count)):04x}-ufe0f-u20e3" for count in range(1, 10)}, 10: "u1f51f"}

ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", LINK_NS)


@dataclass(frozen=True)
class Layout:
    positions: tuple[tuple[float, float], ...]
    width: float
    height: float
    scale: float
    score: float


def load_manifest(path, subjects):
    data = json.loads(path.read_text(encoding="utf-8"))
    bases = data["stack_bases"]
    if not bases:
        raise ValueError("manifest has no stack bases")
    numbers = {row["count"]: row["slug"] for row in data["number_tokens"]}
    if numbers != NUMBER_CODES or len(data["number_tokens"]) != 10:
        raise ValueError("number_tokens must contain the canonical keycaps for 1 through 10")
    seen = set()
    for base in bases:
        slug, source, name = (base[key] for key in ("slug", "noto_path", "name"))
        if not SLUG_PATTERN.fullmatch(slug) or not NOTO_PATH_PATTERN.fullmatch(source) or not name:
            raise ValueError(f"invalid stack base: {base!r}")
        if slug in seen:
            raise ValueError(f"repeated stack base: {slug}")
        seen.add(slug)
    if subjects:
        missing = set(subjects) - seen
        if missing:
            raise ValueError(f"base is not eligible for stacks: {', '.join(sorted(missing))}")
        bases = [base for base in bases if base["slug"] in subjects]
    return bases


def read_noto_source(path, local):
    if local is not None:
        source = local / path
        if not source.is_file():
            source = local / Path(path).name
        return source.read_bytes()
    for attempt in range(3):
        try:
            with urlopen(f"{NOTO_RAW}/{path}", timeout=25) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise
        except (URLError, TimeoutError):
            if attempt == 2:
                raise


def read_unit(data):
    unit = ET.fromstring(data)
    if unit.tag != f"{SVG}svg" or "viewBox" not in unit.attrib:
        raise ValueError("expected a Noto SVG with a viewBox")
    if any(node.get("id") == UNIT_ID for node in unit.iter()):
        raise ValueError(f"source already contains reserved ID {UNIT_ID}")
    forbidden = {f"{SVG}{kind}" for kind in ("script", "image", "foreignObject", "text")}
    for node in unit.iter():
        if node.tag in forbidden:
            raise ValueError(f"unsupported element in Noto source: {node.tag}")
        for attr in ("href", f"{LINK}href"):
            if target := node.get(attr):
                if not target.startswith("#"):
                    raise ValueError(f"external reference in Noto source: {target}")
        if node.get("d"):
            node.set("d", " ".join(node.get("d").split()))
        if node.tail and not node.tail.strip():
            node.tail = None
        if node.text and not node.text.strip():
            node.text = None
    for attr in ("x", "y"):
        unit.attrib.pop(attr, None)
    unit.set("width", str(CANVAS))
    unit.set("height", str(CANVAS))
    return unit


def max_occlusion(mask, positions):
    """Count the opaque pixels a later copy covers in any earlier copy."""
    from PIL import Image, ImageChops

    width, height = mask.size
    opaque = mask.histogram()[255]
    maximum = 0
    for index, (x, y) in enumerate(positions):
        covered = Image.new("L", mask.size)
        for other_x, other_y in positions[index + 1:]:
            dx, dy = round(other_x - x), round(other_y - y)
            left, top = max(0, dx), max(0, dy)
            right, bottom = min(width, width + dx), min(height, height + dy)
            if left < right and top < bottom:
                other = mask.crop((left - dx, top - dy, right - dx, bottom - dy))
                covered.paste(255, (left, top, right, bottom), other)
        hidden = ImageChops.multiply(mask, covered).histogram()[255]
        maximum = max(maximum, hidden)
    return maximum / opaque


def place_stacks(mask, count):
    width, height = mask.size
    if count == 1:
        scale = ART_SPAN / max(width, height)
        return Layout(((0, 0),), width, height, scale, scale)

    horizontal_pitch = max(width * 1.075, width + 8)
    lean = min(width * 0.043, height * 0.05)
    candidates = []
    for row_count in range(2, count + 1):
        length, extra = divmod(count, row_count)
        lengths = [length] * (row_count - extra) + [length + 1] * extra
        for vertical_ratio in (0.90, 0.93, 0.96, 1.025):
            vertical_pitch = height * vertical_ratio
            positions = [
                (horizontal_pitch * (column - (row_length - 1) / 2) + lean * (-1) ** row,
                 vertical_pitch * row)
                for row, row_length in enumerate(lengths)
                for column in range(row_length)
            ]
            min_x = min(x for x, y in positions)
            span_x = max(x for x, y in positions) - min_x + width
            span_y = max(y for x, y in positions) + height
            scale = ART_SPAN / max(span_x, span_y)

            # Legible copies take priority. Favor a slightly wider base and close tiers in a tie.
            preference = (0.006 if extra else 0) + 0.013 * (1.025 - vertical_ratio) / 0.125
            candidates.append(Layout(tuple((x - min_x, y) for x, y in positions),
                                     span_x, span_y, scale, scale * (1 + preference)))
    for candidate in sorted(candidates, key=lambda layout: layout.score, reverse=True):
        if max_occlusion(mask, candidate.positions) <= 0.042:
            return candidate
    raise ValueError("could not arrange a legible stack")


def stack_svg(unit, source, name, count, bounds, layout):
    scale = layout.scale * PROBE / CANVAS
    margin_x = (CANVAS - layout.width * layout.scale) / 2
    margin_y = (CANVAS - layout.height * layout.scale) / 2
    root = ET.Element(f"{SVG}svg", {
        "width": str(SIZE), "height": str(SIZE), "viewBox": f"0 0 {CANVAS} {CANVAS}",
    })
    ET.SubElement(root, f"{SVG}title").text = f"{name[:1].upper() + name[1:]} × {count}"
    root.append(ET.Comment(
        f" Contains modified Noto Emoji artwork. Copyright 2013 Google, Inc. Apache-2.0."
        f" Source: {NOTO_TREE}/{source} "
    ))
    defs = ET.SubElement(root, f"{SVG}defs")
    ET.SubElement(defs, f"{SVG}g", {"id": UNIT_ID}).append(unit)
    for x, y in layout.positions:
        dx = margin_x + (x - bounds[0]) * layout.scale
        dy = margin_y + (y - bounds[1]) * layout.scale
        ET.SubElement(root, f"{SVG}use", {
            f"{LINK}href": f"#{UNIT_ID}",
            "transform": f"translate({dx:.6f} {dy:.6f}) scale({scale:.6f})",
        })
    for child in root:
        child.tail = "\n"
    root.text = "\n"
    serialized = ET.tostring(root, encoding="unicode")
    return "\n".join(line.rstrip() for line in serialized.split("\n")) + "\n"


def read_png(data):
    from PIL import Image

    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (SIZE, SIZE):
            raise ValueError("expected a 534 × 534 PNG")
        pixels = image.convert("RGBA")
    alpha = pixels.getchannel("A")
    bounds = alpha.getbbox()
    if bounds is None or min(bounds[0], bounds[1], SIZE - bounds[2], SIZE - bounds[3]) < 20:
        raise ValueError("PNG has missing artwork or insufficient transparent padding")
    return pixels


def verify_svg(svg, count):
    root = ET.fromstring(svg)
    if root.tag != f"{SVG}svg" or any(root.get(key) != value for key, value in {
        "width": str(SIZE), "height": str(SIZE), "viewBox": f"0 0 {CANVAS} {CANVAS}",
    }.items()):
        raise ValueError("unexpected SVG canvas")
    units = root.findall(f"{SVG}defs/{SVG}g[@id='{UNIT_ID}']")
    uses = root.findall(f"{SVG}use")
    if len(units) != 1 or len(uses) != count:
        raise ValueError(f"expected exactly {count} uses of one source glyph")
    transforms = {use.get("transform") for use in uses}
    if None in transforms or len(transforms) != count or any(
        use.get(f"{LINK}href") != f"#{UNIT_ID}" for use in uses
    ):
        raise ValueError("copies must have distinct placements and share the same glyph")


def verify_png(original, optimized):
    if read_png(original).tobytes() != read_png(optimized).tobytes():
        raise ValueError("PNG pixels differ from the vector render")


def write_atomic(path, data):
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
        temp_path = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)


def process_base(base, output, local, verify_only):
    from PIL import Image
    from resvg_py import svg_to_bytes

    slug, source = base["slug"], base["noto_path"]
    directory = output / slug
    rendered_bytes = stored_bytes = 0
    if not verify_only:
        import oxipng

        directory.mkdir(parents=True, exist_ok=True)
        unit = read_unit(read_noto_source(source, local))
        probe = svg_to_bytes(svg_string=ET.tostring(unit, encoding="unicode"),
                             width=PROBE, height=PROBE, skip_system_fonts=True)
        with Image.open(BytesIO(probe)) as source_png:
            alpha = source_png.convert("RGBA").getchannel("A")
        bounds = alpha.point([0, 0] + [255] * 254).getbbox()
        if bounds is None:
            raise ValueError("Noto source renders without artwork")
        # Keep faint outlines in the fitted extent and use the actual opaque contour for occlusion.
        opaque = alpha.crop(bounds).point([0] * 128 + [255] * 128)
        if opaque.getbbox() is None:
            opaque = alpha.crop(bounds).point([0, 0] + [255] * 254)

    for count, number in NUMBER_CODES.items():
        stem = f"{slug}_{number}"
        svg_path, png_path = directory / f"{stem}.svg", directory / f"{stem}.png"
        if verify_only:
            svg = svg_path.read_text(encoding="utf-8")
        else:
            svg = stack_svg(unit, source, base["name"], count, bounds, place_stacks(opaque, count))
        verify_svg(svg, count)
        original = svg_to_bytes(svg_string=svg, width=SIZE, height=SIZE, skip_system_fonts=True)
        if verify_only:
            png = png_path.read_bytes()
            verify_png(original, png)
        else:
            compressed = oxipng.optimize_from_memory(original, level=1)
            png = compressed if len(compressed) < len(original) else original
            verify_png(original, png)
            write_atomic(svg_path, svg.encode("utf-8"))
            write_atomic(png_path, png)
        rendered_bytes += len(original)
        stored_bytes += len(png)
    return rendered_bytes, stored_bytes


def main():
    parser = ArgumentParser(
        description="Create exact 1–10-copy number stacks from the pinned Noto 2D SVGs.",
        epilog=f"Artwork pin: {NOTO_TREE}/2D/svg. Install renderer dependencies with "
               "`python -m pip install Pillow resvg-py==0.5.0 pyoxipng==9.1.1`.",
    )
    parser.add_argument("--manifest", type=Path, default=ROOT / "data" / "grid-bases.json",
                        help="grid manifest containing stack_bases and number_tokens (default: data/grid-bases.json)")
    parser.add_argument("--output", type=Path, default=ROOT / "extensions",
                        help="destination containing the per-base directories (default: extensions)")
    parser.add_argument("--noto-source", type=Path,
                        help="offline path to the pinned Noto repository root or its 2D/svg directory")
    parser.add_argument("--base", action="append", metavar="SLUG",
                        help="render only this eligible base, repeatable")
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1),
                        help="parallel per-base workers (default: up to four)")
    parser.add_argument("--verify", action="store_true",
                        help="check existing SVG clone counts and independently match each PNG to its SVG")
    args = parser.parse_args()
    if args.jobs <= 0:
        parser.error("--jobs must be positive")
    try:
        bases = load_manifest(args.manifest, args.base or [])
    except (OSError, TypeError, ValueError, KeyError) as exc:
        parser.error(str(exc))

    errors = []
    rendered_bytes = stored_bytes = 0
    mode = "Verifying" if args.verify else "Rendering"
    print(f"{mode} {len(bases)} bases, {len(bases) * len(NUMBER_CODES)} stacks", flush=True)
    os.environ.setdefault("RAYON_NUM_THREADS", "1")
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        jobs = {pool.submit(process_base, base, args.output, args.noto_source, args.verify): base["slug"]
                for base in bases}
        for done, result in enumerate(as_completed(jobs), start=1):
            try:
                rendered, stored = result.result()
                rendered_bytes += rendered
                stored_bytes += stored
            except Exception as exc:
                errors.append(jobs[result])
                print(f"{jobs[result]}: {exc}", file=sys.stderr, flush=True)
            if done % 20 == 0 or done == len(jobs):
                print(f"{done}/{len(jobs)} bases processed", flush=True)
    if errors:
        print(f"{len(errors)} bases failed: {', '.join(sorted(errors))}", file=sys.stderr)
        return 1
    print(f"{len(bases) * len(NUMBER_CODES)} SVG/PNG pairs verified")
    savings = 100 * (1 - stored_bytes / rendered_bytes)
    print(f"PNG bytes: {rendered_bytes:,} rendered, {stored_bytes:,} stored ({savings:.1f}% smaller)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
