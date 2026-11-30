#!/usr/bin/env python3
"""Validate, render, and add newly drawn SVG mashups in the grid's canonical paths."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import fcntl
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import grid
from number_stacks import CANVAS, SIZE, SVG, SVG_NS, LINK_NS


SVG_ELEMENTS = frozenset("""
    svg title desc defs g symbol use path rect circle ellipse line polygon polyline
    clipPath mask linearGradient radialGradient stop pattern marker style filter
    feGaussianBlur feOffset feColorMatrix feComponentTransfer feFuncR feFuncG feFuncB
    feFuncA feComposite feBlend feFlood feMerge feMergeNode feMorphology
""".split())
XML_NS = "http://www.w3.org/XML/1998/namespace"
ILLUSTRATOR = "{http://ns.adobe.com/AdobeIllustrator/10.0/}"
XML_DECLARATION = re.compile(r"\A\s*<\?xml\s+[^?]*\?>", re.IGNORECASE)
FRAGMENT = re.compile(r"#[^\s#()'\"\\]+")
URL_REFERENCE = re.compile(r"\burl\s*\(\s*(['\"]?)([^)'\"]+)\1\s*\)", re.IGNORECASE)
TITLE_SEPARATOR = " × "
MIN_PADDING = 9


@dataclass(frozen=True)
class Draft:
    source: Path
    key: tuple
    operands: tuple[str, str]
    target: Path
    reversed: bool


@dataclass(frozen=True)
class Export:
    draft: Draft
    title: str
    svg: bytes
    png: bytes
    pixel_hash: str
    padding: int

    def record(self):
        return {
            "source": str(self.draft.source),
            "title": self.title,
            "svg": str(self.draft.target),
            "png": str(self.draft.target.with_suffix(".png")),
            "svg_bytes": len(self.svg),
            "png_bytes": len(self.png),
            "pixels_sha256": self.pixel_hash,
            "padding": self.padding,
        }


def discover(inputs, bases):
    sources = set()
    for entry in inputs:
        files = sorted(entry.glob("*.svg")) if entry.is_dir() else [entry]
        if not files:
            raise ValueError(f"{entry} contains no SVGs")
        for file in files:
            if not file.is_file() or file.suffix != ".svg":
                raise ValueError(f"expected an SVG: {file}")
            sources.add(file.resolve())

    drafts = []
    seen = set()
    for source in sorted(sources):
        codes = source.stem.split("_")
        if len(codes) != 2 or not all(grid.SLUG.fullmatch(code) for code in codes):
            raise ValueError(f"{source.name}: expected two codepoint slugs separated by an underscore")
        ordered = tuple(grid.normalize(grid.sequence(code)) for code in codes)
        key = grid.pair_key(*ordered)
        if set(key) - bases.keys():
            raise ValueError(f"{source.name}: one or both operands are outside the eligible roster")
        if key in seen:
            raise ValueError(f"{source.name}: the incoming batch contains this unordered pair twice")
        seen.add(key)
        operands = tuple(bases[code]["slug"] for code in key)
        _, relative = grid.asset_path(*operands)
        drafts.append(Draft(source, key, operands, Path(relative).relative_to("extensions"), ordered != key))
    return drafts


def check_vacancies(drafts, official, directory):
    complete, partial = grid.extension_pairs()
    occupied = official | complete | partial
    if directory != grid.ROOT / "extensions":
        occupied.update(
            grid.filename_key(path.name)
            for path in directory.glob("*/*")
            if path.suffix in {".svg", ".png"}
        )
    for draft in drafts:
        if draft.key in occupied:
            raise ValueError(f"{draft.source.name}: an official or extension asset already occupies this pair")
        for path in (draft.target, draft.target.with_suffix(".png")):
            target = directory / path
            if target.parent.is_symlink() or target.exists() or target.is_symlink():
                raise ValueError(f"{target}: import would overwrite a file or follow a directory symlink")


def check_scope(drafts, official, bases):
    incoming = {draft.key for draft in drafts}
    eligible_official = grid.grid_scope(official, bases)
    omitted = {
        (left, right)
        for left, right, omission in grid.uncovered_grid_pairs(bases, eligible_official, set())
        if omission and (left, right) in incoming
    }
    for draft in drafts:
        if draft.key in omitted:
            raise ValueError(f"{draft.source.name}: the original catalog does not connect these subgroups")


def inspect_references(value, ids, css=False):
    if "\\" in value or "/*" in value or (css and "@" in value):
        raise ValueError("unsupported stylesheet syntax")
    for match in URL_REFERENCE.finditer(value):
        reference = match[2].strip()
        if not FRAGMENT.fullmatch(reference) or reference[1:] not in ids:
            raise ValueError(f"external or unresolved paint URL: {reference}")
    if re.search(r"\burl\s*\(", URL_REFERENCE.sub("", value), re.IGNORECASE):
        raise ValueError("malformed paint URL")


def read_svg(draft, bases):
    original = draft.source.read_text(encoding="utf-8-sig")
    artwork = XML_DECLARATION.sub("", original, count=1)
    if "<?" in artwork or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", artwork, re.IGNORECASE):
        raise ValueError("document types, entities, and processing instructions are unsupported")
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    root = ET.fromstring(artwork, parser=parser)
    if (
        root.tag != SVG + "svg" or root.get("width") != str(SIZE) or root.get("height") != str(SIZE)
        or root.get("viewBox", "").split() != ["0", "0", str(CANVAS), str(CANVAS)]
    ):
        raise ValueError(f"expected an SVG with {SIZE} × {SIZE} dimensions and 0 0 {CANVAS} {CANVAS} viewBox")

    titles = root.findall(SVG + "title")
    if len(titles) != 1 or len(titles[0]):
        raise ValueError("expected one plain top-level title")
    labels = [label.strip() for label in (titles[0].text or "").split(TITLE_SEPARATOR)]
    if draft.reversed:
        labels.reverse()
    expected = [bases[key]["name"] for key in draft.key]
    if [label.casefold() for label in labels] != [name.casefold() for name in expected]:
        raise ValueError(f"title must identify both operands as {TITLE_SEPARATOR.join(expected)}")
    title = TITLE_SEPARATOR.join(labels)
    titles[0].text = title

    for node in root.iter():
        node.attrib.pop(ILLUSTRATOR + "extraneous", None)
        for metadata in node.findall(ILLUSTRATOR + "aipgf"):
            node.remove(metadata)
    nodes = [node for node in root.iter() if node.tag is not ET.Comment]
    ids = {node.get("id") for node in nodes if node.get("id")}
    if len(ids) != sum(bool(node.get("id")) for node in nodes):
        raise ValueError("SVG has duplicate IDs")
    for node in nodes:
        if not node.tag.startswith(SVG) or node.tag.removeprefix(SVG) not in SVG_ELEMENTS:
            raise ValueError(f"unsupported vector element: {node.tag}")
        if node.tag == SVG + "style" and node.text:
            inspect_references(node.text, ids, css=True)
        for key, value in node.attrib.items():
            attribute = key.rsplit("}", 1)[-1]
            namespace = key.rsplit("}", 1)[0].removeprefix("{") if "}" in key else None
            if (
                attribute.lower().startswith("on") or attribute == "base"
                or namespace not in {None, SVG_NS, LINK_NS, XML_NS}
            ):
                raise ValueError(f"unsupported vector attribute: {key}")
            if attribute == "href" and (not FRAGMENT.fullmatch(value) or value[1:] not in ids):
                raise ValueError(f"external or unresolved vector reference: {value}")
            inspect_references(value, ids, css=attribute == "style")
        if node.get("d"):
            node.set("d", " ".join(node.get("d").split()))

    attribution = " ".join(
        node.text or "" for node in root.iter()
        if node.tag in {ET.Comment, SVG + "desc"}
    )
    if not all(re.search(pattern, attribution, re.IGNORECASE) for pattern in (
        r"\bNoto(?:\s+Color)?\s+Emoji\b",
        r"(?:\bCopyright\s*(?:©\s*)?|©\s*)2013\s+Google\b",
        r"\bApache(?:\s+License)?(?:[\s,]+Version)?[\s,-]+2\.0\b",
    )):
        raise ValueError("missing Noto Emoji, Google copyright, or Apache 2.0 credit in a description or comment")

    for node in root.iter():
        if node.text is not None and not node.text.strip():
            node.text = None
        if node.tail is not None and not node.tail.strip():
            node.tail = None
    root.text = "\n"
    for child in root:
        child.tail = "\n"
    compact = "\n".join(line.rstrip() for line in ET.tostring(root, encoding="unicode").split("\n"))
    return title, (compact + "\n").encode("utf-8")


def read_pixels(data):
    from PIL import Image

    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (SIZE, SIZE):
            raise ValueError(f"expected a {SIZE} × {SIZE} PNG")
        rgba = image.convert("RGBA")
    bounds = rgba.getchannel("A").getbbox()
    if bounds is None:
        raise ValueError("the rendered PNG is blank")
    left, top, right, bottom = bounds
    padding = min(left, top, SIZE - right, SIZE - bottom)
    if padding < MIN_PADDING:
        raise ValueError(f"PNG padding is {padding}px; expected at least {MIN_PADDING}px")
    return rgba.tobytes(), padding


def render(draft, bases):
    import oxipng
    from resvg_py import svg_to_bytes

    try:
        title, svg = read_svg(draft, bases)
        original = svg_to_bytes(svg_string=svg.decode("utf-8"), width=SIZE, height=SIZE, skip_system_fonts=True)
        compressed = oxipng.optimize_from_memory(original, level=1)
        png = compressed if len(compressed) < len(original) else original
        pixels, padding = read_pixels(original)
        if read_pixels(png)[0] != pixels:
            raise ValueError("optimized PNG pixels differ from the SVG render")
        return Export(draft, title, svg, png, sha256(pixels).hexdigest(), padding)
    except (OSError, ValueError, RuntimeError, ET.ParseError) as error:
        raise ValueError(f"{draft.source.name}: {error}") from error


def publish(exports, drafts, official, directory):
    directory.mkdir(parents=True, exist_ok=True)
    lock = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        # Keep concurrent imports for this output root from racing occupancy checks.
        fcntl.flock(lock, fcntl.LOCK_EX)
        check_vacancies(drafts, official, directory)
        with TemporaryDirectory(prefix=".mashups-", dir=directory) as staging:
            pending = []
            for result in exports:
                svg = result.draft.target
                for relative, data in ((svg, result.svg), (svg.with_suffix(".png"), result.png)):
                    source = Path(staging) / relative.name
                    source.write_bytes(data)
                    pending.append((source, directory / relative))
            installed = []
            try:
                for source, target in pending:
                    target.parent.mkdir(exist_ok=True)
                    os.link(source, target)
                    installed.append((source, target))
            except BaseException:
                for source, target in reversed(installed):
                    if target.exists() and source.samefile(target):
                        target.unlink()
                raise
    finally:
        os.close(lock)


def main():
    parser = ArgumentParser(
        description=__doc__,
        epilog="Dependencies: python -m pip install Pillow resvg-py==0.5.0 pyoxipng==9.1.1",
    )
    parser.add_argument("inputs", nargs="+", type=Path, help="SVG files or directories of SVG drafts")
    parser.add_argument("--output", type=Path, default=grid.ROOT / "extensions",
                        help="destination extensions tree, or a scratch tree for visual review")
    parser.add_argument("--manifest", type=Path, default=grid.DEFAULT_MANIFEST)
    parser.add_argument("--dry-run", action="store_true", help="render and verify the batch without writing files")
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1))
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    os.environ.setdefault("RAYON_NUM_THREADS", "1")
    directory = args.output.resolve()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        bases = grid.base_index(manifest["bases"])
        drafts = discover(args.inputs, bases)
        official = grid.official_pairs(manifest)
        check_scope(drafts, official, bases)
        check_vacancies(drafts, official, directory)
        with ThreadPoolExecutor(max_workers=args.jobs) as workers:
            exports = list(workers.map(lambda draft: render(draft, bases), drafts))
        if len({result.pixel_hash for result in exports}) != len(exports):
            raise ValueError("two or more incoming pairs render to identical pixels")
        if not args.dry_run:
            publish(exports, drafts, official, directory)
    except (OSError, ValueError, ImportError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps({
        "output": str(directory),
        "dry_run": args.dry_run,
        "affected_bases": sorted({operand for draft in drafts for operand in draft.operands}),
        "mashups": [result.record() for result in exports],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
