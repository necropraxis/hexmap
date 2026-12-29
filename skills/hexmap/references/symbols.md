# Drawing and symbol packs

## Pack selection

- bw1981 preserves the 22 original monochrome drawings and layout.
- color1991 uses flat fills and compact silhouettes. Sea, lake, plains and
  desert are intentionally fill-only. Forest cover on a hill keeps the
  hill's ochre fill. Sea one step from land is pale, two to three steps
  offshore is medium, and the remainder is deep. Lakes stay pale.
- liguo1072 uses original layered washes, curled contours, hooked pines,
  small pavilions and quiet open ground. The silk palette is RGB.

Both new packs support five additional site types for manual placement:
capital, lighthouse, sacred-tree, red-tower and waterfall. Equal priorities
use capital first, the standard order below, then lighthouse, sacred-tree,
red-tower and waterfall. A type without art stays in the inspector.
The five additional types are never added automatically.

Use these commands with H set to the script.

~~~sh
python3 "$H" 24w 18h symbols=color1991 seed=atlas
~~~

~~~sh
python3 "$H" edit source=west-march symbols=liguo1072 \
    view=player output=png,html
~~~

~~~sh
python3 "$H" symbols=liguo1072 palette=greyscale output=svg
~~~

## Choosing a pack

~~~sh
python3 "$H" --list-symbols
~~~

~~~sh
python3 "$H" 12w 8h seed=coast symbols=./hotan1710.zip output=png
~~~

~~~sh
python3 "$H" edit source=west-march copy_as=hill-country \
    symbols=./hills.zip dry_run=true
~~~

The three built-ins are selected by ID. Each has its own drawing layout
and route treatment. A path selects a custom pack with its manifest's
base profile. Use the same path syntax for a folder or a ZIP. Capitalization
of a path matters. Explicit external inputs are never registered globally.
Existing B/X stocking, seeds, discovery and player visibility are unchanged.

## Single-pack ZIP format

Hexglyph's package command produces this format. Keep one top-level
directory named for the manifest's name. Use 1 to 64 characters,
starting with a lowercase ASCII letter and continuing with lowercase
letters, digits or hyphens. The ZIP filename itself is unrestricted
apart from its .zip extension. The contents are flat under that root.

- pack.json is a UTF-8 manifest. All three schemas are supported.
  Include a name for ZIP distribution. Plain directory packs may omit it.
- Include just the referenced .svg and .png files. A null entry
  represents a fill-only terrain. Omitted keys inherit from the base.
- Include license.txt and provenance.txt with released artwork. These
  optional inputs must be UTF-8 and are preserved when creating a project.
- Use stored or DEFLATE entries, up to 256 members including any directory
  entry. Limit the ZIP to 16 MiB and total expanded content to 32 MiB.
  Each text file is limited to 64 KiB and each drawing to 4 MiB.
- No links, encrypted members, duplicate or case-colliding member names,
  other subdirectories, nested archives or undeclared files. A collection
  ZIP with multiple packs is a distribution container. Supply a single
  pack to the renderer.

For example, hill.zip can contain hill/pack.json, hill/hills.svg,
hill/license.txt and hill/provenance.txt. The manifest may name
bw1981, color1991 or liguo1072 as its base. Folder and ZIP inputs share
the same drawing checks. The renderer reads bounded data in memory,
validates even unused drawings and closes the ZIP. No temporary
extraction, network request or persistent cache is required.

## Bundling artwork in a release

Place a validated single-pack archive at assets/packs/ID.zip. Its ID,
internal root and manifest name must agree. Core packs are mandatory.
Reserve bx1981 for compatibility and custom for project-local artwork.
Additional packs inherit from a core pack only. Rebuild and verify
with --list-symbols, then check rendering and a portable campaign.
Ordinary exports open only the chosen pack and its base. Fresh projects
carry all bundled archives. Use a deterministic writer with sorted
member paths, fixed ZIP timestamps and regular-file permissions.

## Reading the monochrome map

The included bw1981 pack contains 22 original, monochrome ink drawings.
Inspect the individual SVGs inside assets/packs/bw1981.zip for the legend. The drawings and address
numerals use the skill's MIT license. No proprietary game artwork or fonts
are required.

