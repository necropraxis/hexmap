# Stocking a wilderness

Use `stocking=none` for geography alone. Select `stocking=bx` (alias
`b52`) to create adventure prompts. These are starting points. Decide the
inhabitants, rewards, clues and consequences as the party approaches.

## Choose a prompt source

Use stocking_grammar=classic (the default) for the original descriptions,
stocking_grammar=wilderness for compositional prompts, or a local JSON
file to supply original rules. All three use identical dice and site
records. Only the private detail changes. Supply a grammar only with
active B/X stocking. See [grammar authoring](grammar.md) for examples,
the supported Tracery subset and portable replay.

## How to read the rolls

Each eligible land hex gets an independent d6. Use a fresh treasure die
when indicated. A positive treasure result calls for a reward, with its
nature and value left to the referee.

| Roll | Opportunity | Treasure on a fresh d6 |
|---|---|---|
| 1 or 2 | A creature's base or dungeon entrance | 1 through 3 |
| 3 | A dangerous place | 1 or 2 |
| 4 | A special location | No automatic roll |
| 5 or 6 | No primary adventure site | 1 |

Split special locations equally between a strange encounter with the
environment and a settled place. For a settlement, give a stronghold,
town, village and outpost equal chances. Half of strongholds also have a
community in the same hex. Choose that community equally from town,
village and outpost, then stop.

The generator skips sea and lake cells. An otherwise empty result with
treasure creates a hidden cache. Bare empty results take no space in the
stock table. A vacant stretch can still have distinctive geography, paths
or manually keyed sites. Only count an absent entry as a rolled empty if
the cell was eligible and stocked.

A stock record holds a private prompt in `detail`, the primary `result`,
a `treasure` flag and, where applicable, a `special` subtype. The related
site records carry public names, discovery conditions and locations.
Generated sites start unknown to the party. On a stronghold result the
extra community has its own record and lower display priority. It is
possible to know one without knowing the other.

## Use the distribution

For N eligible cells, expect N/3 lairs, N/6 hazards, N/6 specials and N/3
empties. Of those specials, expect N/12 settled hexes and N/48 strongholds.
Companions add N/96 sites without adding settled hexes. Expect 5N/18
treasure results before hand-placed rewards. For 1,802 eligible cells
this works out to about 150 settled hexes, 38 strongholds, 19 companion
sites and 501 treasure results. Actual draws vary.

For a quick sense of danger, treat a settled hex as controlled by its
inhabitants, its unsettled neighbors as contested, and farther ground as
wilderness. Adjust for alliances, terrain and roads. This interpretation
does not change the dice. A hostile tower may project danger rather than
safety.

Each address uses its own random stream from `stocking_seed` or, if
omitted, the map seed. Changing the stock seed allows new prompts without
replacing the geography. Key important results before regenerating. Check
that the revised prompts agree with established places and campaign events.

## Source

Original operating guidance based on necropraxis, "Hex Stocking"
(2012-06-05). Independent land rolls, the companion selection rule, cache
handling, site data and suggested frontier interpretation are hexmap's
implementation choices.

https://necropraxis.com/2012/06/05/hex-stocking/
