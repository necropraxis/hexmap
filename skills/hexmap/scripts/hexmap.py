#!/usr/bin/env python3
"""Generate, update and export a hexmap project. See references/contract.md."""
import hashlib
import json
import re
import secrets
import sys
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.search(r'^  version: "([^"]+)"', (ROOT / "SKILL.md").read_text(encoding="utf-8"), re.M)[1]
DEFAULTS = dict(width=53, height=34, orientation="flat-top", addressing="CCRR",
                palette="auto", glyph_variants="auto", view="referee", symbols="bw1981", stocking_grammar="classic",
                geography="realistic", water=0.25, climate="temperate", relief="mixed",
                stocking="none", hex_px=150, strength=0.65, fit="contain", invert=False)
LAND = "plains hills mountains forest marsh desert tundra jungle badlands volcano".split()
ENUMS = {
    "glyph_variants": "auto ordinary off",
    "action": "generate edit", "orientation": "flat-top pointy-top", "palette": "auto greyscale",
    "view": "referee player fog-of-war", "stocking": "none bx", "addressing": "CCRR",
    "geography": "realistic tectonic islands biome reference", "climate": "cold temperate hot dry",
    "relief": "low mixed high", "fit": "contain cover", "biome": " ".join(LAND),
}
ALIASES = {
    "action": {"gen":"generate", "create":"generate"},
    "orientation": {"flat":"flat-top", "pointy":"pointy-top"},
    "palette": {"grayscale":"greyscale"},
    "view": {"dm":"referee", "gm":"referee", "ref":"referee", "pc":"player",
             "fog":"fog-of-war", "fogofwar":"fog-of-war", "fogwar":"fog-of-war"},
    "geography": {"ref":"reference", "reference-image":"reference"},
    "stocking": {"b52":"bx"}, "output": {"image":"png", "jpeg":"jpg"},
    "addressing": {"ccrr":"CCRR"},
}
EXTRA = {"action","seed","stocking_seed","biome","source","name","reference_image","output",
         "destination","changes","regenerate","dry_run","copy_as"}
HELP = """hexmap [generate|edit] [53 34 | 53w 34h] [key=value ...]
hexmap --request request.json    (or --request - for stdin)
  Generate a greyscale PNG and private project with no arguments.
  edit source=PROJECT [changes=JSON] [regenerate=geography,stocking]
  view=referee|player  orientation=flat|pointy  stocking=none|bx
  symbols=bw1981|color1991|liguo1072|DIR|FILE.zip  palette=auto|greyscale
  glyph_variants=auto|ordinary|off
  --list-symbols lists bundled packs, native palettes, drawing counts and sites
  stocking_grammar=classic|wilderness|FILE  edit source=PROJECT copy_as=SLUG
  geography=realistic|islands|tectonic|biome|reference  reference_image=FILE
  seed=TEXT  name=SLUG  destination=DIR  output=png,jpg,svg,html,repo
  dry_run=true checks the request without writing. See references/contract.md."""


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj and obj[k] != v:
            raise ValueError(f"Conflicting values for {k}")
        obj[k] = v
    return obj


def read_json(path):
    content = sys.stdin.read() if str(path) == "-" else Path(path).read_text(encoding="utf-8")
    def strict(pairs):
        obj = unique(pairs)
        if len(obj)!=len(pairs):
            raise ValueError("Duplicate JSON property")
        return obj
    return json.loads(content, object_pairs_hook=strict)


