#!/usr/bin/env python3
"""Build a PNG gallery of the extension mashups and stacks for each stack base."""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = Path('/usr/share/fonts/truetype/noto')
SLUG = r'u[\da-f]{4,6}(?:-u[\da-f]{4,6})*'
PAIR = re.compile(rf'({SLUG})_({SLUG})', re.ASCII)
SVG_TITLE = '{http://www.w3.org/2000/svg}title'
BACKGROUND = '#f5f2eb'
HEADINGS = '#272320'
SECONDARY = '#675f58'
CAPTIONS = '#282521'
TILE_WIDTH, TILE_HEIGHT, GAP, MARGIN = 136, 155, 10, 26
ART_SIZE = 108
SCALE = 2
GROUP_ORDER = (
    'Self and other pairings', 'Animals & Nature', 'Food & Drink', 'Activities',
    'Smileys & Emotion', 'People & Body', 'Travel & Places', 'Objects', 'Symbols', 'Flags',
)


def normalize(slug):
    return '-'.join(part for part in slug.split('-') if part != 'ufe0f')


def index_pairs(assets, selected, number_tokens):
    related = defaultdict(list)
    names = {}
    for path in sorted(assets.glob('*/*.png')):
        match = PAIR.fullmatch(path.stem)
        if match is None or path.parent.name != match[1]:
            raise ValueError(f'Invalid extension filename {path}')
        left, right = map(normalize, match.groups())
        if {left, right} & number_tokens or not ({left, right} & selected):
            continue
        title = ElementTree.parse(path.with_suffix('.svg')).getroot().findtext(SVG_TITLE, '')
        left_name, sep, right_name = title.partition(' × ')
        if not all((left_name, sep, right_name)):
            raise ValueError(f'Expected two names in the SVG title for {path}')
        names.setdefault(left, left_name)
        names.setdefault(right, right_name)
        related[left].append((right, right_name, path))
        if left != right:
            related[right].append((left, left_name, path))
    return related, names


@lru_cache(maxsize=None)
def font(font_dir, size, *, bold=False):
    family = 'NotoSans-Bold.ttf' if bold else 'NotoSans-Regular.ttf'
    return ImageFont.truetype(font_dir / family, size * SCALE)


def wrap_caption(draw, label, font_dir):
    for size in range(13, 8, -1):
        style = font(font_dir, size, bold=True)
        lines = ['']
        for word in label.split():
            line = f'{lines[-1]} {word}'.strip()
            if lines[-1] and draw.textlength(line, font=style) > (TILE_WIDTH - 12) * SCALE:
                lines.append(word)
            else:
                lines[-1] = line
        if len(lines) <= 3 and all(draw.textlength(line, font=style) <= (TILE_WIDTH - 12) * SCALE for line in lines):
            return '\n'.join(lines), style
    raise ValueError(f'Caption is too long for a card: {label}')


