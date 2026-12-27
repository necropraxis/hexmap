# Drawing and symbol packs

## Reading the map

The included bx1981 pack contains 22 original, monochrome ink drawings.
Open its individual SVG files to see the legend. The drawings and address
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

## Replacing drawings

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
