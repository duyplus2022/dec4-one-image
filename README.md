[![make.fun · news-image-20261204](https://make.fun/badge/news-image-20261204.svg)](https://make.fun/bounty/news-image-20261204?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)
[![rank](https://make.fun/badge/news-image-20261204/duyplus2022/dec4-one-image/rank.svg)](https://make.fun/bounty/news-image-20261204/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)
[![reward](https://make.fun/badge/news-image-20261204/duyplus2022/dec4-one-image/reward.svg)](https://make.fun/bounty/news-image-20261204?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)

# Friday 4 December 2026 — The Day in One Image

A single 1024×1024 image that sums up the world's news of **Friday 4 December 2026**: six stories, six regions and fields, drawn entirely by code.

`main.py` (Python 3, standard library only) parses two subset DejaVu TrueType fonts shipped in `fonts/`, rasterises their glyph outlines, draws vector icons, and encodes a PNG with `zlib`. No network, no randomness, no clock: running it twice produces byte-identical output.

```sh
MAKEFUN_OUTPUT_DIR=out python3 main.py   # writes out/entry.png
```

## The six stories

All six were reported on Friday 4 December 2026, each by at least two major outlets.

1. **TSMC bets $100bn more on America** (Chips · USA) — TSMC announced an additional $100 billion for its Arizona campus at a groundbreaking attended by President Trump, taking its total planned U.S. investment to $365 billion.
   Sources: [Reuters](https://www.reuters.com/world/asia-pacific/tsmc-invest-additional-100-billion-us-2026-12-04/), [Al Jazeera](https://www.aljazeera.com/economy/2026/12/4/trump-joins-tsmc-groundbreaking-for-arizona-chip-campus)
2. **U.S. jobs shrink, jobless rate falls** (Economy · USA) — U.S. employers cut 6,000 jobs in November, yet the unemployment rate dipped to 4.0%.
   Sources: Associated Press, 4 Dec 2026; BBC News, 4 Dec 2026
3. **Three tankers hit mines, Iran says** (Energy · Strait of Hormuz) — Iran's Revolutionary Guard said three oil tankers struck naval mines in the Strait of Hormuz, causing explosions and fires. The claim could not be independently verified.
   Sources: [Reuters](https://gcaptain.com/irans-revolutionary-guards-say-three-oil-tankers-hit-naval-mines-in-strait-of-hormuz/) (via gCaptain), Associated Press, 4 Dec 2026
4. **62 killed in Papua riots** (Unrest · Indonesia) — Police put the death toll from riots in Indonesia's Papua region at 62, with 69 injured and about 11,000 people evacuated.
   Sources: Reuters, 4 Dec 2026; Associated Press, 4 Dec 2026
5. **Lagarde to lead the World Economic Forum** (Europe · Davos) — Outgoing ECB President Christine Lagarde was elected chair of the World Economic Forum by a unanimous board vote; she takes the role in March 2027.
   Sources: [Reuters](https://www.reuters.com/business/davos/christine-lagarde-elected-next-world-economic-forum-chair-2026-12-04/), [Al Jazeera](https://www.aljazeera.com/economy/2026/12/4/outgoing-ecb-president-lagarde-picked-to-head-world-economic-forum)
6. **Hezbollah's "day of rage" fills streets** (Politics · Lebanon) — Hezbollah supporters held nationwide sit-ins after the cabinet referred a weapons-smuggling case to court, deepening the standoff with the government.
   Sources: [Reuters](https://www.reuters.com/world/middle-east/anti-government-protesters-gather-across-lebanon-in-day-rage-called-by-hezbollah-2026-12-04/), [L'Orient Today](https://today.lorientlejour.com/article/1556711/hezbollahs-friday-of-rage-at-the-slightest-spark-everything-could-explode.html)

## How the image is drawn

- `main.py` — the whole program: a minimal TrueType reader (`cmap` format 4, simple `glyf` outlines), a supersampled scanline rasteriser (non-zero winding), a small canvas library (rects, circles, polygons, thick lines), word-wrap text layout, six hand-drawn vector icons, and a PNG encoder.
- `fonts/DejaVuSans-subset.ttf`, `fonts/DejaVuSans-Bold-subset.ttf` — DejaVu Sans (regular + bold), subset to the 96 glyphs the image uses. DejaVu is free software under a permissive licence; see `fonts/LICENSE-DejaVu.txt`.
- The image is drawn, not copied: every letter is rendered from the font outlines by this program, every icon is drawn from primitives. No AI-generated imagery, no photos, no copied artwork.

## Verification

```sh
MAKEFUN_OUTPUT_DIR=/tmp/run1 python3 main.py
MAKEFUN_OUTPUT_DIR=/tmp/run2 python3 main.py
cmp /tmp/run1/entry.png /tmp/run2/entry.png   # identical bytes
```

Output: 1024×1024 PNG, well under the 1 MiB limit.

## License

MIT — see `LICENSE`.