Terrain symbols are sea, lake, plains, hills, mountains, forest, marsh,
desert, tundra, jungle, badlands and volcano. Water is tinted. Dark shores
mark edges shared with land. Forest or jungle cover replaces the underlying
terrain symbol except on water, mountains and volcanoes. A grey line marks
a river, a double line a road and a dotted line a trail.

Filter the world for the intended audience first. Of its built sites in
each cell, display the highest numeric priority (default 0). Break ties in
this order, then by ascending site ID:

1. City (star in a circle)
2. Stronghold (castle)
3. Town (house in a square)
4. Village (two houses)
5. Tower (battlements)
6. Ruins (broken wall)
7. Shrine (temple)
8. Inn (hanging sign)
9. Outpost (flag over a tent)
10. Bridge (three arches)

Additional sites and features, including natural lairs and hazards, remain
in the HTML inspector. A label on the hex or selected built site is an SVG
tooltip. Labels are not printed over the artwork. Player maps suppress
printed addresses. Hex selection and lookup still use public coordinates.

## Proportions and printing

The horizontal or vertical distance across opposite flat sides is hex_px.
The address is drawn in tabular path numerals, centred horizontally, in
the bottom quarter. Ink spans 77-93% of a flat-top cell's bounding height
or 77-89% of a pointy-top cell's height, clear of the taper. In both views
the symbol area is centred at 37.5% of the height. Fit a single mark into
64% of the width by 34% of the height. For two marks use 30% width each
with a 4% gap, terrain left and site right. Routes run below the artwork
with small knockouts where necessary.

At 150 pixels per hex and 300 dpi the default PNG is 7,079 by 5,325 pixels
including margins. Print at full size on 24 by 18 inch stock if printable
margins allow, or tile it. The pointy equivalent is 8,175 by 4,611 pixels.
Use 200 pixels per hex for larger type on larger paper. For small paper,
print a crop. Fit-to-page of a full 53 by 34 map makes addresses very small.
The SVG is scalable. Set its physical print width explicitly to match the
raster (pixel width divided by 300 inches).

## Color and translucent artwork

Schema 2 and 3 manifests support optional base and style. Base defaults to bw1981
and must name one bundled pack. Omitted drawings inherit, while a null
terrain draws only the fill. The symbols object is required. For example:

~~~json
{
  "schema": 2,
  "name": "watch",
  "base": "color1991",
  "style": {
    "ink": "#28231c",
    "fills": {"plains": "#a9cc75"},
    "grid_opacity": 0.23
  },
  "symbols": {"tower": "watch.png", "hills": "hills.svg"}
}
~~~

~~~sh
python3 "$H" symbols=./watch seed=valley output=repo
~~~

Use #RGB or #RRGGBB paint. SVG opacity, stroke-opacity and fill-opacity
are decimals from 0 to 1. Other shape and file restrictions below apply.
Use transparent PNGs. Persisted native-color replacements use RGBA even
when the initial export requests greyscale. No metadata is required.
Always keep the original art and its license.

See pack.json inside the bundled ZIPs for live examples. Style colors are paper,
ink, grid, river, road, trail, coast, offshore and deep. Fills is a mapping
of terrain IDs to colors. grid_opacity ranges from 0 to 1. The grid,
river, road, trail and coast widths use the suffix _width and are fractions
of hex_px greater than 0 and at most 0.3. frame is boolean. New packs use
a single shared grid edge, rounded shores and fill-matched clearances.
Player single marks have extra space. Pairs retain the original two slots.

## Replacing drawings with a legacy manifest

Set symbols to a local directory containing pack.json and individual art
files. Only include entries to replace. The bundled pack supplies the rest.

~~~json
{
  "name": "local",
  "author": "Illustrator",
  "license": "MIT",
  "symbols": {
    "hills": "low-hills.svg",
    "tower": "watchtower.png"
  }
}
~~~

Use exact lower-case IDs from the bundled pack. Use plain file names with
ASCII letters, digits, hyphens or underscores and a lower-case .svg or .png
extension. Keep files directly beside the manifest, with no links, paths or
subdirectories. Limit the manifest to 64 KiB and each image to 4 MiB.
Use drawings whose redistribution terms allow inclusion in the project
and its exports. Keep any required credits and license notices with them.

