# Compositional stocking

A grammar builds private referee prompts from short phrases. It runs only
when generating or regenerating stock. A normal export reads the finished
descriptions already saved in the project. The B/X dice, public site names,
discovery flags, treasure and companion settlements are independent of the
grammar.

Use Python 3.11+ with the path to scripts/hexmap.py in H. Try the bundled
wilderness grammar from a separate working directory:

~~~sh
python3 "$H" 12w 10h stocking=bx stocking_grammar=wilderness \
    water=0.2 seed=alder-7 name=old-road output=repo
~~~

Open old-road/exports/referee.html and inspect 0103. This bell tower has
prisoners and a line of knotted felt. The site at 1106 is also a bell
tower. Its bell speaks and its stock includes treasure.

## Write a local grammar

Save this complete UTF-8 document as local.json. Use a JSON array of
choices for each rule, even when it has one choice.

~~~json
{
  "schema": 1,
  "rules": {
    "lair": ["#base#"],
    "lair_tower": [
      "#keeper.a.capitalize# rings #signal# to summon #crew#. #entry#."
    ],
    "keeper": [
      {"text": "outlaw", "weight": 3},
      "smuggler"
    ],
    "signal": ["twice", "three times"],
    "crew": ["the river gang", "the salt thieves"],
    "entry": [
      "A rope hangs down the blind side",
      "The cellar hatch bypasses the sentry"
    ],
    "hazard": ["#base# A line of painted stones marks a detour."],
    "trick": ["#base#"],
    "settlement": ["At #site#, #rumor#."],
    "rumor": [
      "the magistrate has disappeared",
      "a stranger is buying every available boat"
    ],
    "cache": ["A hollow boundary stone conceals a sealed jar."],
    "reward": [
      "A silver signet lies beneath a loose stone.",
      "The pay chest has a false bottom."
    ]
  }
}
~~~

Check the file before making changes:

~~~sh
python3 "$H" edit source=old-road regenerate=stocking \
    stocking_grammar=./local.json dry_run=true
~~~

Apply it to unprotected addresses:

~~~sh
python3 "$H" edit source=old-road regenerate=stocking \
    stocking_grammar=./local.json output=repo
~~~

On a fresh copy with no protected addresses, the tower at 0103 now reads
"An outlaw rings twice to summon the salt thieves. The cellar hatch
bypasses the sentry." At 1106 a smuggler gives the same signal, with a
silver signet as the reward. Add a lair_tower_hills rule to vary just the
first of these hooks.

The generation snapshot stores the validated JSON document, never the
external path. Omit stocking_grammar on subsequent stocking rerolls to
reuse that snapshot. Supply the path again to reload an edited file, or
use wilderness to reload the current bundled edition. Use classic to
restore the original procedure for unprotected cells. Existing saved
material in protected cells survives. See [campaign data](map-format.md).

## Rules and expansion

This is an independent restricted dialect of Tracery, with a hexmap schema
envelope, context bindings and integer weights.

https://github.com/galaxykate/tracery

- Require the roots lair, hazard, trick, settlement, cache and reward.
  Bare empties and water have no expansion. An empty with treasure uses
  cache. Special results use trick or settlement.
- For each main root, try root_kind_terrain, then root_kind, then root.
  Kind is the primary generated site's type. For example, a cache in a
  desert selects cache_cache_desert if present. A village uses
  settlement_village before settlement. Terrain means the primary terrain.
- Append a space and one reward expansion only on a positive treasure die,
  including a cache. Avoid promising treasure in the main text.
- Every string has weight 1. A weighted alternative has just text and
  weight. Draw an integer from zero through total weight minus one, then
  take the first cumulative weight above that number. Repeated strings
  are allowed. Singletons consume no random draw.
- Use #name# to expand a rule. Adjacent tags concatenate. Repeated tags
  draw independently, left to right, depth first. Apply up to three
  modifiers in written order after expansion. The .a modifier adds "a"
  or "an" by initial ASCII vowel. The .capitalize modifier uppercases
  an initial lowercase ASCII letter, preserving the rest. Write accented
  initials and exceptions to English spelling rules explicitly.
- Escape literal hash, backslash or brackets with a backslash after JSON
  decoding. For example, the JSON string `"\\#2"` expands to `#2`.
- Use case-sensitive names matching `[a-z][a-z0-9_]{0,47}`. No actions, rule
  mutation, computed names, cycles, includes or executable expressions.
  A rule must expand to nonblank text when selected as a root.

These names are reserved. Their expansions are literal text. No campaign
notes, private keys or authored overlays are supplied as terminals.

| Reference | Value | Maximum UTF-8 bytes |
|---|---|---:|
| #address# | Four-digit address | 4 |
| #site# | Generated primary site label | 32 |
| #kind# | Primary site type | 16 |
| #terrain# | Primary terrain | 9 |
| #cover# | Secondary vegetation or empty string | 6 |
| #base# | Original classic description | 128 |

The selected stocking seed, falling back to the map seed, drives a
separate stock-text-v1 stream per address and per part (detail or reward).
Changing reward alternatives cannot alter the main prompt. Key order
does not matter. Choice order does. Preserve generator and dependency
versions for reproducible rerolls.

## Validation and limits

The input file and compact saved grammar each have a 64 KiB limit. Supply
1-256 rules, each with 1-64 nonblank single-line alternatives of at most
512 UTF-8 bytes. Integer weights range from 1 to 1000. Duplicate keys are
errors. Diagnostics index alternatives starting at 1.

Validation checks even unused rules. Count a maximum of 12 nested rules
and 128 visits per root, including the root and each referenced terminal.
A single root must fit in 1024 UTF-8 bytes. The main prompt, separating
space and reward together must also fit in 1024 bytes. Validation uses
worst-case bounds, counting repeated tags, maximum context lengths and
article prefixes. Reserve lair_, hazard_ and cache_ prefixes for rules
that can be paired with a reward.

A rejected request reports a JSON error on standard error and exits with
status 2. Correct the indicated input rather than relying on a fallback.
