# Emoji Kitchen Ext

Unofficial Emoji Kitchen mashups drawn from Google's 2D Noto Emoji artwork. The first batch starts with the full-body pig 🐖 and the black cat 🐈‍⬛.

The animal collection covers all 75 Unicode Emoji 18.0 animal entries with zero pairs in the indexed Emoji Kitchen catalog. [Browse the animal gallery](ANIMALS.md)

Each base has a grid of every extension mashup that uses it. [Pig grid](previews/u1f416.png) · [Black cat grid](previews/u1f408-u200d-u2b1b.png) · [All preview images](previews/)

| Mashup | Preview | Vector |
| --- | --- | --- |
| 🐖 + 🍓 Pig × Strawberry | <img width="80" alt="Pig with strawberry skin, seeds and leaves" src="extensions/u1f416/u1f416_u1f353.png"> | [SVG](extensions/u1f416/u1f416_u1f353.svg) |
| 🐖 + 🌰 Pig × Chestnut | <img width="80" alt="Pig with a chestnut shell and pointed tip" src="extensions/u1f416/u1f416_u1f330.png"> | [SVG](extensions/u1f416/u1f416_u1f330.svg) |
| 🐖 + ☕ Pig × Hot Beverage | <img width="80" alt="A ceramic pig filled with coffee" src="extensions/u1f416/u1f416_u2615.png"> | [SVG](extensions/u1f416/u1f416_u2615.svg) |
| 🐖 + 🛹 Pig × Skateboard | <img width="80" alt="A pig riding a skateboard" src="extensions/u1f416/u1f416_u1f6f9.png"> | [SVG](extensions/u1f416/u1f416_u1f6f9.svg) |
| 🐖 + 🐧 Pig × Penguin | <img width="80" alt="A pig-snouted penguin sliding on its belly" src="extensions/u1f416/u1f416_u1f427.png"> | [SVG](extensions/u1f416/u1f416_u1f427.svg) |
| 🐖 + 🐸 Pig × Frog | <img width="80" alt="A crouching lime-green frog with a pink pig snout" src="extensions/u1f416/u1f416_u1f438.png"> | [SVG](extensions/u1f416/u1f416_u1f438.svg) |
| 🐈‍⬛ + 🌙 Black Cat × Crescent Moon | <img width="80" alt="A black cat asleep on a crescent moon" src="extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f319.png"> | [SVG](extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f319.svg) |
| 🐈‍⬛ + 🍣 Black Cat × Sushi | <img width="80" alt="A black cat with a salmon maki roll for a body" src="extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f363.png"> | [SVG](extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f363.svg) |
| 🐈‍⬛ + 🧶 Black Cat × Yarn | <img width="80" alt="A black cat clutching a pink ball of yarn" src="extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f9f6.png"> | [SVG](extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f9f6.svg) |
| 🐈‍⬛ + 🍄 Black Cat × Mushroom | <img width="80" alt="A black cat with a spotted mushroom cap for a body" src="extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f344.png"> | [SVG](extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f344.svg) |
| 🐖 + 🐈‍⬛ Pig × Black Cat | <img width="80" alt="A charcoal pig with cat ears and whiskers" src="extensions/u1f416/u1f416_u1f408-u200d-u2b1b.png"> | [SVG](extensions/u1f416/u1f416_u1f408-u200d-u2b1b.svg) |

## Asset layout

- `official/<left>/<left>_<right>.png` contains the official Google Emoji Kitchen archive. Earlier versions of the same filename are in `variants/`, with their release date in the filename. [Official archive](OFFICIAL.md) · [Google CDN example](https://www.gstatic.com/android/keyboard/emojikitchen/20210521/u1fa84/u1fa84_u1f437.png)
- `extensions/<left>/<left>_<right>.{png,svg}` contains transparent 534 × 534 PNGs and matching vector masters. The names follow the CDN example, with lowercase hex and `-` joining the codepoints in sequences such as `u1f408-u200d-u2b1b`.
- `previews/<base>.png` shows all extension mashups for that base, including pairs where it appears second in the filename.

The Emoji Kitchen metadata snapshot through April 29, 2026 lists no pair containing U+1F416 or U+1F408 U+200D U+2B1B. [Coverage metadata](https://github.com/xsalazar/emoji-kitchen-backend/blob/248eb9c8478f547fe1458ebd646c8a0113f81fbf/app/metadata.json)

## Pair coverage and number stacks

The eligible grid has 673 bases from the original Emoji Kitchen roster and the animal gallery. It excludes standalone anatomy, hand gestures, multi-person emoji, country flags, and symbols outside the original roster. The pinned roster has no color or identity flags. The coverage tool counts a pair in either order, includes self-pairs, and reports official pairs whose images are missing from the local archive. [Grid manifest](data/grid-bases.json) · [Original roster](https://emojikitchen.dev/)

The artwork queue omits unfilled pairs whose Unicode subgroup combination has zero original pairings in the pinned catalog and archive. Coverage reports these omissions separately from pairs that still need artwork.

Each of the 328 eligible animals, food and drink emoji, and objects has a gallery section with stacks of 1 through 10. Each stack contains that many copies of the 2D Noto artwork. For example, [ten pigs](extensions/u1f416/u1f416_u1f51f.png) are stored as `u1f416_u1f51f.png` with a matching SVG.

Use these commands to count completed pairs, inspect omissions and gaps, and validate the stack exports.

```sh
python scripts/grid.py stats
python scripts/grid.py gaps > missing-pairs.jsonl
python scripts/grid.py omissions
python -m pip install Pillow resvg-py==0.5.0 pyoxipng==9.1.1
python scripts/number_stacks.py --verify
```

Run `python scripts/number_previews.py` after adding extension artwork to rebuild the numbered galleries. Preview rendering uses Pillow and the regular and bold Noto Sans fonts.

Use `python scripts/import_mashups.py --dry-run path/to/svg-drafts` to validate newly drawn SVGs and their rendered PNGs. Drop `--dry-run` to install the validated batch under the canonical pair filenames.

## Artwork credits

The archived Emoji Kitchen images are Google's original CDN assets. The extension images incorporate modified 2D Noto Emoji artwork, copyright 2013 Google, Inc., under Apache 2.0. [Noto Emoji source](https://github.com/googlefonts/noto-emoji/tree/99701e07d3d1fe1bdbcdb14964547f0fd592966f/2D/svg) · [Upstream SVG license](https://github.com/googlefonts/noto-emoji/blob/99701e07d3d1fe1bdbcdb14964547f0fd592966f/2D/svg/LICENSE) · [Apache 2.0 text](LICENSE-NOTO.txt)
