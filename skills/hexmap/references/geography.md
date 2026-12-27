# Geography

Choose a mode based on the feature the referee wants to control.

- `geography=realistic` gives broad landforms, rolling uplands and connected river systems where drainage permits.
- `geography=tectonic` raises mountain belts where seeded regions move together. The highest peaks can be volcanic. The effect suggests plate boundaries without simulating geology.
- `geography=islands water=0.65` favours an archipelago. Shorter elevation waves and lower coasts break up the land. Small water fractions may yield one large island or a mainland.
- `biome=forest` puts forest in at least 68% of land hexes, grouped in patches. Any supported land terrain can dominate. Water keeps its allotted share. A dominant biome takes priority over climate and relief.
- `reference_image=stone.png` uses a single local still image as a source of geographic patterns. Use `geography=ref` only as a scoped alias.

## Controls

Set `water` from 0 to 1. The generator rounds that share of all cells to the nearest hex, breaking ties upward. Water that connects to a map edge becomes sea. Enclosed water becomes lakes. A water-free region can have rivers leaving the map.

Use `relief=low`, `mixed` or `high` to change the share of peaks and uplands. Use `climate=cold`, `temperate`, `hot` or `dry` to influence vegetation and the extent of tundra, desert and jungle. Elevation cools the terrain, the south tends to be warmer, and riverbanks and lakeshores favour wetlands or vegetation. Wooded hills can record secondary cover.

## Interpreting images

Accept one still PNG, JPEG, WebP, BMP, TIFF or GIF up to 24 megapixels. Use `fit=contain` to preserve the whole image or `fit=cover` for a centred crop. Transparent areas and uncovered margins use procedural terrain. If no opaque centre remains, try a wider crop or use a more opaque reference.

Light areas favour high ground. Use `invert=true` to reverse that relationship. Blue and green favour wetter terrain, red favours dry ground and local contrast favours relief. Set `strength` from 0 to 1. At zero the result matches realistic mode. At one the image dominates elevation, with a little procedural variation to break up flat areas. A nearly uniform image supplies little geographic structure.

For example, a dark branching vein in pale stone can suggest a drowned inlet. Increase water to connect more of the low ground, or invert the image to suggest a ridge. The sampler does not interpret objects or transcribe text. Existing lettering may affect the topography. Check the result before using a reference with large captions.

The private project retains three integer samples per covered hex (light, moisture, contrast), with values from 0 to 255. These can preserve recognizable patterns. Never publish the source project as a player handout. The original file, path and image metadata are not required to replay the field. Changing the crop requires a new image sample.

## Reproduction and drainage

Seeded waves at several scales determine land, ridges, heat and rain. Sampling uses fixed grid units independent of export resolution. A priority flood from water and the map boundary assigns each inland hex a downstream neighbour. Runoff accumulates downstream. Channels above a catchment threshold form tributaries and rivers, ending at another channel, water, or the map edge. Small maps and narrow islands may have no large streams.

Rerendering reads the stored map. Redrawing geography recomputes terrain and channels. A manual terrain edit does not reroute a river. Review adjacent hexes, channels, sites and keys after changing a coast or mountain pass. A hex represents a travel choice, with no assumed mileage.
