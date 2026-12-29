"""Independent B/X-style rolls. See references/stocking.md for the table."""

import json
from pathlib import Path

import grammar as text_engine
from grid import rng


LAIRS = (
    ("tower", "obvious", "Bell tower", "A thief rings the bell to call a flock of harpies."),
    ("ruins", "obvious", "Old baths", "Bandits keep their prisoners in the cold cistern."),
    ("dungeon", "hidden", "Root cellar", "Burrowers have broken through into a royal tomb."),
    ("lair", "hidden", "Split rock", "A pair of stone cats trade stolen voices for salt."),
    ("shrine", "obvious", "Wax chapel", "The candle keeper rents out the dead by the hour."),
    ("lair", "hidden", "Salt hollow", "A giant has penned a merchant caravan here."),
)
HAZARDS = (
    ("hazard", "hidden", "Soft ground", "A crust of dry earth conceals a deep shaft."),
    ("hazard", "obvious", "Red dust", "A gust blinds anyone crossing without a veil."),
    ("ruins", "obvious", "Fallen arch", "The arch drops a stone whenever someone lies."),
    ("hazard", "hidden", "Old snare", "A trip line raises a net and rings a distant gong."),
    ("hazard", "obvious", "Briar wall", "Fresh blood makes the thorns grow across the trail."),
)
TRICKS = (
    ("shrine", "obvious", "Copper idol", "A bent coin buys a true answer about yesterday."),
    ("landmark", "obvious", "Three stones", "Their shadows point to the nearest fugitive."),
    ("landmark", "hidden", "Mirror pool", "The reflection shows the next traveler to arrive."),
    ("bridge", "obvious", "Low bridge", "Crossing backward leaves a double on the far side."),
    ("landmark", "obvious", "White stump", "Knock twice to hear a distant conversation."),
)
SETTLEMENTS = ("stronghold", "town", "village", "outpost")
RUMORS = (
    "The watch pays for news of a missing courier.",
    "A debt collector has hired every local guide.",
    "Pilgrims arrive carrying identical sealed letters.",
    "The well yields a silver ring each dawn.",
    "A market for stolen relics opens after midnight.",
    "Two families claim the same burial ground.",
)


def _settlement(dice, addr, kind):
    start = dice.choice(("Ash", "Black", "Clay", "Crow", "Elm", "Fox", "Grey", "High",
                         "Iron", "Low", "Moss", "Oak", "Red", "Thorn", "West", "Wolf"))
    end = dice.choice(("barrow", "cross", "down", "fall", "field", "gate", "hall", "haven",
                       "hold", "mark", "mere", "stead", "stone", "vale", "watch", "wick"))
    return {"at": addr, "type": kind, "access": "obvious", "known": False,
            "label": start + end, "priority": 10}


def generate(cfg, hexes, grammar=None):
    """Return sparse stocking records and sites. Omit unstocked water and bare empties."""
    stock, sites = {}, {}
    if cfg["stocking"] == "none":
        return stock, sites
    if cfg["stocking"] != "bx":
        raise ValueError(f"Unsupported stocking: {cfg['stocking']}")
    seed = cfg.get("stocking_seed") or cfg["seed"]
    for addr, cell in sorted(hexes.items()):
        if cell["terrain"] in ("sea", "lake"):
            continue
        dice = rng(seed, "stock", addr)
        roll = dice.randint(1, 6)
        sid = "bx-" + addr
        extra = {}
        if roll <= 2:
            result, treasure = "lair", dice.randint(1, 6) <= 3
            feature = dice.choice(LAIRS)
        elif roll == 3:
            result, treasure = "hazard", dice.randint(1, 6) <= 2
            feature = dice.choice(HAZARDS)
        elif roll == 4:
            result, treasure = "special", False
            if dice.randrange(2):
                kind = dice.choice(SETTLEMENTS)
                sites[sid] = _settlement(dice, addr, kind)
                if kind == "stronghold" and dice.randrange(2):
                    companion = _settlement(dice, addr, dice.choice(SETTLEMENTS[1:]))
                    companion["priority"] = 5
                    sites[sid + "-companion"] = companion
                stock[addr] = {"result": result, "treasure": treasure,
                               "special": "settlement", "detail": dice.choice(RUMORS)}
                continue
            extra["special"] = "trick"
            feature = dice.choice(TRICKS)
        else:
            if dice.randint(1, 6) != 1:
                continue
            result, treasure = "empty", True
            feature = ("cache", "hidden", "Buried cache", "A survey stake marks a sealed jar.")
        kind, access, label, detail = feature
        stock[addr] = {"result": result, "treasure": treasure, "detail": detail, **extra}
        sites[sid] = {"at": addr, "type": kind, "access": access, "known": False,
                      "label": label, "priority": 10}
    if grammar is not None:
        for addr, record in stock.items():
            site = sites["bx-" + addr]
            record["detail"] = _description(grammar, seed, addr, hexes[addr], site, record)
    return stock, sites


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"grammar: duplicate key {key!r}")
        result[key] = value
    return result


def load_grammar(selection):
    """Read one local or bundled document. Retain the source JSON for portable replay."""
    if selection == "wilderness":
        path = Path(__file__).resolve().parents[1] / "assets/stocking/wilderness.json"
    else:
        path = Path(selection)
    if not path.is_file():
        raise ValueError("grammar: expected a local JSON file")
    with path.open("rb") as f:
        data = f.read(65537)
    if len(data) > 65536:
        raise ValueError("grammar: exceeds 64 KiB")
    try:
        doc = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    except (json.JSONDecodeError, UnicodeError, RecursionError) as exc:
        raise ValueError("grammar: invalid UTF-8 JSON document") from exc
    compile_grammar(doc)
    return doc


def compile_grammar(doc):
    rules = text_engine.compile_grammar(doc)
    missing = {"lair", "hazard", "trick", "settlement", "cache", "reward"} - rules.keys()
    if missing:
        raise ValueError("grammar: missing root(s): " + ", ".join(sorted(missing)))
    for name, rule in rules.items():
        if name.split("_", 1)[0] in ("lair", "hazard", "cache"):
            if rule.max_bytes + 1 + rules["reward"].max_bytes > 1024:
                raise ValueError(f"grammar: {name} with reward may exceed 1024 bytes")
    return rules


def _description(rules, seed, addr, cell, site, record):
    root = record.get("special", record["result"])
    if root == "empty":
        root = "cache"
    kind = site["type"]
    terrain = cell["terrain"]
    context = dict(site=site["label"], address=addr, terrain=terrain, cover=cell.get("cover") or "",
                   kind=kind, base=record["detail"])
    for name in (f"{root}_{kind}_{terrain}", f"{root}_{kind}", root):
        if name in rules:
            break
    detail = text_engine.expand(rules, name, context, rng(seed, "stock-text-v1", addr, "detail"))
    if record["treasure"]:
        reward = text_engine.expand(rules, "reward", context, rng(seed, "stock-text-v1", addr, "reward"))
        detail += " " + reward
    if len(detail.encode()) > 1024:
        raise ValueError(f"grammar: description at {addr} exceeds 1024 bytes")
    return detail
