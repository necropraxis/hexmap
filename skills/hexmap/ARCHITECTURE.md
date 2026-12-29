# Hexmap system map

The public entry is scripts/hexmap.py (CLI or one JSON request). See
references/contract.md. The release version lives in SKILL.md.

| Owner | Public operations | Allowed local dependencies |
|---|---|---|
| hexmap | prepare, request | geography, stocking, project, render |
| grid | addresses, neighbors, center, dimensions, distance, rng | None |
| geography | reference_field, generate | grid |
| stocking | load_grammar, compile_grammar, generate | grid, grammar |
| grammar | compile_grammar, expand | None |
| project | check_source, merge_hexes, preserve_stock, combine, apply_changes, validate_world, public_world, export | grid, render |
| render | bundled_names, inventory, canonical_name, resolve_pack, validate_pack, copy_pack, svg, raster | grid |

The CLI validates source settings and controls generation order. Generation
precedes requested edits. Preserve old rolls separately from text expansion.
Project owns the snapshot, overlays, notes, export staging and packaging.
Render resolves directories and single-pack ZIPs into the same validated
drawing families. Only render interprets pack members, selection, inheritance, color
and notices. Project copies whole bundled archives through its allowlist
and asks render to persist custom overrides as editable native art. Filter the player world
in project before invoking render. Native art remains independent of the
output palette. Ordinary renders consume stored descriptions.

Run tests outside the installation or set TMPDIR to a writable directory
outside the skill. Set ROOT to the absolute skill directory.

~~~sh
python3 -B -m unittest discover -s "$ROOT/tests" -v
~~~

For a focused run append -p test_grammar.py, test_game.py,
test_geography.py, test_symbols.py, test_migration.py or test_hexmap.py.