def cli(args):
    if args[:1] in (["--request"], ["--json"]):
        if len(args) != 2:
            raise ValueError("Expected --request FILE or --request -")
        return read_json(args[1])
    pairs, sizes = [], []
    for token in args:
        if token.startswith("{"):
            pairs.extend(json.loads(token, object_pairs_hook=unique).items())
            continue
        token = token.removeprefix("--")
        if "=" not in token:
            val = token.lower()
            if re.fullmatch("[0-9]+[wh]?", val):
                sizes.append(val)
                continue
            if val == "ref":
                raise ValueError("Specify view=ref or geography=ref")
            possible = [k for k in ("action","view","orientation","stocking","geography")
                        if val in ENUMS[k].split() or val in ALIASES[k]]
            if val in LAND:
                possible = ["geography"]
            if len(possible) != 1:
                raise ValueError("Expected key=value, action, view, orientation or size")
            k, v = possible[0], val
        else:
            k, v = token.split("=", 1)
            k = k.replace("-", "_").lower()
            if k in ("width","height","hex_px"):
                v = int(v)
            elif k in ("water","strength"):
                v = float(v)
            elif k in ("changes","invert","dry_run"):
                v = json.loads(v, object_pairs_hook=unique)
            elif k in ("output","regenerate"):
                v = v.split(",")
        pairs.append((k,v))
    if sizes:
        if len(sizes) != 2 or not (all(s.isdigit() for s in sizes) or
                                   sizes[0].endswith("w") and sizes[1].endswith("h")):
            raise ValueError("Specify dimensions as 53 34 or 53w 34h")
        pairs += [("width",int(sizes[0].rstrip("w"))), ("height",int(sizes[1].rstrip("h")))]
    return normalize_pairs(pairs)


