# Working with a campaign

## Source of truth

- map.json is the generation snapshot. Schemas 1 and 2 record the project name,
  created_with and generated_with versions, settings, optional reference
  field and base (hexes, sites, lines, stock).
- edits.json is the human layer. All four dictionaries are present even if
  empty. Hex fields merge individually. Other records replace their base
  records by ID or address. A null record suppresses the base record.
  Removing an overlay entry restores the generated value on the next build.
- key.md and play.md are private UTF-8 Markdown. Use plain prose.
- skills/hexmap contains the portable skill. An optional symbols directory
  holds custom pack replacements. exports is rebuilt by the script.
  exports/build.json reports the last renderer version and pixel size.
- Back up or version the source files before changing established
  geography. Save the whole directory when moving a project. If restoring
  from source, regenerate exports with edit source=. output=repo.

## Upgrading a campaign

Hexmap 0.4.0 keeps campaign schema 2. Reading an existing map never
replaces the campaign's own skill. A new project or explicit copy gets
one ZIP per bundled pack under skills/hexmap/assets/packs/. For custom
art, either a directory or a single-pack ZIP produces an editable
symbols/ directory. Its manifest contains local filenames. The native
drawings and any supplied license.txt and provenance.txt files stay
with the project. Keep the original archive for redistribution.

New projects use schema 2. It records canonical symbols, glyph_variants, palette policy
and stocking_grammar in settings. Compositional projects also store a
top-level grammar object with the complete validated schema 1 text
grammar. This snapshot takes precedence over changes to external files
or the bundled grammar until a replacement is explicitly requested.
Generated stock descriptions remain ordinary strings in base.stock.
Custom files are saved under symbols/ and identified as custom. There are
no external input paths in the saved settings.

Schema 1 remains readable and writable by the new CLI. Keep the original
bundled skill for replay. Loose renders can change styles. To upgrade or
persist a pack change, point H to the 0.4.0 script, keep your original,
and run these from the directory containing old-marches.

~~~sh
python3 "$H" edit source=old-marches copy_as=ink-marches \
    symbols=liguo1072 dry_run=true
~~~

~~~sh
python3 "$H" edit source=old-marches copy_as=ink-marches \
    symbols=liguo1072
~~~

The copy retains base records, reference samples, generation provenance,
edits, key and log. Standard project guidance files travel with it. The
portable skill and exports are rebuilt. Referenced custom art is packed
when its pack remains active. Extra source files do not travel. Check
the warnings and retain the source. Older copies of custom PNGs already
saved in grey require the original color files to restore their colors.
The schema 1 reader rejects schema 2. To roll back, reopen the original with
its own bundled skill. Later edits to the copy do not propagate back.

To enable compositional prose on the copy, first inspect the dry run.
A reroll protects existing campaign records as described below.

~~~sh
python3 "$H" edit source=ink-marches regenerate=stocking \
    stocking=bx stocking_grammar=wilderness output=repo dry_run=true
~~~

~~~sh
python3 "$H" edit source=ink-marches regenerate=stocking \
    stocking=bx stocking_grammar=wilderness output=repo
~~~

## Addresses

CCRR is a string with two digits per component, starting at 0101 in
the northwest. Count columns east and rows south. Order by column,
then row. The flat grid offsets even columns down half a step. The
pointy grid offsets even rows right half a step. Neither wraps.

On a flat map, 0302 has neighbors 0301, 0401, 0402, 0303, 0202 and
0201 from north clockwise. On a pointy map the list from northeast
is 0401, 0402, 0403, 0303, 0202 and 0301. Keep in-bounds neighbors
only. Grid distance counts steps across shared sides. It has no fixed
physical scale. Changing dimensions, orientation or the saved pack in place is
unsupported. For a new topology, start a separate project and migrate
authored entries deliberately. Never silently crop or renumber records.

## Sparse edit example

Replace or augment edits.json, preserving unrelated entries. Each site
and route has its own stable ID in lowercase kebab-case. The prefixes
bx- and river- belong to generated sites and waterways.

