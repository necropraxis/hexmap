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