def normalize_pairs(pairs):
    result = []
    for k, v in pairs:
        if k == "kind":
            k = "view"
        if k not in DEFAULTS and k not in EXTRA:
            raise ValueError(f"Unknown option {k}")
        if k in ENUMS:
            if not isinstance(v,str):
                raise ValueError(f"{k} requires text")
            v = ALIASES.get(k,{}).get(v.lower(),v.lower())
            if k == "geography" and v in LAND:
                result.append(("biome", v))
                v = "biome"
            if v not in ENUMS[k].split():
                raise ValueError(f"{k} expects one of {ENUMS[k]}")
        elif k in ("output","regenerate"):
            choices = ["png","jpg","svg","html","repo"] if k == "output" else ["geography","stocking"]
            if not isinstance(v,list) or not all(isinstance(s,str) for s in v):
                raise ValueError(f"{k} must be an array of strings")
            v = list(dict.fromkeys(ALIASES.get(k,{}).get(s.lower(),s.lower()) for s in v))
            if set(v)-set(choices) or (not v and k == "output"):
                raise ValueError(f"Invalid {k}, choose from "+", ".join(choices))
        elif k in ("width","height","hex_px"):
            lo, hi = (64,300) if k == "hex_px" else (1,99)
            if type(v) is not int or not lo <= v <= hi:
                raise ValueError(f"{k} must be an integer from {lo} to {hi}")
        elif k in ("water","strength"):
            if type(v) not in (int,float) or not 0 <= v <= 1:
                raise ValueError(f"{k} must be between 0 and 1")
        elif k in ("dry_run","invert"):
            if type(v) is not bool:
                raise ValueError(f"{k} requires true or false")
        elif k == "changes":
            if not isinstance(v,list) or not all(isinstance(op,dict) for op in v):
                raise ValueError("changes must be an array of objects")
        elif not isinstance(v,str) or not v.strip() or "\x00" in v:
            raise ValueError(f"{k} requires nonempty text")
        elif k in ("seed","stocking_seed") and len(v.encode()) > 128:
            raise ValueError("Seed exceeds 128 bytes")
        elif k in ("name","copy_as") and (len(v)>64 or not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*",v)):
            raise ValueError("Use a short lowercase kebab-case name")
        if k=="stocking_grammar" and v.lower() in {"classic","wilderness"}:
            v=v.lower()
        result.append((k,v))
    return unique(result)


def prepare(raw):
    if not isinstance(raw,dict):
        raise ValueError("Expected a JSON object")
    r = normalize_pairs(raw.items())
    if r.get("view") == "fog-of-war":
        raise ValueError("unsupported_view: fog-of-war is reserved")
    if "reference_image" in r:
        r.setdefault("geography","reference")
        if r["geography"] != "reference":
            raise ValueError("reference_image requires geography=reference")
    if "biome" in r:
        r.setdefault("geography","biome")
        if r["geography"] != "biome":
            raise ValueError("biome requires geography=biome")
    edit = r.get("action","generate") == "edit"
    if edit != ("source" in r):
        raise ValueError("Use edit source=PROJECT for a native project. For a new map omit source.")
    if not edit and r.get("regenerate"):
        raise ValueError("regenerate is only available for edit")
    if edit and "name" in r:
        raise ValueError("An existing project cannot be renamed with edit")
    if "copy_as" in r:
        if not edit or set(r)-{"action","source","copy_as","symbols","palette","glyph_variants","hex_px","destination","dry_run","output"}:
            raise ValueError("copy_as requires an edit with only presentation and destination options")
        if r.setdefault("output",["repo"]) != ["repo"]:
            raise ValueError("Use output=repo for copy_as")
    return r


def _grammar(doc, cfg, r, new):
    import stocking
    mode = cfg["stocking_grammar"]
    if cfg["stocking"]=="none":
        if "stocking_grammar" in r:
            raise ValueError("stocking_grammar requires stocking=bx")
        cfg["stocking_grammar"]=mode="classic"
    changing = new or "stocking" in r.get("regenerate",[])
    if not changing and "stocking_grammar" in r:
        raise ValueError("Specifying a grammar requires regenerate=stocking")
    if mode=="classic":
        if not changing and "grammar" in doc:
            raise ValueError("Unexpected grammar snapshot")
        doc.pop("grammar",None)
        return None
    if doc["schema"]==1:
        raise ValueError("Use copy_as to upgrade before enabling compositional stocking")
    if "stocking_grammar" in r:
        doc["grammar"]=stocking.load_grammar(mode)
        cfg["stocking_grammar"]="wilderness" if mode=="wilderness" else "custom"
    if "grammar" not in doc:
        raise ValueError("Missing grammar snapshot")
    return stocking.compile_grammar(doc["grammar"])


def request(raw):
    import geography
    import stocking
    import project
    import render
    r = prepare(raw)
    copy = "copy_as" in r
    if "symbols" in r:
        if r["symbols"].lower()=="bx1981":
            r["legacy_alias"]=True
        r["symbols"]=render.canonical_name(r["symbols"])
    src = None
    settings = {}
    regen = r.get("regenerate",[])
    if "source" in r:
        src = Path(r["source"])
        if src.is_file() and src.name == "map.json":
            src = src.parent
        if not (src / "map.json").is_file():
            raise ValueError("Native project with map.json required. Use reference_image for inspiration.")
        project.check_source(src)
        doc = read_json(src/"map.json")
        edits = read_json(src/"edits.json")
        if type(doc.get("schema")) is not int or doc["schema"] not in (1,2) or doc.get("created_with") is None:
            raise ValueError("Unsupported map schema")
        settings = normalize_pairs(doc["settings"].items())
        if not {"seed","width","height","orientation","symbols","stocking"} <= settings.keys():
            raise ValueError("Project is missing required settings")
        normalize_pairs([("name",doc["name"])])
        settings["symbols"]=render.canonical_name(settings["symbols"])
        if settings["symbols"] not in (*render.bundled_names(),"custom"):
            raise ValueError("Invalid stored symbol identifier")
        if settings.get("stocking_grammar","classic") not in {"classic","custom","wilderness"}:
            raise ValueError("Invalid stored grammar identifier")
        if doc["schema"]==1 and ("glyph_variants" in settings or settings["symbols"] not in ("bw1981","custom") or
                "grammar" in doc or "stocking_grammar" in settings):
            raise ValueError("Incompatible schema 1 settings")
        if "symbols" in r and (r["symbols"] != settings["symbols"] or r["symbols"]=="custom"):
            if not copy and (r.get("changes") or regen or "repo" in r.get("output",["repo"] if r.get("view")!="player" else ["png"])):
                raise ValueError("Use copy_as or a loose export to change symbol packs")
            r.setdefault("palette","auto")
            r.setdefault("glyph_variants","auto")
        for k in ("width","height","orientation"):
            if k in r and r[k] != settings[k]:
                raise ValueError(f"Changing {k} requires a new project")
        for key in ("seed","water","relief","climate","geography","biome","strength","fit","invert","reference_image"):
            if key in r and r[key] != settings.get(key) and "geography" not in regen:
                raise ValueError(f"Changing {key} requires regenerate=geography")
        for key in ("stocking","stocking_seed"):
            if key in r and r[key] != settings.get(key) and "stocking" not in regen:
                raise ValueError(f"Changing {key} requires regenerate=stocking")
    else:
        doc = {"schema":2, "created_with":VERSION, "base":{}}
        edits = {k:{} for k in ("hexes","sites","lines","stock")}
    cfg = DEFAULTS | settings | {k:v for k,v in r.items() if k in DEFAULTS or k in ("seed","stocking_seed","biome")}
    cfg.setdefault("seed",secrets.token_hex(8))
    compiled=_grammar(doc,cfg,r,src is None)
    if copy:
        doc["name"]=r["copy_as"]
        doc["schema"]=2
    if src is None:
        doc["name"] = r.get("name", "wilds-"+hashlib.sha256(cfg["seed"].encode()).hexdigest()[:8])
    if cfg["geography"] != "biome":
        cfg.pop("biome",None)
    elif "biome" not in cfg:
        raise ValueError("Specify biome=forest or another terrain")
    if cfg["geography"] != "reference" and set(r)&{"strength","fit","invert"}:
        raise ValueError("strength, fit and invert require reference geography")
    if cfg["geography"] == "reference":
        if "reference_image" in r:
            doc["field"] = geography.reference_field(Path(r["reference_image"]),cfg)
        elif "field" not in doc:
            raise ValueError("Missing reference_image")
        elif "fit" in r and r["fit"] != settings["fit"]:
            raise ValueError("Resupply reference_image to change fit")
    else:
        doc.pop("field",None)
    if src and "geography" in regen and cfg["stocking"] == "bx" and "stocking" not in regen:
        raise ValueError("To redraw a stocked world specify regenerate=geography,stocking")
    if not src or "geography" in regen:
        hexes, lines = geography.generate(cfg,doc.get("field"))
        doc["base"].update(hexes=hexes,lines=lines)
    if not src or "stocking" in regen:
        terrain = project.merge_hexes(doc["base"]["hexes"],edits["hexes"])
        stock,sites = stocking.generate(cfg,terrain,compiled)
        if src:
            project.preserve_stock(src, doc["base"], edits, stock, sites)
        doc["base"].update(stock=stock,sites=sites)
    world = project.combine(doc["base"],edits)
    if r.get("changes"):
        project.apply_changes(world,edits,r["changes"],cfg)
    project.validate_world(world,cfg)
    if src is None or regen or copy:
        doc["settings"] = {k:v for k,v in cfg.items() if k != "view"}
        if src and not copy:
            doc["settings"]["hex_px"]=settings.get("hex_px",cfg["hex_px"])
            doc["settings"]["palette"]=settings.get("palette","auto")
            if "glyph_variants" in settings and doc["schema"] == 2:
                doc["settings"]["glyph_variants"] = settings["glyph_variants"]
            else:
                doc["settings"].pop("glyph_variants", None)
        if cfg["symbols"] not in render.bundled_names():
            doc["settings"]["symbols"]="custom"
        if doc["schema"]==1:
            doc["settings"].pop("stocking_grammar",None)
            doc["settings"]["palette"]="greyscale"
            if cfg["symbols"]=="bw1981":
                doc["settings"]["symbols"]="bx1981"
        if not copy:
            doc["generated_with"]=VERSION
    return project.export(doc,edits,world,cfg,r,src,VERSION)


if __name__ == "__main__":
    if sys.argv[1:] in (["-h"],["--help"]):
        print(HELP)
    elif sys.argv[1:] == ["--version"]:
        print(VERSION)
    else:
        try:
            if sys.argv[1:] == ["--list-symbols"]:
                import render
                result = {"version":VERSION, "packs":render.inventory()}
            else:
                result = request(cli(sys.argv[1:]))
            print(json.dumps(result, ensure_ascii=True, allow_nan=False))
        except (ValueError, OSError, RuntimeError, KeyError, ImportError, TypeError, AttributeError, IndexError, OverflowError) as exc:
            if isinstance(exc, KeyError):
                message = "Missing or invalid field: "+str(exc)
            elif isinstance(exc, OSError):
                message = exc.strerror or "File access failed"
            else:
                message = str(exc)
            print(json.dumps({"error":message}),file=sys.stderr)
            sys.exit(2)
