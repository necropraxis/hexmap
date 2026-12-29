"""Keep immutable generation results separate from authored overlays and exports."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from grid import addresses, dimensions, neighbors
import render

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "assets/templates"
DISCIPLINE = "f8203de1d21ed434daceab4ec506b77be0969e86cee914439f5ad63bc2330efb"
TERRAIN = set("sea lake plains hills mountains forest marsh desert tundra jungle badlands volcano".split())
HEX_FIELDS = {"terrain","cover","label","public","landmark","visible_from","note"}
SITE_FIELDS = {"at","type","access","known","priority","label","note","visible_from"}
LINE_FIELDS = {"type","path","label","known","note"}


def check_source(src):
    for name in ("map.json","edits.json","key.md","play.md","exports","symbols"):
        if (src/name).is_symlink():
            raise ValueError(f"Symlink not allowed for {name}")
    for name in ("map.json","edits.json","key.md","play.md"):
        if not (src/name).is_file():
            raise ValueError(f"Project missing {name}")


def merge_hexes(base, changes):
    if changes.keys() - base.keys():
        raise ValueError("Unknown address in hex edits")
    return {a:cell | changes.get(a,{}) for a,cell in base.items()}


def combine(base, edits):
    names = {"hexes","sites","lines","stock"}
    if set(base) != names or set(edits) != names:
        raise ValueError("Expected hexes, sites, lines and stock in both data layers")
    world = {"hexes":merge_hexes(base["hexes"],edits["hexes"])}
    for key in ("sites","lines","stock"):
        world[key] = {k:v for k,v in (base[key] | edits[key]).items() if v is not None}
    return world


def key_entries(text):
    """One level-two heading per address. Everything else remains free prose."""
    matches = list(re.finditer(r"^##[ \t]+([0-9]{4})(?=\s|$)", text, re.M))
    result = {}
    for i, match in enumerate(matches):
        end = matches[i+1].start() if i+1 < len(matches) else len(text)
        if match[1] in result:
            raise ValueError("Repeated key heading: "+match[1])
        result[match[1]] = text[match.end():end].strip()
    return result


def preserve_stock(src, base, edits, stock, sites):
    keep = set(edits["hexes"]) | set(edits["stock"])
    keep.update(key_entries((src/"key.md").read_text(encoding="utf-8")))
    keep.update(re.findall(r"(?<!\d)\d{4}(?!\d)",(src/"play.md").read_text(encoding="utf-8")))
    for sid, item in edits["sites"].items():
        if item:
            keep.add(item["at"])
        if sid in base["sites"]:
            keep.add(base["sites"][sid]["at"])
    for sid,item in list(sites.items()):
        if item["at"] in keep:
            del sites[sid]
    for a in keep:
        stock.pop(a,None)
        if a in base["stock"]:
            stock[a] = base["stock"][a]
    for sid, item in base["sites"].items():
        if item["at"] in keep:
            sites[sid] = item


def apply_changes(world,edits,changes,cfg):
    """Stage each command in memory. Validate the whole result before writing."""
    for command in changes:
        fields = dict(command)
        op = fields.pop("op",None)
        if op == "set-hex":
            where = fields.pop("at")
            if isinstance(where,str):
                where = [where]
            if not isinstance(where,list) or not where or not fields or fields.keys()-HEX_FIELDS:
                raise ValueError("set-hex requires at and one or more supported fields")
            if "terrain" in fields:
                fields.setdefault("cover",None)
            for a in where:
                if a not in world["hexes"]:
                    raise ValueError(f"Invalid edit address {a}")
                edits["hexes"].setdefault(a,{}).update(fields)
                world["hexes"][a].update(fields)
        elif op == "set-stock":
            a = fields.pop("at")
            if a not in world["hexes"] or fields.keys()-{"result","detail","special","treasure"}:
                raise ValueError("Invalid set-stock")
            value = world["stock"].get(a,{"result":"empty","treasure":False}) | fields
            world["stock"][a] = edits["stock"][a] = value
        elif op in ("add-site","set-site","remove-site","add-line","set-line","remove-line"):
            verb,kind = op.split("-")
            group = kind+"s"
            key = fields.pop("id")
            if verb == "add":
                if key in world[group] or key.startswith(("bx-","river-")):
                    raise ValueError("Duplicate or reserved id")
                item = {"access":"obvious","known":False} if kind=="site" else {"known":False}
                if not {"type","at" if kind=="site" else "path"} <= fields.keys():
                    raise ValueError(f"Incomplete {op}")
            elif key not in world[group]:
                raise ValueError(f"Unknown {kind} id")
            else:
                item = world[group][key]
            if verb == "remove":
                if fields:
                    raise ValueError(f"Unexpected fields in {op}")
                del world[group][key]
                edits[group][key] = None
            else:
                world[group][key] = edits[group][key] = item | fields
        else:
            raise ValueError("Unsupported edit operation")


def check_fields(item,fields):
    if item.keys()-fields:
        raise ValueError("Unexpected field in map record")
    for k in ("known","public","treasure"):
        if k in item and type(item[k]) is not bool:
            raise ValueError(f"{k} must be a boolean")
    for k in ("label","landmark","note","detail","type","special"):
        if k in item and (not isinstance(item[k],str) or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]",item[k])):
            raise ValueError(f"Invalid {k} text")


def validate_world(world,cfg):
    cells = world["hexes"]
    if set(cells) != set(addresses(cfg)):
        raise ValueError("Cell addresses do not match the grid")
    for addr, cell in cells.items():
        check_fields(cell, HEX_FIELDS)
        if cell["terrain"] not in TERRAIN or cell.get("cover") not in (None,"forest","jungle"):
            raise ValueError(f"Invalid terrain or cover at {addr}")
    for key in (*world["sites"],*world["lines"]):
        if not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*",key):
            raise ValueError("Site and line ids must use lowercase kebab-case")
    for key,site in world["sites"].items():
        check_fields(site,SITE_FIELDS)
        if (site["at"] not in cells or site["access"] not in ("hidden","obvious")
                or not re.fullmatch("[a-z][a-z0-9-]*",site["type"])
                or type(site.get("priority",0)) is not int):
            raise ValueError(f"Invalid site {key}")
    for item in (*cells.values(),*world["sites"].values()):
        if "visible_from" in item and (not isinstance(item["visible_from"],list)
                                       or set(item["visible_from"])-cells.keys()):
            raise ValueError("visible_from must list addresses on the map")
    for key,line in world["lines"].items():
        check_fields(line,LINE_FIELDS)
        path = line["path"]
        if (line["type"] not in ("river","road","trail") or not isinstance(path,list)
                or len(path)<2 or any(a not in cells for a in path)
                or any(b not in neighbors(a,cfg) for a,b in zip(path,path[1:]))):
            raise ValueError(f"Invalid route {key}. Use consecutive adjacent hexes.")
    for addr,record in world["stock"].items():
        check_fields(record,{"result","detail","special","treasure"})
        if addr not in cells or record["result"] not in ("empty","lair","hazard","special"):
            raise ValueError("Invalid stocking record")


def public_world(world):
    cells,sites,lines = {},{},{}
    for a,item in world["hexes"].items():
        cells[a] = {k:item[k] for k in ("terrain","cover") if k in item}
        if item.get("public"):
            cells[a].update({k:item[k] for k in ("label","landmark") if k in item})
    for key,s in sorted(world["sites"].items()):
        if s.get("known"):
            sites[key] = {k:s[k] for k in ("at","type","label","priority") if k in s}
    for key,line in sorted(world["lines"].items()):
        if line.get("known",line["type"]=="river"):
            lines[key] = {k:line[k] for k in ("type","path","label") if k in line}
    return {"hexes":cells,"sites":sites,"lines":lines,"stock":{}}


def inspection(world, keys):
    data = {}
    for a,cell in world["hexes"].items():
        parts = [cell["terrain"].capitalize()]
        if cell.get("cover"):
            parts[0] += " / "+cell["cover"]
        parts += [cell[k] for k in ("label","landmark","note") if cell.get(k)]
        data[a] = parts
    for a,cell in world["hexes"].items():
        if cell.get("landmark"):
            for origin in cell.get("visible_from",[]):
                data[origin].append("In sight at "+a+": "+cell["landmark"])
    for _,s in sorted(world["sites"].items()):
        for origin in s.get("visible_from",[]):
            data[origin].append("In sight at "+s["at"]+": "+(s.get("label") or s["type"]))
        line = s["type"].capitalize()
        if s.get("label"):
            line += " - "+s["label"]
        if "access" in s:
            line += " ("+s["access"]+(", known" if s.get("known") else "")+")"
        data[s["at"]].append(line)
        if s.get("note"):
            data[s["at"]].append(s["note"])
    for _,line in sorted(world["lines"].items()):
        for a in line["path"]:
            name = line.get("label") or line["type"].capitalize()
            if name not in data[a]:
                data[a].append(name)
    for a,record in world["stock"].items():
        data[a].append(record.get("special",record["result"]).capitalize()
                       + (" (treasure)" if record.get("treasure") else ""))
        if record.get("detail"):
            data[a].append(record["detail"])
    for a,text in keys.items():
        if a not in data:
            raise ValueError(f"Key refers to missing hex {a}")
        if text:
            data[a].append("\n"+text)
    return {a:"\n".join(parts) for a,parts in data.items()}


def viewer(cfg,views,name=None):
    obj = {"views":views,"width":cfg["width"],"height":cfg["height"]}
    if name:
        obj["name"] = name
    # Keep even closing script tags inside the JSON string.
    payload = json.dumps(obj,separators=(",",":"),ensure_ascii=True).replace("<",r"\u003c")
    template = (TEMPLATES/"viewer.html").read_text(encoding="utf-8")
    if template.count("__HEXMAP_JSON__") != 1:
        raise ValueError("Invalid viewer template")
    return template.replace("__HEXMAP_JSON__",payload).encode()


def as_bytes(data):
    return (json.dumps(data,sort_keys=True,ensure_ascii=True,indent=2,allow_nan=False)+"\n").encode()


def bundle(target):
    """Copy only release resources. Never include a project, checkout or input."""
    required = ["SKILL.md","LICENSE","NOTICE","requirements.txt","agents/openai.yaml"]
    required.extend(["ARCHITECTURE.md","assets/icon.svg","assets/stocking/wilderness.json",
                     "assets/templates/viewer.html"])
    for folder,names in (
        ("scripts","hexmap.py grid.py geography.py grammar.py project.py render.py stocking.py"),
        ("tests","test_hexmap.py test_geography.py test_game.py test_symbols.py test_migration.py test_grammar.py"),
        ("references","contract.md geography.md grammar.md map-format.md pack.schema.json glyph-vectors.json stocking.md symbols.md wilderness-play.md"),
        ("assets/templates","AGENTS.md CODE_DISCIPLINE.md README.md")):
        required.extend(Path(folder)/name for name in names.split())
    for name in render.bundled_names():
        render.resolve_pack(name)
        required.append(Path("assets/packs") / (name + ".zip"))
    for relative in required:
        source = ROOT/relative
        if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
            raise ValueError("Invalid bundled file")
        dest = target/relative
        dest.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(source,dest)


def new_project(path,doc,edits,pack,source=None):
    path.mkdir()
    (path/"map.json").write_bytes(as_bytes(doc))
    if source:
        for filename in ("key.md","play.md","edits.json"):
            shutil.copyfile(source/filename,path/filename)
    else:
        (path/"edits.json").write_bytes(as_bytes(edits))
        (path/"key.md").write_text("# Wilderness key\n",encoding="utf-8")
        (path/"play.md").write_text("# Play log\n",encoding="utf-8")
    for file in ("README.md","CODE_DISCIPLINE.md","AGENTS.md"):
        template=TEMPLATES/file
        if source and (source/file).is_file() and not (source/file).is_symlink():
            template=source/file
        shutil.copyfile(template,path/file)
    bundle(path/"skills"/"hexmap")
    if pack["name"]=="custom":
        render.copy_pack(pack,path/"symbols")
    check_source(path)


def save_edit(src,stage,doc,edits,files,regen,changes):
    """Swap staged outputs and changed data only. Preserve all other paths."""
    if regen:
        files["map.json"] = as_bytes(doc)
    if changes:
        files["edits.json"] = as_bytes(edits)
    for i,(filename,content) in enumerate(files.items()):
        dest = src/filename
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            raise ValueError(f"Unsafe output path {filename}")
        (stage/f"next-{i}").write_bytes(content)
    saved = []
    try:
        for i,name in enumerate(files):
            dest = src/name
            dest.parent.mkdir(exist_ok=True)
            old = stage/f"old-{i}"
            if dest.exists():
                dest.replace(old)
            saved.append((dest,old))
            (stage/f"next-{i}").replace(dest)
    except OSError:
        for dest,old in reversed(saved):
            if old.exists():
                old.replace(dest)
            else:
                dest.unlink(missing_ok=True)
        raise


def export(doc,edits,world,cfg,r,src,version):
    name = doc["name"]
    copying = "copy_as" in r
    out = Path(r.get("destination",src.resolve().parent if copying else "."))
    view = cfg["view"]
    formats = r.get("output",["png"] if view=="player" else ["png","repo"])
    update = bool(src and (r.get("changes") or r.get("regenerate")))
    private = "repo" in formats or update
    if private and hashlib.sha256((TEMPLATES/"CODE_DISCIPLINE.md").read_bytes()).hexdigest()!=DISCIPLINE:
        raise ValueError("CODE_DISCIPLINE.md failed verification")
    selection=cfg["symbols"]
    if src and selection=="custom" and "symbols" not in r:
        selection=src/"symbols"
    pack=render.resolve_pack(selection)
    palette=pack["native"] if cfg["palette"]=="auto" else cfg["palette"]
    if copying:
        if (out/name).resolve().is_relative_to(src.resolve()):
            raise ValueError("Copy destination must be outside the source project")
        if (out/name).exists() or (out/name).is_symlink():
            raise ValueError("Copy destination exists")
    if private and not src and "name" not in r:
        i = 1
        while (out/name).exists() or (out/name).is_symlink():
            i += 1
            name = doc["name"]+"-"+str(i)
        doc["name"] = name
    if private and not src and ((out/name).exists() or (out/name).is_symlink()):
        raise ValueError("Project name exists. Choose another name or edit the existing project.")
    if src and not copying and r.get("destination") and "repo" in formats and out.resolve()!=src.parent.resolve():
        raise ValueError("Edit refreshes the existing project. Set destination only for loose files.")
    width,height = dimensions(cfg)
    if (private or set(formats)&{"png","jpg"}) and width*height>85_000_000:
        raise ValueError("Raster exceeds 85 megapixels. Lower hex_px or export SVG/HTML.")
    result = {"action":"edit" if src else "generate","version":version,
              "hexes":len(world["hexes"]),"pixels":[width,height],"artifacts":[],"warnings":[]}
    if r.get("legacy_alias"):
        result["warnings"].append("bx1981 is deprecated. Use bw1981.")
    if view=="referee" or private:
        result.update(**pack["counts"],glyph_variants=cfg["glyph_variants"],
                      seed=cfg["seed"],schema=doc["schema"],symbols=pack["name"],palette=palette,
                      stocking=cfg["stocking"],stocking_grammar=cfg["stocking_grammar"])
    if copying:
        known={"map.json","edits.json","key.md","play.md","exports","skills","symbols",
               "README.md","AGENTS.md","CODE_DISCIPLINE.md"}
        skipped=sorted(p.name for p in src.iterdir() if p.name not in known)
        if skipped:
            result["warnings"].append("Omitted from copy: "+", ".join(skipped))
        if (src/"symbols").exists() and "symbols" in r:
            result["warnings"].append("The copy uses replacement artwork. Original symbols remain in the source.")
    if private:
        result["warnings"].append("Private project contains referee information. Share only separate player exports.")
    if (private or view=="referee") and any(
            world["hexes"][s["at"]]["terrain"] in ("sea","lake") for s in world["sites"].values()):
        result["warnings"].append("Some sites now lie on water. Review islands and crossings.")
    if (out.resolve().is_relative_to(ROOT) and set(formats)-{"repo"}) or (
            private and (not src or copying) and (out/name).resolve().is_relative_to(ROOT)):
        raise ValueError("Choose an output directory outside the installed skill")
    if src and private and src.resolve().is_relative_to(ROOT):
        raise ValueError("A project cannot be edited inside the installed skill")
    parent = out
    while not parent.exists() and not parent.is_symlink() and parent != parent.parent:
        parent = parent.parent
    if not parent.is_dir():
        raise ValueError("Destination must be a directory")
    need_html = private or "html" in formats
    need_ref = private or view=="referee"
    keys = {}
    if src and need_html and need_ref:
        keys = key_entries((src/"key.md").read_text(encoding="utf-8"))
        if keys.keys()-world["hexes"].keys():
            raise ValueError("Key refers to a missing hex")
    if r.get("dry_run"):
        return result | {"dry_run":True,"output":formats,"view":view}
    views = {}
    if need_ref:
        ref = render.svg(cfg | {"view":"referee"}, world,pack)
        if need_html:
            views["referee"] = {"svg":ref,"info":inspection(world,keys)}
    if view=="player" or need_html:
        public = public_world(world)
        player = render.svg(cfg | {"view":"player"},public,pack)
        if need_html:
            views["player"] = {"svg":player,"info":inspection(public,{})}
    chosen = ref if view=="referee" else player
    files = {}
    if private:
        files = {"exports/referee.svg":ref.encode(),"exports/referee.png":render.raster(ref,"png",palette),
                 "exports/referee.html":viewer(cfg,views,name),
                 "exports/player.svg":player.encode(),
                 "exports/player.html":viewer(cfg,{"player":views["player"]}),
                 "exports/build.json":as_bytes({**pack["counts"],"glyph_variants":cfg["glyph_variants"],
                                               "rendered_with":version,"symbols":pack["name"],"palette":palette,"pixels":[width,height],
                                               "hex_px":cfg["hex_px"]})}
    standalone = {}
    for fmt in formats:
        if fmt=="repo":
            continue
        filename = f"{name}-{view}.{fmt}" if view=="referee" else "player-map."+fmt
        inside = "exports/"+view+"."+fmt
        if inside in files:
            content = files[inside]
        elif fmt=="html":
            content = viewer(cfg,views,name if view=="referee" else None)
        elif fmt=="svg":
            content = chosen.encode()
        else:
            content = render.raster(chosen,fmt,palette)
        if (out/filename).exists() or (out/filename).is_symlink():
            stem = Path(filename).stem
            i = 2
            while (out/f"{stem}-{i}.{fmt}").exists() or (out/f"{stem}-{i}.{fmt}").is_symlink():
                i += 1
            filename = f"{stem}-{i}.{fmt}"
        standalone[filename] = content
    if standalone or not src or copying:
        out.mkdir(exist_ok=True,parents=True)
    if private:
        update_source=bool(src and not copying)
        folder = src if update_source else out/name
        with tempfile.TemporaryDirectory(dir=src if update_source else out) as tmp:
            stage = Path(tmp)
            if update_source:
                save_edit(src,stage,doc,edits,files,r.get("regenerate"),r.get("changes"))
            else:
                temp = stage/"project"
                new_project(temp,doc,edits,pack,src)
                (temp/"exports").mkdir()
                for filename,content in files.items():
                    (temp/filename).write_bytes(content)
                if folder.exists() or folder.is_symlink():
                    raise ValueError("Destination already exists")
                temp.rename(folder)
        result["artifacts"].append({"path":folder.name or ".","format":"repo","audience":"private"})
    for filename,content in standalone.items():
        with (out/filename).open("xb") as f:
            f.write(content)
        result["artifacts"].append({"path":filename,"format":filename.rsplit(".",1)[1],
                                    "audience":"private" if view=="referee" else "player"})
    return result
