#!/usr/bin/env python3
"""Build a pinned emoji roster and track missing pair and number-stack assets."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
from itertools import combinations_with_replacement, islice
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / 'data/grid-bases.json'
UNICODE_SOURCE = 'https://www.unicode.org/Public/18.0.0/emoji/emoji-test.txt'
UNICODE_SHA256 = '8f3735cda1f92a779d78af67cf86066bb1f07143dc22f2ac29394d9bc57ab21a'
CATALOG_SOURCE = (
    'https://github.com/xsalazar/emoji-kitchen-backend/blob/'
    '248eb9c8478f547fe1458ebd646c8a0113f81fbf/app/metadata.json'
)
CATALOG_SHA256 = '73a7a2a6fbeb620f13ed6622b344cc0dfd21dfe07aca8ce46c564afe54e21804'
NOTO_COMMIT = '99701e07d3d1fe1bdbcdb14964547f0fd592966f'
NOTO_SOURCE = f'https://github.com/googlefonts/noto-emoji/tree/{NOTO_COMMIT}/2D/svg'
EMOJI_ROW = re.compile(r'^([0-9A-F ]+)\s+; fully-qualified\s+# (\S+) E[\d.]+ (.+)$')
# Historical CDN paths sometimes omit padding (ua9 instead of u00a9).
SLUG = re.compile(r'u[0-9a-f]{1,6}(?:-u[0-9a-f]{1,6})*', re.IGNORECASE)

# Standalone animal features are outside the grid. The empty spiral shell and
# spider web are inanimate nature objects, so they can pair but cannot stack as animals.
ANIMAL_FEATURES = {0x1F43D, 0x1F43E, 0x1FAB6, 0x1FABD}
INANIMATE_ANIMAL_ENTRIES = {0x1F41A, 0x1F578}


def sequence(value):
    return tuple(int(code.removeprefix('u'), 16) for code in re.split(r'[- ]+', value.lower().strip()))


def normalize(codes):
    return tuple(code for code in codes if code != 0xFE0F)


def slug(codes):
    return '-'.join(f'u{code:04x}' for code in codes)


def pair_key(first, second):
    return tuple(sorted((normalize(first), normalize(second))))


def filename_key(name):
    # The first dot also handles archive filenames with a release-date suffix.
    codes = Path(name).name.split('.', 1)[0].split('_')
    if len(codes) == 2 and all(SLUG.fullmatch(code) for code in codes):
        return pair_key(*map(sequence, codes))
    return None


def color_identity_flag(codes):
    return normalize(codes) in {
        (0x1F6A9,),  # triangular red flag
        (0x1F3F3,),  # white flag
        (0x1F3F4,),  # black flag
        (0x1F3F3, 0x200D, 0x1F308),  # rainbow flag
        (0x1F3F3, 0x200D, 0x26A7),  # transgender flag
    }


def exclusion(row, site_listed):
    group, subgroup, name = row['group'], row['subgroup'], row['name']
    codes = sequence(row['slug'])
    if group == 'Flags':
        if subgroup in {'country-flag', 'subdivision-flag'}:
            return 'geographic flag'
        if not site_listed or not color_identity_flag(codes):
            return 'flag outside the listed color and identity exceptions'
    if group == 'People & Body':
        person = name.split(':', 1)[0]
        if (
            subgroup == 'family'
            or person in {'family', 'people hugging', 'busts in silhouette'}
            or person.endswith((' with bunny ears', ' wrestling'))
        ):
            return 'multiple people'
        if (
            name in {'speaking head', 'footprints'}
            or subgroup in {'body-parts', 'hands'}
            or subgroup.startswith('hand-')
        ):
            return 'standalone body part or hand gesture'
    if len(codes) == 1 and codes[0] in ANIMAL_FEATURES:
        return 'standalone animal feature'
    if group == 'Symbols' and not site_listed:
        return 'symbol outside the pinned catalog'
    return None


def stack_subject(row):
    if row['group'] in {'Food & Drink', 'Objects'}:
        return True
    code = normalize(sequence(row['slug']))
    return row['subgroup'].startswith('animal-') and code[0] not in INANIMATE_ANIMAL_ENTRIES


def read_unicode(path):
    result = {}
    group = subgroup = ''
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('# group: '):
            group = line.removeprefix('# group: ')
        elif line.startswith('# subgroup: '):
            subgroup = line.removeprefix('# subgroup: ')
        elif match := EMOJI_ROW.match(line):
            codes = sequence(match[1])
            key = normalize(codes)
            if key in result:
                raise ValueError(f'duplicate fully qualified sequence after normalization: {slug(codes)}')
            result[key] = {
                'slug': slug(codes), 'emoji': match[2], 'name': match[3],
                'group': group, 'subgroup': subgroup,
            }
    if not result:
        raise ValueError(f'no fully qualified emoji found in {path}')
    return result


def noto_path(row, available):
    codes = sequence(row['slug'])
    for candidate in (codes, normalize(codes)):
        stem = '_'.join(f'{code:04x}' for code in candidate)
        path = f'2D/svg/emoji_u{stem}.svg'
        if path in available:
            return path
    raise ValueError(f'no pinned 2D Noto SVG for {row["slug"]} ({row["name"]})')


def archive_pairs():
    pairs = set()
    with gzip.open(ROOT / 'OFFICIAL-PNGS.tsv.gz', 'rt', encoding='utf-8') as archive:
        for line in archive:
            relative, _, _ = line.partition('\t')
            if key := filename_key(relative):
                pairs.add(key)
    return pairs


def pinned_pairs(catalog):
    return {
        pair_key(sequence(record['leftEmojiCodepoint']), sequence(record['rightEmojiCodepoint']))
        for row in catalog['data'].values()
        for versions in row['combinations'].values()
        for record in versions
    }


def verify_source(path, expected_hash):
    if sha256(path.read_bytes()).hexdigest() != expected_hash:
        raise ValueError(f'{path} does not match its pinned source checksum')


def build_manifest(unicode_path, catalog_path, tree_path, gallery_path):
    verify_source(unicode_path, UNICODE_SHA256)
    verify_source(catalog_path, CATALOG_SHA256)
    rows = read_unicode(unicode_path)
    catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
    tree = json.loads(tree_path.read_text(encoding='utf-8'))
    if tree['sha'] != NOTO_COMMIT or tree.get('truncated'):
        raise ValueError('expected the complete tree for the pinned Noto Emoji commit')
    available = {file['path'] for file in tree['tree'] if file['type'] == 'blob'}
    site = {normalize(sequence(code)) for code in catalog['knownSupportedEmoji']}
    gallery_names = re.findall(r'\[Grid\]\(previews/([^/]+)\.png\)', gallery_path.read_text(encoding='utf-8'))
    gallery = {normalize(sequence(code)) for code in gallery_names}
    if not gallery or any(key not in rows or not rows[key]['subgroup'].startswith('animal-') for key in gallery):
        raise ValueError('expected animal base links in the gallery')
    candidates = site | gallery
    if unknown := candidates - rows.keys():
        raise ValueError(f'roster entries missing from Unicode data: {", ".join(map(slug, sorted(unknown)))}')
    bases = []
    excluded = []
    for key in sorted(candidates):
        row = {**rows[key], 'site_listed': key in site, 'animal_gallery': key in gallery}
        if reason := exclusion(row, key in site):
            excluded.append({**row, 'reason': reason})
        else:
            bases.append({**row, 'noto_path': noto_path(row, available)})

    numbers = []
    for count in range(1, 11):
        codes = (0x30 + count, 0xFE0F, 0x20E3) if count < 10 else (0x1F51F,)
        row = rows[normalize(codes)]
        numbers.append({'count': count, 'slug': row['slug'], 'emoji': row['emoji']})

    catalog_pairs = pinned_pairs(catalog)
    catalog_only = [[slug(a), slug(b)] for a, b in sorted(catalog_pairs - archive_pairs())]
    outside_catalog = sum(key not in candidates and not exclusion(row, key in site) for key, row in rows.items())
    return {
        'schema_version': 1,
        'sources': {
            'unicode': {'url': UNICODE_SOURCE, 'sha256': UNICODE_SHA256},
            'emoji_kitchen': {'url': CATALOG_SOURCE, 'sha256': CATALOG_SHA256},
            'noto': {'url': NOTO_SOURCE, 'commit': NOTO_COMMIT},
            'animal_gallery': 'ANIMALS.md',
        },
        'scope': {
            'site_listed': len(site), 'animal_gallery': len(gallery), 'pre_filter_candidates': len(candidates),
            'outside_site_and_gallery_after_filters': outside_catalog,
            'flag_policy': 'Allow listed non-geographic color and identity flags only. The pinned catalog lists none.',
            'stack_policy': 'Use eligible Food & Drink and Objects, plus animal subgroups without standalone parts, empty shell, and spider web.',
            'excluded': excluded,
        },
        'official_catalog_pairs': len(catalog_pairs),
        'catalog_pairs_outside_archive': catalog_only,
        'number_tokens': numbers,
        'bases': bases,
        'stack_bases': [row for row in bases if stack_subject(row)],
    }


def extension_pairs():
    formats_by_stem = {}
    for path in (ROOT / 'extensions').glob('*/*'):
        suffix = path.suffix.lower()
        if suffix in {'.png', '.svg'} and filename_key(path.name):
            formats_by_stem.setdefault(path.with_suffix(''), set()).add(suffix)
    complete = set()
    partial = set()
    for path, formats in formats_by_stem.items():
        target = complete if formats == {'.png', '.svg'} else partial
        target.add(filename_key(path.name))
    return complete, partial - complete


def catalog_only_pairs(manifest):
    return {
        pair_key(sequence(a), sequence(b)) for a, b in manifest['catalog_pairs_outside_archive']
    }


def official_pairs(manifest):
    return archive_pairs() | catalog_only_pairs(manifest)


def grid_scope(pairs, bases):
    return {pair for pair in pairs if pair[0] in bases and pair[1] in bases}


def base_index(bases):
    return {normalize(sequence(row['slug'])): row for row in bases}


def subgroup_pair(bases, left, right):
    return tuple(sorted((bases[left]['subgroup'], bases[right]['subgroup'])))


def uncovered_grid_pairs(bases, grid_official, extensions, base=None):
    """Yield missing pairs with their original-catalog omission status."""
    selected = check_base(base, bases)
    official_cells = {subgroup_pair(bases, left, right) for left, right in grid_official}
    occupied = grid_official | extensions
    keys = sorted(bases)
    pairs = (
        combinations_with_replacement(keys, 2)
        if selected is None
        else (pair_key(selected, partner) for partner in keys)
    )
    for left, right in pairs:
        if (left, right) not in occupied:
            omitted = subgroup_pair(bases, left, right) not in official_cells
            yield left, right, omitted


def summarize(manifest):
    bases = base_index(manifest['bases'])
    archive = archive_pairs()
    catalog_only = catalog_only_pairs(manifest) - archive
    official = archive | catalog_only
    extensions, partial = extension_pairs()
    grid_official = grid_scope(official, bases)
    grid_extensions = grid_scope(extensions, bases)
    occupied = grid_official | grid_extensions
    targets = len(bases) * (len(bases) + 1) // 2
    omitted = sum(
        omitted for _, _, omitted in uncovered_grid_pairs(bases, grid_official, grid_extensions)
    )
    stack_targets = {key for key, _ in stack_records(manifest)}
    stack_official = stack_targets & official
    stack_extensions = stack_targets & extensions
    return {
        'roster': {
            'eligible_bases': len(bases),
            'site_listed': manifest['scope']['site_listed'],
            'animal_gallery': manifest['scope']['animal_gallery'],
            'outside_site_and_gallery_after_filters': manifest['scope']['outside_site_and_gallery_after_filters'],
            'excluded_candidates': len(manifest['scope']['excluded']),
            'groups': dict(sorted(Counter(row['group'] for row in bases.values()).items())),
        },
        'pair_grid': {
            'total': targets,
            'self_pairs_included': len(bases),
            'official': len(grid_official),
            'official_without_mirrored_asset': len(grid_scope(catalog_only, bases)),
            'extensions': len(grid_extensions),
            'covered': len(occupied),
            'omitted': omitted,
            'missing': targets - len(occupied) - omitted,
            'incomplete_extensions': len(grid_scope(partial, bases) - occupied),
        },
        'number_stacks': {
            'subjects': len(manifest['stack_bases']),
            'groups': dict(sorted(Counter(row['group'] for row in manifest['stack_bases']).items())),
            'total': len(stack_targets),
            'official': len(stack_official),
            'extensions': len(stack_extensions),
            'covered': len(stack_official | stack_extensions),
            'missing': len(stack_targets - (stack_official | stack_extensions)),
            'incomplete_extensions': len((stack_targets & partial) - stack_official),
        },
        'extensions_outside_current_grid_and_stacks': len(extensions - grid_extensions - stack_extensions),
    }


def check_base(value, bases):
    if value is None:
        return None
    try:
        key = normalize(sequence(value))
    except ValueError as error:
        raise ValueError(f'invalid base sequence: {value!r}') from error
    if key not in bases:
        raise ValueError(f'base outside this scope: {value}')
    return key


def asset_path(left, right):
    filename = f'{left}_{right}.svg'
    return filename, f'extensions/{left}/{filename}'


def gap_records(manifest, base=None, *, omissions=False):
    bases = base_index(manifest['bases'])
    extensions, _ = extension_pairs()
    official = grid_scope(official_pairs(manifest), bases)
    for left, right, omitted in uncovered_grid_pairs(bases, official, extensions, base):
        if omitted != omissions:
            continue
        first, second = bases[left], bases[right]
        a, b = first['slug'], second['slug']
        filename, path = asset_path(a, b)
        record = {'left': a, 'right': b, 'filename': filename, 'path': path}
        if omitted:
            record.update(
                left_subgroup=first['subgroup'],
                right_subgroup=second['subgroup'],
                reason='No original Emoji Kitchen pairing connects these subgroups in the pinned catalog or archive.',
            )
        yield record


def stack_records(manifest, base=None):
    subjects = base_index(manifest['stack_bases'])
    selected = check_base(base, subjects)
    for key, row in subjects.items():
        if selected is not None and selected != key:
            continue
        left = row['slug']
        for number in manifest['number_tokens']:
            right = number['slug']
            filename, path = asset_path(left, right)
            yield pair_key(key, sequence(right)), {
                'base': left, 'count': number['count'], 'number': right, 'filename': filename, 'path': path,
            }


def selected_stacks(manifest, base=None, missing_only=False):
    occupied = set()
    if missing_only:
        extensions, _ = extension_pairs()
        occupied = official_pairs(manifest) | extensions
    for key, row in stack_records(manifest, base):
        if key not in occupied:
            yield row


def write_records(records, limit):
    for record in records if limit is None else islice(records, limit):
        print(json.dumps(record, ensure_ascii=False, separators=(',', ':')))


def write_manifest(path, manifest):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump(manifest, output, ensure_ascii=False, indent=2)
            output.write('\n')
            output.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def non_negative(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError('expected a non-negative integer') from error
    if number < 0:
        raise argparse.ArgumentTypeError('expected a non-negative integer')
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=DEFAULT_MANIFEST, help='roster JSON to read or build')
    subcommands = parser.add_subparsers(dest='command', required=True)
    build = subcommands.add_parser('build', help='rebuild the roster from three pinned input files and the gallery')
    build.add_argument('--unicode', type=Path, required=True, help='Unicode Emoji 18.0 emoji-test.txt')
    build.add_argument('--catalog', type=Path, required=True, help='pinned Emoji Kitchen metadata.json')
    build.add_argument('--noto-tree', type=Path, required=True, help='recursive Git tree JSON for the pinned Noto commit')
    build.add_argument('--animal-gallery', type=Path, default=ROOT / 'ANIMALS.md')
    subcommands.add_parser('stats', help='show grid and stack coverage, including original pairs known only to the pinned index')
    for name, help_text in (
        ('gaps', 'list pairs still needing artwork as JSON Lines'),
        ('omissions', 'list omitted pairs and their reasons as JSON Lines'),
    ):
        command = subcommands.add_parser(name, help=help_text)
        command.add_argument('--base', help='limit results to pairs involving this codepoint slug')
        command.add_argument('--limit', type=non_negative, help='maximum records')
    stacks = subcommands.add_parser('stacks', help='list number-stack targets as JSON Lines')
    stacks.add_argument('--base', help='limit results to this stack subject slug')
    stacks.add_argument('--limit', type=non_negative, help='maximum records')
    stacks.add_argument('--missing-only', action='store_true', help='skip targets that already have art')
    args = parser.parse_args()

    try:
        if args.command == 'build':
            manifest = build_manifest(args.unicode, args.catalog, args.noto_tree, args.animal_gallery)
            write_manifest(args.manifest, manifest)
            return
        manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
        if manifest.get('schema_version') != 1:
            raise ValueError('unsupported roster manifest version')
        if args.command == 'stats':
            print(json.dumps(summarize(manifest), ensure_ascii=False, indent=2))
        elif args.command in {'gaps', 'omissions'}:
            write_records(gap_records(manifest, args.base, omissions=args.command == 'omissions'), args.limit)
        else:
            write_records(selected_stacks(manifest, args.base, args.missing_only), args.limit)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f'{parser.prog}: {error}\n')


if __name__ == '__main__':
    main()