- SVG: UTF-8, a numeric viewBox, transparent background and self-contained
  geometry. Allowed elements inside svg are g, path, rect, circle, ellipse,
  polygon, polyline and line. Define coordinates directly. Use numeric
  dimensions without units, fill, stroke, stroke-width, stroke-linecap,
  stroke-linejoin and fill-rule. Colours may be black, white, none or
  greyscale hex triplets such as #444 and #ededed. Omit XML declarations,
  comments, entities, transforms, text, style, external references and IDs.
- PNG: a single image with some transparency, up to 2048 pixels on each
  side. Pixels are converted to greyscale and alpha and re-encoded.
- Centre the ink with a small inset so strokes fit inside the drawing.
  Check a two-symbol hex at final print size. Prepare full-background
  hex tiles as individual transparent marks before use. This format does
  not directly import native Hex Kit, Worldographer or Tiled projects.

## Art references

The color atlas uses the supplied color1991 visual specification.
The ink pack interprets features of the following historical landscapes
at symbol scale. It does not embed or trace museum images.

- Guo Xi, Early Spring (1072). https://artsandculture.google.com/asset/0gEYL451TLg-OA
- Guo Xi, Old Trees, Level Distance. https://www.metmuseum.org/art/collection/search/39668
- Clearing Autumn Skies over Mountains and Valleys, traditionally attributed to Guo Xi. https://asia-archive.si.edu/object/F1916.538/
- Yao Yanqing, Traveling through Snow-Covered Mountains. https://www.metmuseum.org/art/collection/search/39549
- Wang Hui, Snow Clearing: Landscape after Li Cheng. https://www.metmuseum.org/art/collection/search/40021

## Drawing families

Use pack.json schema 3 for optional alternatives. The same logical terrain
and site IDs work in every pack. The renderer resolves cover and chooses
the visible site before selecting art. Each local entry replaces its whole
inherited family. Omission inherits, a string gives one drawing and null
suppresses a terrain drawing while keeping its fill. A family looks like this.

~~~json
{
  "schema": 3,
  "name": "coast",
  "symbols": {
    "sea": {
      "primary": "sea.svg",
      "variants": ["sea-02.svg", "sea-03.svg"],
      "rare": ["sea-rare-01.svg"],
      "rare_one_in": 256
    },
    "hills": "hills.svg",
    "lake": null
  }
}
~~~

Use a primary and at least one nonempty array. Both arrays are ordered.
Do not repeat a filename within a family, including across roles or case.
Each flat filename is at most 255 ASCII characters including the extension.
Use rare_one_in only with rare. It is an integer of at least 64 and defaults
to 256. Check every member even if no map happens to use it. Keep animal
imagery out of primary and ordinary drawings. Reserve a sea monster or
similar exceptional motif for a rare drawing in an appropriate family.
Content review is visual. A parser cannot identify subjects from SVG paths.

Hexmap's glyph_variants setting has three values.

- auto uses a single 1/N test per eligible mark. On success it chooses one
  rare member. Otherwise it chooses from primary and variants together.
- ordinary uses the same ordinary selection and skips the rare test.
- off always uses the primary. Single drawings work in every mode.

The versioned selection rule uses the UTF-8 bytes of a compact JSON array
[seed,"glyph-v1",address,feature,purpose]. Use five strings, a four-digit
CCRR address, no spaces between tokens, no Unicode normalization and no
ASCII escaping of non-ASCII text. Use standard JSON escapes for quotes,
backslashes and control characters as in JSON.stringify. Interpret the full
SHA-256 digest as an unsigned big-endian integer. Reduce modulo the bound.
For purpose rare-test the bound is N and zero succeeds. For rare-index
the bound is the number of rare drawings. For ordinary-index it is one
plus the length of variants. Index from zero with primary first. Drawing
order matters. Adding a rare drawing changes no rare locations. Selection
is independent of filenames, stock, traversal, orientation, audience and
palette. Adjacent hexes may repeat. A small sea may show no monsters.

See glyph-vectors.json for independent digest and index examples and
pack.schema.json for the renderer's JSON Schema Draft 2020-12 contract.
Both are development references and stay outside pack archives. Runtime
checks also enforce integer spelling, duplicate keys, file availability,
geometry, archive limits, names and collisions.