~~~json
{
  "hexes": {
    "0302": {"terrain":"hills","cover":"forest","label":"Long Ridge","public":true},
    "0402": {"landmark":"Split crag","visible_from":["0302"]}
  },
  "sites": {
    "west-gate":{"at":"0302","type":"village","access":"obvious","known":true,"label":"West Gate"},
    "old-stair":{"at":"0302","type":"dungeon","access":"hidden","known":false,"note":"Under the well."}
  },
  "lines": {
    "old-way":{"type":"road","path":["0301","0302","0303"],"known":true}
  },
  "stock": {}
}
~~~

Terrain values are sea, lake, plains, hills, mountains, forest, marsh,
desert, tundra, jungle, badlands and volcano. Optional cover is forest,
jungle or null. Add a private note, label or landmark to a cell. Only
public=true publishes that cell's label and landmark. A visible_from
array adds referee reminders at the listed addresses without disclosing
locations to players. Use the same field for a site's sightlines.

A site needs at, type and access. Use a short lowercase type such as
city, village, tower, ruins, cave, lair or dungeon. A higher integer
priority wins the second symbol slot. Discovery is controlled by known,
independent of obvious or hidden access. A known site publishes its type
and label. Private notes and stock are never copied to the player map.
Set a line's type to river, road or trail, with a path of at least two
adjacent hexes. Natural rivers are visible unless marked known=false.
New manual lines default to private. Terrain and coasts are public.

## Edit commands

A request can apply a list of commands in order, without retyping records.
For example:

~~~json
{
  "action": "edit",
  "source": "west-march",
  "output": ["repo"],
  "changes": [
    {"op":"set-hex","at":["0302","0303"],"cover":"forest"},
    {"op":"add-site","id":"ivy","at":"0302","type":"tower","access":"hidden","label":"Ivy Tower","priority":20},
    {"op":"add-line","id":"pass","type":"trail","path":["0301","0302"],"known":true}
  ]
}
~~~

- set-hex patches one address or an array of addresses. A change of
  terrain clears cover if omitted. Local edits do not reroute rivers.
- add-site and add-line create records. New sites default to obvious
  and unknown. set-site and set-line patch a record by id. For example,
  {"op":"set-site","id":"ivy","known":true} reveals the tower. remove-site
  and remove-line take only id. Delete or patch only existing records.
- set-stock patches private result (empty, hazard, special or lair),
  treasure (boolean), optional special subtype and detail at one address.
  Stock and sites are separate. Update each intentionally.
- Make edits first and reroll separately when a change should affect
  the roll. Within one request, generation precedes edit commands.

## Key and log

Use one heading per keyed address. Leave ordinary cells out. Body text
and a title are optional. The private inspector shows the key as text.

~~~markdown
## 0302 West Gate

The gate closes at sundown. A hollow well connects to 0402.

## 0402

The crag rings when a caravan approaches.
~~~

An event can occupy one line in play.md. Add details only if needed.

~~~markdown
- Day 4 | 0302 | Found the stair.
- Day 5 | 0302 to 0402 | Fog. Followed the bell. Camped by the crag.
~~~

Log and key text never toggle discovery. Update known explicitly.
Ordinary edits preserve these files verbatim.

## Reroll and replay

To redraw only the unprotected adventure prompts, request
regenerate=stocking with a new stocking_seed. For a new landscape use
regenerate=geography with a new seed. On a stocked map include both
layers. Changing crop requires a new reference_image. If no seed or
inputs change, rerolls are repeatable within the same generator and
dependency versions. A normal render reads the stored records instead.

Rerolls preserve the old stocking at edited cells, edited or removed
sites, key headings and four-digit addresses in the log. A four-digit
year in a log can also protect a cell. Hand-authored terrain and routes
survive on top of the new geography. Review water crossings and protected
sites after rerolling. Replacing the landscape can put a settlement at
sea. A warning requests review rather than deleting the location.

The version field in the skill frontmatter is authoritative. Keep a
project's bundled version for repeatability. Refuse an unknown map schema.
Migrate a separate copy before upgrading a live campaign.

## Stable artwork

A pack's schema is separate from the map's schema. A 0.4 project saves
glyph_variants in settings and the most recent mode in exports/build.json.
For a persistent change use copy_as with the new setting. In-place
regeneration preserves the original setting, including its absence on
old projects. Reopen new copies with the included 0.4 renderer. The
custom symbols directory keeps native primaries, ordinary and rare
alternatives, their original order and notices even when the current
view uses greyscale or suppresses variation.
