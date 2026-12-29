# Hexmap contract

## Entry points

Run scripts/hexmap.py under Python 3.11+ from a separate working directory.
Set the shell variable H to that script's path. Use Python with the packages
in requirements.txt and Inkscape 1.x on PATH for raster formats and projects.
A JSON request file contains a single object. An empty object is a default map.

```sh
python3 "$H"
```

```sh
python3 "$H" --request request.json
```

```sh
python3 "$H" --request - < request.json
```

Map natural language to the same fields. For compact requests pass one
argument per key=value, quote spaces, use commas for arrays of keywords
and JSON for changes. Recognize action, orientation, geography, stocking and
view words in isolation when unambiguous. A bare ref is ambiguous. For
JSON, use arrays, numbers, strings and booleans with the indicated types.
Only keywords are case insensitive.

## Controls

| Field | Values | Default |
|---|---|---|
| action | generate (gen, create) or edit | generate |
| source | native folder or its map.json | required only on edit |
| width, height | integers 1 to 99 each | 53, 34 |
| orientation | flat-top (flat), pointy-top (pointy) | flat-top |
| addressing | CCRR | CCRR |
| glyph_variants | auto, ordinary or off | auto |
| palette | auto or greyscale (grayscale) | auto |
| view (kind) | referee (dm, gm, ref), player (pc) | referee |
| symbols | bw1981 (bx1981 alias), color1991, liguo1072, another bundled ID, local directory or single-pack ZIP | bw1981 |
| copy_as | New project slug, edit only | absent |
| geography | realistic, islands, tectonic, biome, reference (ref, reference-image) | realistic |
| biome | any land terrain | required for biome |
| water | fraction 0 to 1 | 0.25 |
| climate | cold, temperate, hot, dry | temperate |
| relief | low, mixed, high | mixed |
| reference_image | one still local image | required for new reference geography |
| strength, fit, invert | fraction, contain or cover, boolean | 0.65, contain, false |
| seed | nonempty string up to 128 UTF-8 bytes | random, retained |
| stocking | none, bx (b52) | none |
| stocking_grammar | classic, wilderness or local JSON file | classic |
| stocking_seed | same type as seed | seed |
| hex_px | integer 64 to 300 across opposite flats | 150 |
| output | list of png (image), jpg (jpeg), svg, html, repo | png and repo for referee, png for player |
| name | lowercase kebab-case, max 64 characters | wilds plus seed digest prefix |
| destination | directory for new files | working directory |
| changes | ordered array of edit objects | empty |
| regenerate | list of geography, stocking | empty, edit only |
| dry_run | boolean, validate without writing or rasterizing | false |

A compact size is either two integers in width-height order or two marked
values like 20w 15h. Supply both. A biome argument implies biome mode.
A land terrain in geography also selects biome mode. A reference image
implies reference mode. Reject conflicting inputs, unknown keys and
unsupported combinations. Only reference mode accepts strength, fit
or invert. Fog-of-war (fog, fogwar, fogofwar) is reserved and returns
unsupported_view. It does not reveal or track terrain incrementally.

## Art, generation and copies

Run --list-symbols by itself to list the bundled IDs in a JSON receipt.
Each record contains name, palette, drawings (effective drawing count,
excluding fill-only terrain, counted once per ID) and sites (supported site IDs). This command
validates all bundled packs. Inventory entries, private receipts and
exports/build.json also report pack_schema, drawings, drawing_files
(distinct filename and data pairs), variant_features, ordinary_variants
(excluding primaries) and rare_variants. Private builds and referee
receipts record glyph_variants. Listing packs generates no maps or files.

Use symbols=./atlas.zip for a local single-pack ZIP. The archive name can
differ from the pack ID inside it. The returned and saved identifier is
custom for either type of external source. See symbols.md for the archive
contract. In a project the editable drawings and available notices travel
with the map. A loose render retains no dependency on the source archive.

Use an explicit path such as ./color1991 to select a local pack whose
directory name matches a bundled identifier. Paths are relative to the
working directory. bx1981 is a deprecated input alias for bw1981. It is
not a directory alias. B/X rolls still use stocking=bx or stocking=b52.

For glyph_variants use auto for ordinary and rare marks, ordinary for
ordinary drawings only or off for primaries. See symbols.md. An explicit
mode wins. A pack switch defaults to auto. Otherwise use the saved mode
or auto when absent. Only generation and copy_as save a new policy.
A presentation override on an edit applies to that render only.

A current request's explicit palette wins. Otherwise switching packs
selects auto, even on a greyscale legacy project. With no pack switch the
saved policy applies, defaulting to auto. A temporary output override
does not change the saved policy. Auto chooses the native palette of the
resolved pack before audience filtering. Use bw1981 for high-contrast
monochrome. A greyscale conversion can collapse different colors to
similar tones.

A loose export (no repo, changes or regenerate) can use any pack. A
persistent pack switch requires copy_as. Run copy_as with the NEW skill.
It accepts source, destination, copy_as, symbols, palette, glyph_variants, hex_px,
dry_run and output=repo. The default destination is the source's parent.
Use a new slug, outside the source. Apply other edits and regeneration
separately. See map-format.md for the source data copied.

Use stocking_grammar only with bx. On edit, specify regenerate=stocking
to replace the current grammar. Omit stocking_grammar on a reroll to
reuse the stored grammar. Standalone player receipts omit the seed and
stocking settings. Private receipts include schema, symbols, resolved
palette (rgb or greyscale), stocking and stocking_grammar. Dry runs check
the request, grammar, selected artwork, limits and target before writing
or rasterizing. They do not perform a rendering or check available disk
space. A project always contains private material.

## Examples

```sh
python3 "$H" 24 18 orientation=pointy
```

```sh
python3 "$H" 24w 18h geography=forest water=0.1
```

```sh
python3 "$H" geography=ref reference_image=stone.png strength=0.8
```

```sh
python3 "$H" geography=tectonic relief=high seed=basalt-17 stocking=b52 output=png,svg,html,repo
```

```sh
python3 "$H" edit source=west-march output=repo
```

```sh
python3 "$H" edit source=west-march view=pc output=png,html
```

```sh
python3 "$H" edit source=west-march regenerate=stocking stocking=bx stocking_seed=clay-5 output=repo
```

## Output

Read one JSON receipt on standard output. Artifact paths are relative to
destination except an existing project, which stays at source. Exit 2 and
a JSON error on standard error indicate failure. Resolve the input issue
before retrying. Use --help, --list-symbols and --version for discovery.

PNG is lossless and JPG uses lossy compression. Both use the resolved palette at
300 dpi. Above 85 megapixels, lower hex_px or request only SVG or HTML.
An SVG needs no network or fonts. HTML includes its own script and data.
Select a hex or enter its address. Drag to pan. Zoom with buttons or the
wheel. Toggle layers and print as needed. A private file always retains
both views. Only player files are shareable.

The private project includes its own referee PNG, both SVGs, two HTML
files, local skill, source data and notes. The same image can be requested
as a separate file. Equivalent formats are deduplicated. Use a fresh
destination for distribution. A numeric suffix prevents clobbering loose
files and auto-named projects. An explicit existing project name is an
error on generation. An edit with changes or regeneration refreshes the
private project even if only a player handout was requested. A view-only
export with no repo in output leaves the source untouched.

Do not share a receipt containing a seed. Use neutral project names,
labels, seeds and paths. Avoid real identities in authored data. The
program preserves text supplied by a referee, including public labels.
Review handouts and never rely on automatic redaction of free text.