def draw_tile(image, draw, left, top, label, path, font_dir):
    draw.rounded_rectangle(
        (left * SCALE, top * SCALE, (left + TILE_WIDTH) * SCALE, (top + TILE_HEIGHT) * SCALE),
        radius=12 * SCALE, fill='white', outline='#e5dfd4', width=SCALE,
    )
    with Image.open(path) as tile:
        art = tile.convert('RGBA').resize((ART_SIZE * SCALE,) * 2, Image.Resampling.LANCZOS)
    image.paste(art, ((left + (TILE_WIDTH - ART_SIZE) // 2) * SCALE, (top + 4) * SCALE), art)
    caption, style = wrap_caption(draw, label, font_dir)
    draw.multiline_text(
        ((left + TILE_WIDTH // 2) * SCALE, (top + 130) * SCALE),
        caption, font=style, align='center', anchor='mm', fill=CAPTIONS, spacing=SCALE,
    )


def write_gallery(base, name, sections, output, font_dir, columns):
    grid_width = columns * TILE_WIDTH + (columns - 1) * GAP
    width = max(290, grid_width + 2 * MARGIN)
    tile_start = (width - grid_width) // 2
    row_height = TILE_HEIGHT + GAP
    section_header = 38
    y = 101
    height = y + MARGIN + sum(
        (section_header if section else 0) + 8 + ((len(tiles) + columns - 1) // columns) * row_height
        for section, tiles in sections
    )
    image = Image.new('RGB', (width * SCALE, height * SCALE), BACKGROUND)
    draw = ImageDraw.Draw(image)
    for size in range(42, 17, -1):
        title_font = font(font_dir, size, bold=True)
        if draw.textlength(name, font=title_font) <= (width - 2 * MARGIN) * SCALE:
            break
    section_font = font(font_dir, 25, bold=True)
    section_meta = font(font_dir, 14)
    draw.text((MARGIN * SCALE, 19 * SCALE), name, font=title_font, fill=HEADINGS, anchor='lt')
    tile_count = sum(len(tiles) for _, tiles in sections)
    noun = 'mashup' if tile_count == 1 else 'mashups'
    draw.text((MARGIN * SCALE, 70 * SCALE), f'{tile_count} {noun}', font=font(font_dir, 18), fill=SECONDARY, anchor='lt')
    for section, tiles in sections:
        if section:
            draw.text((MARGIN * SCALE, y * SCALE), section, font=section_font, fill=HEADINGS, anchor='lt')
            x = MARGIN * SCALE + draw.textlength(section, font=section_font) + 12 * SCALE
            draw.text((x, (y + 8) * SCALE), str(len(tiles)), font=section_meta, fill=SECONDARY, anchor='lt')
            y += section_header
        for i, (label, path) in enumerate(tiles):
            row, column = divmod(i, columns)
            draw_tile(image, draw, tile_start + column * (TILE_WIDTH + GAP), y + row * row_height, label, path, font_dir)
        y += ((len(tiles) + columns - 1) // columns) * row_height + 8
    image = image.resize((width, height), Image.Resampling.LANCZOS)
    with TemporaryDirectory(dir=output) as temporary:
        candidate = Path(temporary) / f'{base}.png'
        image.save(candidate, optimize=True)
        candidate.replace(output / candidate.name)
    return tile_count


def mashup_sections(base, pairs, groups):
    pairs = sorted(pairs, key=lambda item: (item[0] != base, item[1].casefold(), item[0]))
    if len(pairs) < 25:
        return [('Mashups', [(label, path) for _, label, path in pairs])] if pairs else []
    sections = defaultdict(list)
    for partner, label, path in pairs:
        section = 'Self and other pairings' if partner == base else groups.get(partner, 'Self and other pairings')
        sections[section].append((label, path))
    return [(group, sections[group]) for group in GROUP_ORDER if sections[group]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bases', nargs='*', help='Limit to the given base slugs. Default: all stack bases.')
    parser.add_argument('--skip', action='append', default=[], metavar='BASE', help='Skip a base slug. May be repeated.')
    parser.add_argument('--mashups-only', action='store_true', help='Refresh the specified galleries for bases without stacks.')
    parser.add_argument('--manifest', type=Path, default=ROOT / 'data/grid-bases.json')
    parser.add_argument('--assets', type=Path, default=ROOT / 'extensions')
    parser.add_argument('--output', type=Path, default=ROOT / 'previews')
    parser.add_argument('--font-dir', type=Path, default=FONT_DIR, help='Directory with NotoSans-Regular.ttf and NotoSans-Bold.ttf.')
    parser.add_argument('--jobs', type=int, default=min(4, os.cpu_count() or 1), help='Number of preview rendering processes.')
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('--jobs must be positive')

    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    records = {entry['slug']: entry for entry in manifest['stack_bases']}
    selected = set(args.bases or records) - set(args.skip)
    if args.mashups_only:
        if not args.bases or any(base in records for base in args.bases):
            parser.error('--mashups-only requires base slugs without stacks')
        if not all(re.fullmatch(SLUG, base, re.ASCII) for base in args.bases):
            parser.error('Use codepoint slugs for the selected bases')
    else:
        unknown = (selected | set(args.skip)) - records.keys()
        if unknown:
            parser.error(f'Unknown stack bases: {", ".join(sorted(unknown))}')
    numbers = sorted(manifest['number_tokens'], key=lambda token: token['count'])
    if [token['count'] for token in numbers] != list(range(1, 11)):
        parser.error('The manifest must provide each number from 1 to 10 exactly once.')

    stacks_by_base = {}
    stack_targets = sorted(selected) if not args.mashups_only else []
    for base in stack_targets:
        stacks = []
        for number in numbers:
            path = args.assets / base / f'{base}_{number["slug"]}.png'
            if not path.is_file() or not path.with_suffix('.svg').is_file():
                parser.error(f'Missing stack PNG or SVG for {path}')
            stacks.append((str(number['count']), path))
        stacks_by_base[base] = stacks

    groups = {
        normalize(entry['slug']): entry['group']
        for entry in manifest['bases'] if entry['group'] in GROUP_ORDER
    }
    related, names = index_pairs(
        args.assets, {normalize(base) for base in selected}, {normalize(number['slug']) for number in numbers},
    )
    for base in selected:
        if args.mashups_only and not related[normalize(base)]:
            parser.error(f'No extension mashups found for {base}')
    args.output.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.jobs) as runner:
        galleries = []
        for base in sorted(selected):
            key = normalize(base)
            sections = mashup_sections(key, related[key], groups)
            if args.mashups_only:
                if len(sections) == 1:
                    sections = [('', sections[0][1])]
                name = names[key]
                compact_columns = min(5, len(related[key]))
            else:
                sections.append(('Number stacks', stacks_by_base[base]))
                name = records[base]['name']
                compact_columns = 5
            columns = 13 if len(related[key]) >= 25 else compact_columns
            galleries.append(runner.submit(
                write_gallery, base, name[0].upper() + name[1:], sections, args.output, args.font_dir, columns,
            ))
        total = sum(gallery.result() for gallery in galleries)
    print(f'Wrote {len(selected)} PNG galleries with {total} tiles.')


if __name__ == '__main__':
    main()
