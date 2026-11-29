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
| 🐈‍⬛ + 🌙 Black Cat × Crescent Moon | <img width="80" alt="A black cat asleep on a crescent moon" src="extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f319.png"> | [SVG](extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f319.svg) |
| 🐈‍⬛ + 🍣 Black Cat × Sushi | <img width="80" alt="A black cat with a salmon maki roll for a body" src="extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f363.png"> | [SVG](extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f363.svg) |
| 🐈‍⬛ + 🧶 Black Cat × Yarn | <img width="80" alt="A black cat clutching a pink ball of yarn" src="extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f9f6.png"> | [SVG](extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f9f6.svg) |
| 🐈‍⬛ + 🍄 Black Cat × Mushroom | <img width="80" alt="A black cat with a spotted mushroom cap for a body" src="extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f344.png"> | [SVG](extensions/u1f408-u200d-u2b1b/u1f408-u200d-u2b1b_u1f344.svg) |
| 🐖 + 🐈‍⬛ Pig × Black Cat | <img width="80" alt="A charcoal pig with cat ears and whiskers" src="extensions/u1f416/u1f416_u1f408-u200d-u2b1b.png"> | [SVG](extensions/u1f416/u1f416_u1f408-u200d-u2b1b.svg) |

## Asset layout

- `20210521/<left>/<left>_<right>.png` contains the 534 original PNGs reachable through the published indexes for Google's `20210521` CDN path. The folder counts are `u1f34b` (175), `u1f3a7` (176), and `u1fa84` (183). The CDN root provides no listing. Seven additional URLs from the historical index returned HTTP 404. [Google CDN example](https://www.gstatic.com/android/keyboard/emojikitchen/20210521/u1fa84/u1fa84_u1f437.png) · [Historical URL index](https://gist.github.com/ryanseddon/0925ba915d4f865228ee3e6e0ddbe52c/aa5cc2dbab3a9f3eaa1dc5d22dc1dc88d184dc4f)
- `extensions/<left>/<left>_<right>.{png,svg}` contains transparent 534 × 534 PNGs and matching vector masters. The names follow the CDN example, with lowercase hex and `-` joining the codepoints in sequences such as `u1f408-u200d-u2b1b`.
- `previews/<base>.png` shows all extension mashups for that base, including pairs where it appears second in the filename.

The Emoji Kitchen metadata snapshot through April 29, 2026 lists no pair containing U+1F416 or U+1F408 U+200D U+2B1B. [Coverage metadata](https://github.com/xsalazar/emoji-kitchen-backend/blob/248eb9c8478f547fe1458ebd646c8a0113f81fbf/app/metadata.json)

## Artwork credits

The archived Emoji Kitchen images are Google's original CDN assets. The extension images incorporate modified 2D Noto Emoji artwork, copyright 2013 Google, Inc., under Apache 2.0. [Noto Emoji source](https://github.com/googlefonts/noto-emoji/tree/99701e07d3d1fe1bdbcdb14964547f0fd592966f/2D/svg) · [Upstream SVG license](https://github.com/googlefonts/noto-emoji/blob/99701e07d3d1fe1bdbcdb14964547f0fd592966f/2D/svg/LICENSE) · [Apache 2.0 text](LICENSE-NOTO.txt)
