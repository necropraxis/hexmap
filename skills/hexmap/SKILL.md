---
name: hexmap
description: >-
  Generate, edit, stock and export tabletop RPG wilderness hex maps. Use for
  hexcrawls, old-school B/X regional maps, maps inspired by reference images,
  referee keys, player handouts, ZIP symbol packs, glyph variants, ink landscapes and existing
  hexmap projects.
license: MIT
metadata:
  author: necropraxis
  version: "0.4.0"
---

# Hexmap

Run `scripts/hexmap.py` using Python 3.11+ and Pillow. PNG, JPG and
project builds also need the Inkscape command line on PATH. No display,
network or generative image model is needed. Resolve the script relative to
this skill. Work in a separate writable output directory.

## Make a map

For a bare request run the script without arguments. Do not ask for a seed,
size, theme, scale or output name. It makes a 53 by 34 flat-top greyscale
referee PNG and a private project. No automatic stocking unless requested.

1. Interpret the request using [the contract](references/contract.md).
   For generation, use the explicit inputs and leave other fields unspecified.
   For an existing project use edit and preserve all unspecified records.
   Clarify a bare "ref" or an ambiguous source versus inspiration request.
2. Use compact arguments or one JSON request. Pass each argument separately.
   Never evaluate supplied text as shell code. A reference image is input
   to terrain generation only. See [geography](references/geography.md).
3. For edits, read the project instructions and [data guide](references/map-format.md).
   Preview substantial changes with dry_run=true. Respect authored overrides,
   discoveries and notes. Reroll only when explicitly asked.
4. Read the JSON result. On error, fix the specific input or missing dependency
   without substituting another format, view or generator. Check addresses,
   rivers, visibility, file types and legibility. Open the generated map when
   possible. Keep the seed in the private receipt.
5. For a normal generation, deliver the image and a complete private project.
   Preserve the directory tree if an archive is needed for transfer.
   For a player handout, deliver only loose player files or the named
   player exports. Never share the whole repository, referee HTML (even
   switched to player mode), raw map data, key or log with players.

## Select art and optional text

Use --list-symbols to inspect installed artwork. Select an external
single-pack ZIP or a local directory with symbols=PATH. Preserve the
source and use the [pack guide](references/symbols.md) for its layout.
Do not extract an archive into the skill. For a collection of packs,
select a separate ZIP or directory for one pack.

Use glyph_variants=auto by default. For variation without rare marks use
glyph_variants=ordinary. For a uniform map use glyph_variants=off. These
controls affect artwork only. Leave existing single-drawing packs intact.
Choose a pack with appropriate subjects and inspect custom art visually.

Use symbols=bw1981 for the historical monochrome default, symbols=color1991
for a flat color atlas or symbols=liguo1072 for an ink-wash map. Use
palette=greyscale for a temporary monochrome export. Read the
[grammar guide](references/grammar.md) for custom stocking. For varied
private prompts use stocking=bx stocking_grammar=wilderness. Ordinary
stocking=bx keeps the original table text. Never change stocking merely
to change the map style. For an upgrade, use edit source=OLD copy_as=NEW
with this release, then work from the copy.

## Examples

Use the path to this skill's script in place of HEXMAP.

```sh
python3 "$HEXMAP"
```

```sh
python3 "$HEXMAP" 24w 18h geography=islands water=0.65 stocking=bx seed=iron-7
```

```sh
python3 "$HEXMAP" edit source=west-march view=pc output=png,html
```

```sh
python3 "$HEXMAP" symbols=color1991 stocking=bx stocking_grammar=wilderness
```

```sh
python3 "$HEXMAP" edit source=west-march symbols=liguo1072 output=svg
```

```sh
python3 "$HEXMAP" 16w 10h symbols=./atlas.zip seed=ridge output=svg
```

Read [play guidance](references/wilderness-play.md) for exploration and
[stocking](references/stocking.md) for B/X rolls. Use
[symbols](references/symbols.md) for custom artwork. Keep personal details
and original reference files out of the package and exports. Do not fetch
external art. Do not recreate proprietary game assets or maps.

For tools that exchange packs, see the [manifest schema](references/pack.schema.json)
and the [selection examples](references/glyph-vectors.json).
