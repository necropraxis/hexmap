# Wilderness atlas

Open exports/referee.html locally to inspect hexes and preview the player
map. The entire file is private. Hand out exports/player.html or
exports/player.svg separately. No server is needed.

Use Python 3.11+, Pillow and Inkscape 1.x. See skills/hexmap/requirements.txt.
Run these commands from this directory to rebuild, or to export a player PNG.

```sh
python3 skills/hexmap/scripts/hexmap.py edit source=. output=repo
```

```sh
python3 skills/hexmap/scripts/hexmap.py edit source=. view=player output=png
```

Keep the seed and generated world in map.json. Make local changes in
edits.json. Put private prose in key.md, with headings like "## 0302".
Record events in play.md. Keep the exports directory for generated files.
See skills/hexmap/references/map-format.md for examples and recovery.
Do not distribute the project folder to players.

For a temporary alternate player rendering, select another pack. The
core options are bw1981, color1991 and liguo1072. Run the bundled
script with --list-symbols for all options. A local single-pack ZIP or
directory can also be supplied as symbols=PATH. Use palette=greyscale
for monochrome output without changing stored artwork.

~~~sh
python3 skills/hexmap/scripts/hexmap.py edit source=. \
    symbols=color1991 view=player output=svg
~~~

For stocking options see skills/hexmap/references/grammar.md. Back up
before an explicit reroll. Stored descriptions are private.

With the included renderer, glyph_variants=ordinary skips rare marks
and glyph_variants=off shows only primaries. To save a different mode
use edit with copy_as and a new name. The original project keeps its mode.
