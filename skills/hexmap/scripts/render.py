"""Render an audience-filtered world as standalone SVG or a bitmap."""

import base64
import hashlib
from collections import deque
import stat
import zipfile
import zlib
import io
import json
import math
import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from PIL import Image, ImageColor, ImageChops

from grid import center, dimensions, neighbors

ASSETS = Path(__file__).resolve().parents[1] / "assets"
BASES = ("bw1981", "color1991", "liguo1072")
PACK_ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
DRAWING = re.compile(r"[A-Za-z0-9_-]+\.(svg|png)")
NOTICES = ("license.txt", "provenance.txt")
TEXT_LIMIT = 64 * 1024
ART_LIMIT = 4 * 1024 * 1024
ARCHIVE_LIMIT = 16 * 1024 * 1024
EXPANDED_LIMIT = 32 * 1024 * 1024
EXTRA = ("capital","lighthouse","sacred-tree","red-tower","waterfall")
TERRAINS = set("sea lake plains hills mountains forest marsh desert tundra jungle badlands volcano".split())
HEX = re.compile(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?")
DEFAULT_STYLE = dict(paper="#ffffff",ink="#262626",grid="#a8a8a8",grid_opacity=1,
                     grid_width=.007,coast="#222",coast_width=.021,river="#585858",
                     river_width=.025,road="#242424",road_width=.032,trail="#333",
                     trail_width=.014,frame=False,fills={"sea":"#ededed","lake":"#ededed"})
BUILT = "city stronghold town village tower ruins shrine inn outpost bridge".split()
WATER = {"sea", "lake"}

# Narrow tabular numerals. The address stays identical without installed fonts.
DIGITS = (
    "M3.5 0Q7 0 7 7T3.5 14 0 7 3.5 0Z",
    "M0 3L4 0V14M0 14H7",
    "M0 3Q1 0 3.5 0T7 3.5Q7 6 4 9L0 14H7",
    "M0 0H7L2 6Q7 5 7 10Q7 14 3.5 14Q1 14 0 12",
    "M5.5 14V0L0 9.5H7",
    "M7 0H1L.5 6Q7 4 7 10Q7 14 3.5 14Q1 14 0 12",
    "M6 0Q0 2 0 10Q0 14 3.5 14T7 10 3.5 6Q1 6 0 9",
    "M0 0H7L2 14",
    "M3.5 6Q7 6 7 3T3.5 0 0 3 3.5 6 7 10 3.5 14 0 10 3.5 6Z",
    "M1 14Q7 12 7 4Q7 0 3.5 0T0 4 3.5 8Q6 8 7 5",
)


def bundled_names():
    """Check the inventory without opening unrelated archives."""
    folder = ASSETS / "packs"
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Missing or linked bundled pack directory")
    names = set()
    for path in folder.iterdir():
        if path.suffix.lower() != ".zip":
            continue
        name = path.stem
        if (path.is_symlink() or not path.is_file() or path.suffix != ".zip"
                or not PACK_ID.fullmatch(name) or name in {"bx1981", "custom"} or name in names):
            raise ValueError(f"Invalid or duplicate bundled pack: {path.name}")
        names.add(name)
    missing = set(BASES) - names
    if missing:
        raise ValueError("Missing bundled packs: " + ", ".join(sorted(missing)))
    return tuple(sorted(names))


def canonical_name(name):
    lower = name.lower()
    if lower == "bx1981":
        return "bw1981"
    return lower if lower in bundled_names() else name


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate pack key: {key}")
        result[key] = value
    return result


def _manifest(data):
    doc = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    if not isinstance(doc,dict) or not isinstance(doc.get("symbols"),dict):
        raise ValueError("Expected a symbols object in pack.json")
    schema = doc.get("schema",1)
    if type(schema) is not int or schema not in (1,2,3):
        raise ValueError("Unsupported symbol manifest schema")
    if schema >= 2:
        if doc.keys() - {"name","author","license","schema","style","base","symbols"}:
            raise ValueError("Unknown symbol manifest property")
        for key in ("name","author","license"):
            if key in doc and not isinstance(doc[key],str):
                raise ValueError(f"Invalid {key} in symbol manifest")
    elif "style" in doc or "base" in doc:
        raise ValueError("Style and base require manifest schema 2 or 3")
    return doc


def _read_file(path, limit):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError(f"Missing, linked or oversized file: {path.name}")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"Oversized file: {path.name}")
    return data


def _archive(path):
    """Read one flat, named pack. Never use a member name as a filesystem path."""
    data = _read_file(path, ARCHIVE_LIMIT)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if not 1 <= len(entries) <= 256:
            raise ValueError("Expected 1 to 256 ZIP members")
        folder = None
        files = {}
        seen = set()
        remaining = EXPANDED_LIMIT
        for info in entries:
            raw = info.orig_filename
            root, slash, item = raw.partition("/")
            if (not slash or not PACK_ID.fullmatch(root) or raw != info.filename
                    or (folder is not None and folder != root)):
                raise ValueError(f"Expected one flat pack directory: {raw!r}")
            folder = root
            if item.casefold() in seen:
                raise ValueError(f"Duplicate ZIP member: {raw}")
            seen.add(item.casefold())
            if info.flag_bits & 1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError(f"Encrypted or unsupported compression: {raw}")
            mode = stat.S_IFMT(info.external_attr >> 16)
            if not item:
                if mode not in (0, stat.S_IFDIR) or info.file_size:
                    raise ValueError(f"Invalid pack directory: {raw}")
            elif mode not in (0, stat.S_IFREG) or info.external_attr & 0x18:
                raise ValueError(f"Expected a regular file: {raw}")
            elif item != "pack.json" and item not in NOTICES and not DRAWING.fullmatch(item):
                raise ValueError(f"Invalid pack member: {raw}")
            limit = ART_LIMIT if DRAWING.fullmatch(item) else TEXT_LIMIT
            limit = min(limit, remaining)
            if info.file_size > limit:
                raise ValueError(f"Pack size limit exceeded at {raw}")
            with archive.open(info) as stream:
                content = stream.read(limit + 1)
            if len(content) > limit or len(content) != info.file_size:
                raise ValueError(f"Invalid size for {raw}")
            remaining -= len(content)
            if item:
                files[item] = content
    if "pack.json" not in files:
        raise ValueError("Missing pack.json")
    doc = _manifest(files.pop("pack.json"))
    if doc.get("name") != folder:
        raise ValueError("Pack name must match the archive's internal directory")
    return doc, files


def _family_files(key, value, schema):
    """Return ordinary and rare filenames in manifest order, plus the rare denominator."""
    if value is None and key in TERRAINS and schema >= 2:
        return [], [], 256
    if isinstance(value, str):
        ordinary, rare, denominator = [value], [], 256
    else:
        if schema != 3 or not isinstance(value, dict) or "primary" not in value:
            raise ValueError(f"Expected a filename or schema 3 family for {key}")
        if value.keys() - {"primary", "variants", "rare", "rare_one_in"}:
            raise ValueError(f"Unknown family property for {key}")
        if not ({"variants", "rare"} & value.keys()):
            raise ValueError(f"Use a single filename for {key}")
        for field in ("variants", "rare"):
            if field in value and (not isinstance(value[field], list) or not value[field]):
                raise ValueError(f"Expected nonempty {field} array for {key}")
        ordinary = [value["primary"], *value.get("variants", [])]
        rare = value.get("rare", [])
        denominator = value.get("rare_one_in", 256)
        if (type(denominator) is not int or denominator < 64
                or ("rare_one_in" in value and not rare)):
            raise ValueError(f"rare_one_in requires rare drawings and an integer >= 64 for {key}")
    seen = set()
    for name in ordinary + rare:
        if not isinstance(name, str) or len(name) > 255 or not DRAWING.fullmatch(name):
            raise ValueError(f"Invalid local drawing filename for {key}")
        if name.casefold() in seen:
            raise ValueError(f"Duplicate drawing in {key}: {name}")
        seen.add(name.casefold())
    return ordinary, rare, denominator


def _source(path):
    """Normalize unpacked and archived sources to the same validated records."""
    if path.is_symlink():
        raise ValueError("Linked symbol packs are unsupported")
    if path.is_dir():
        raw = _read_file(path / "pack.json", TEXT_LIMIT)
        doc = _manifest(raw)
        files = {}
        for name in NOTICES:
            item = path / name
            if item.exists() or item.is_symlink():
                files[name] = _read_file(item, TEXT_LIMIT)
    elif path.suffix.lower() == ".zip":
        doc, files = _archive(path)
    else:
        raise ValueError("Expected a local symbol directory or a single pack ZIP")
    notices = {}
    for name in NOTICES:
        if name in files:
            text = files.pop(name)
            if "\x00" in text.decode("utf-8"):
                raise ValueError(f"Invalid text in {name}")
            notices[name] = text
    schema = doc.get("schema", 1)
    families = {}
    referenced = {}
    directory = path.is_dir()
    if directory:
        remaining = EXPANDED_LIMIT - len(raw) - sum(map(len, notices.values()))
    for key, value in doc["symbols"].items():
        if key not in TERRAINS and key not in BUILT and (key not in EXTRA or schema < 2):
            raise ValueError(f"Unknown symbol: {key}")
        ordinary, rare, denominator = _family_files(key, value, schema)
        for name in ordinary + rare:
            if referenced.setdefault(name.casefold(), name) != name:
                raise ValueError(f"Case collision: {name}")
            if len(referenced) + len(notices) + 1 > 256:
                raise ValueError("Too many pack members")
            if name not in files:
                if not directory:
                    raise ValueError(f"Missing symbol file: {name}")
                files[name] = _read_file(path / name, min(remaining, ART_LIMIT))
                remaining -= len(files[name])
        families[key] = ([(n, files[n]) for n in ordinary],
                         [(n, files[n]) for n in rare], denominator)
    unexpected = files.keys() - set(referenced.values())
    if unexpected:
        raise ValueError("Undeclared drawings: " + ", ".join(sorted(unexpected)))
    return doc, families, notices


def _load(path):
    try:
        return _source(path)
    except (zipfile.BadZipFile, EOFError, zlib.error, NotImplementedError, RecursionError,
            ValueError, OSError) as exc:
        raise ValueError(f"Invalid pack {path.name}: {exc}") from exc


def _style(parent, style):
    if not isinstance(style,dict) or not isinstance(style.get("fills",{}),dict):
        raise ValueError("Expected style and fills objects")
    result = parent | style
    result["fills"] = parent.get("fills",{}) | style.get("fills",{})
    if result["fills"].keys()-TERRAINS:
        raise ValueError("Unknown terrain fill")
    for k,v in result.items():
        if k == "fills":
            valid = all(isinstance(c,str) and HEX.fullmatch(c) for c in v.values())
        elif k in {"paper","ink","grid","coast","river","road","trail","offshore","deep"}:
            valid = isinstance(v,str) and HEX.fullmatch(v)
        elif k == "frame":
            valid = type(v) is bool
        elif k == "grid_opacity":
            valid = type(v) in (float,int) and 0 <= v <= 1
        elif k in {"grid_width","coast_width","river_width","road_width","trail_width"}:
            valid = type(v) in (float,int) and 0 < v <= .3
        else:
            valid = False
        if not valid:
            raise ValueError(f"Invalid style property: {k}")
    return result


def resolve_pack(selection):
    """Resolve a core pack or one set of overrides on a core base."""
    name = canonical_name(selection) if isinstance(selection, str) else None
    bundled = name in bundled_names()
    path = ASSETS / "packs" / (name + ".zip") if bundled else Path(selection)
    doc, families, notices = _load(path)
    if bundled and doc.get("name") != name:
        raise ValueError(f"Bundled pack identity mismatch: {name}")
    if bundled and name in BASES:
        base = name
        expected = TERRAINS | set(BUILT)
        if name != "bw1981":
            expected.update(EXTRA)
        if "base" in doc or set(families) != expected:
            raise ValueError(f"Invalid built-in inventory: {name}")
        style = _style(DEFAULT_STYLE, doc.get("style", {}))
        modern = base != "bw1981"
    else:
        base = doc.get("base", "bw1981")
        if not isinstance(base, str) or canonical_name(base) not in BASES:
            raise ValueError("Symbol base must be bw1981, color1991 or liguo1072")
        base = canonical_name(base)
        parent = resolve_pack(base)
        style = _style(parent["style"], doc.get("style", {}))
        families = parent["families"] | families
        modern = parent["modern"] or doc.get("schema", 1) >= 2
    drawings = {key: group[0][0] if group[0] else None for key, group in families.items()}
    counts = dict(pack_schema=doc.get("schema", 1),
                  drawings=sum(item is not None for item in drawings.values()),
                  drawing_files=len({item for ordinary, rare, _ in families.values() for item in ordinary + rare}),
                  variant_features=sum(len(o) + len(r) > 1 for o, r, _ in families.values()),
                  ordinary_variants=sum(max(0, len(o)-1) for o, _, _ in families.values()),
                  rare_variants=sum(len(r) for _, r, _ in families.values()))
    pack = dict(families=families, counts=counts, name=name if bundled else "custom", base=base, manifest=doc,
                drawings=drawings, notices=notices, style=style, modern=modern,
                source_kind="bundled" if bundled else "directory" if path.is_dir() else "zip")
    validate_pack(pack)
    return pack


def inventory():
    result = []
    for name in bundled_names():
        pack = resolve_pack(name)
        marks = {key for key, item in pack["drawings"].items() if item is not None}
        result.append(dict(name=name, palette=pack["native"], **pack["counts"],
                           sites=sorted(marks - TERRAINS)))
    return result


def _chromatic(color):
    return len(set(ImageColor.getrgb(color))) > 1


def validate_pack(pack):
    """Check every asset, even one unused by the current audience or map."""
    style=pack["style"]
    paints = list(style["fills"].values())+[v for v in style.values() if isinstance(v,str)]
    color=any(_chromatic(c) for c in paints)
    assets = dict.fromkeys(item for ordinary, rare, _ in pack["families"].values()
                           for item in ordinary + rare)
    for drawing in assets:
        if drawing[0].endswith(".png"):
            img = _read_png(drawing, pack["modern"])
            if img.mode == "RGBA":
                r,g,b,_ = img.split()
                color |= bool(ImageChops.difference(r,g).getbbox() or ImageChops.difference(g,b).getbbox())
        else:
            art = _read_svg(drawing, strict=pack["counts"]["pack_schema"] == 3)[-1]
            colored=any(_chromatic(v) for v in re.findall(r'#[0-9A-Fa-f]+',art))
            if colored and not pack["modern"]:
                raise ValueError("Color SVG replacements require manifest schema 2 or 3")
            color |= colored
    pack["native"]="rgb" if color else "greyscale"


def _paint(value, grey):
    if grey and value.startswith("#") and _chromatic(value):
        return "#" + ("%02x" % ImageColor.getcolor(value,"L"))*3
    return value


def _read_png(drawing, color):
    name, data = drawing
    try:
        with Image.open(io.BytesIO(data),formats=["PNG"]) as im:
            if max(im.size)>2048 or im.is_animated:
                raise ValueError(f"Expected a static PNG up to 2048 x 2048 in {name}")
            img=im.convert("RGBA" if color else "LA")
    except (OSError,Image.DecompressionBombError) as exc:
        raise ValueError(f"Cannot read PNG symbol {name}") from exc
    img.info.clear()
    if img.getchannel("A").getextrema()[0] == 255:
        raise ValueError(f"Expected a transparent PNG in {name}")
    return img


def copy_pack(pack, target):
    """Save only native overrides and notices, regardless of the export palette."""
    doc = pack["manifest"]
    target.mkdir()
    saved = {k:doc[k] for k in ("schema","base","style","license","author","name") if k in doc}
    saved["symbols"] = doc["symbols"]
    written = set()
    for key in doc["symbols"]:
        ordinary, rare, _ = pack["families"][key]
        for name, data in ordinary + rare:
            if name in written:
                continue
            written.add(name)
            dest = target / name
            if name.endswith(".png"):
                _read_png((name, data), pack["modern"]).save(dest, format="PNG")
            else:
                dest.write_bytes(data)
    for name, data in pack["notices"].items():
        (target / name).write_bytes(data)
    (target / "pack.json").write_text(json.dumps(saved, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    resolve_pack(target)


def _read_svg(drawing, grey=False, strict=False):
    """Read drawing primitives only. Do not pass third-party XML through to a viewer."""
    name, data = drawing
    raw = data.decode("utf-8-sig")
    if "<!" in raw or "<?" in raw or "&" in raw:
        raise ValueError(f"SVG declarations and entities are not supported in {name}")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise ValueError(f"Malformed SVG in {name}: {e}") from e
    if root.tag.removeprefix("{http://www.w3.org/2000/svg}") != "svg":
        raise ValueError(f"Expected an SVG root in {name}")
    viewbox = root.attrib.pop("viewBox", "").replace(",", " ").split()
    if len(viewbox) != 4:
        raise ValueError(f"Expected a viewBox in {name}")
    x, y, w, h = map(float, viewbox)
    if not all(math.isfinite(n) and abs(n) <= 1e6 for n in (x, y, w, h)) or min(w, h) < .01:
        raise ValueError(f"Invalid viewBox in {name}")
    root.tag = "g"
    visible = False
    for node in root.iter():
        node.tag = node.tag.removeprefix("{http://www.w3.org/2000/svg}")
        if node.tag not in {"g", "path", "polygon", "polyline", "rect", "circle", "ellipse", "line"}:
            raise ValueError(f"Unsupported element in {name}: {node.tag}")
        if (node.text or "").strip() or (node.tail or "").strip():
            raise ValueError(f"Unexpected SVG text in {name}")
        if strict and node.tag == "path" and "d" not in node.attrib:
            raise ValueError(f"Missing path data in {name}")
        visible |= node.tag != "g"
        for attr, val in node.attrib.items():
            if attr in {"fill", "stroke"}:
                ok = val in {"none", "white", "black"} or HEX.fullmatch(val)
                if ok and grey:
                    node.set(attr, _paint(val,True))
            elif attr in {"opacity","stroke-opacity","fill-opacity"}:
                ok = re.fullmatch(r"\d*\.?\d+",val) and 0 <= float(val) <= 1
            elif attr in {"stroke-width", "x", "y", "width", "height", "rx", "ry", "r",
                          "cx", "cy", "x1", "x2", "y1", "y2"}:
                ok = re.fullmatch(r"-?\d*\.?\d+", val) and abs(float(val)) <= 1e6
                if strict and attr in {"stroke-width", "width", "height", "rx", "ry", "r"}:
                    ok = ok and float(val) >= 0
            elif attr == "d":
                ok = re.fullmatch(r"[0-9aAcChHlLmMqQsStTvVzZeE.,+\s-]+", val)
                if strict:
                    ok = ok and re.match(r"\s*[Mm].", val, re.S)
            elif attr == "points":
                ok = re.fullmatch(r"[0-9eE.,+\s-]+", val)
            else:
                ok = val in {"stroke-linecap": ("round", "butt", "square"),
                             "stroke-linejoin": ("round", "bevel", "miter"),
                             "fill-rule": ("evenodd", "nonzero")}.get(attr, ())
            if not ok:
                raise ValueError(f"Unsupported SVG attribute {attr} in {name}")
    if strict and not visible:
        raise ValueError(f"Empty SVG in {name}")
    return x, y, w, h, ET.tostring(root, encoding="unicode")


def _symbol(drawing, ident, grey):
    if drawing[0].endswith(".svg"):
        x, y, w, h, art = _read_svg(drawing,grey)
    else:
        im = _read_png(drawing,not grey)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        data = base64.b64encode(buf.getvalue()).decode("ascii")
        w, h = im.size
        x = y = 0
        art = f'<image width="{w}" height="{h}" xlink:href="data:image/png;base64,{data}"/>'
    clip = f'<clipPath id="{ident}-clip"><rect x="{x}" y="{y}" width="{w}" height="{h}"/></clipPath>'
    group = (f'<g id="{ident}" transform="translate({-x-w/2} {-y-h/2})" '
             f'clip-path="url(#{ident}-clip)">{art}</g>')
    return w, h, clip + group


def _route(path, centers, height):
    # Leave space between the symbols and address for the horizontal stretches.
    points = [(centers[a][0], centers[a][1] + .13 * height) for a in path]
    x, y = points[0]
    commands = [f"M{x:.3f} {y:.3f}"]
    for (x, y), (nx, ny) in zip(points[1:], points[2:]):
        commands.append(f"Q{x:.3f} {y:.3f} {(x+nx)/2:.3f} {(y+ny)/2:.3f}")
    x, y = points[-1]
    return "".join(commands) + f"L{x:.3f} {y:.3f}"


def _fills(cfg,cells,style):
    fills={a:style["fills"].get(c["terrain"],style["paper"]) for a,c in cells.items()}
    if "deep" not in style:
        return fills
    sea={a for a,c in cells.items() if c["terrain"]=="sea"}
    queue=deque()
    depth={}
    for a in sorted(sea):
        if any(cells[b]["terrain"] not in WATER for b in neighbors(a,cfg)):
            depth[a]=1
            queue.append(a)
    while queue:
        a=queue.popleft()
        if depth[a]<3:
            for b in neighbors(a,cfg):
                if b in sea and b not in depth:
                    depth[b]=depth[a]+1
                    queue.append(b)
    for a in sea:
        if a not in depth:
            fills[a]=style["deep"]
        elif depth[a]>1:
            fills[a]=style.get("offshore",fills[a])
    return fills


def _ground(out, centers, shapes, offsets, fills, water, style, d):
    # Shared vertices identify grid edges independently of orientation.
    edges={}
    for a,(x,y) in centers.items():
        points=[(round(x+dx,4),round(y+dy,4)) for dx,dy in offsets]
        for p,q in zip(points,points[1:]+points[:1]):
            edge=(p,q) if p<q else (q,p)
            edges.setdefault(edge,[]).append(a)
    for label,is_water in (("terrain",False),("water",True)):
        out.append(f'<g class="hex-{label}">')
        for a in centers:
            if (a in water)==is_water:
                out.append(shapes[a].replace("/>",f' fill="{fills[a]}"/>'))
        out.append('</g>')
    def xy(p):
        return f"{p[0]:.3f} {p[1]:.3f}"
    def inset(p,q):
        return xy((p[0]*.69+q[0]*.31,p[1]*.69+q[1]*.31))
    coast={}
    grid=[]
    for (p,q),cells in edges.items():
        grid.append(f"M{xy(p)}L{xy(q)}")
        if len(cells)==2 and (cells[0] in water)!=(cells[1] in water):
            coast.setdefault(p,[]).append((q,cells))
            coast.setdefault(q,[]).append((p,cells))
    lines=[]
    out.append('<g class="hex-coasts">')
    for p,segments in coast.items():
        for q,_ in segments:
            if p<q:
                u=inset(p,q) if len(segments)==2 else xy(p)
                v=inset(q,p) if len(coast[q])==2 else xy(q)
                lines.append(f'M{u}L{v}')
        if len(segments)==2:
            (q,first),(r,second)=segments
            opposite=next(a for a in first if a not in second)
            bend=f'M{inset(p,q)}Q{xy(p)} {inset(p,r)}'
            out.append(f'<path d="{bend}L{xy(p)}Z" fill="{fills[opposite]}"/>')
            lines.append(bend)
    if lines:
        out.append(f'<path d="{"".join(lines)}" fill="none" stroke="{style["coast"]}" '
                   f'stroke-width="{style["coast_width"]*d}" stroke-linecap="round"/>')
    out.append('</g>')
    out.append(f'<g class="hex-grid" fill="none" stroke="{style["grid"]}" '
               f'stroke-opacity="{style["grid_opacity"]}" stroke-width="{style["grid_width"]*d}">'
               f'<path d="{"".join(grid)}"/></g>')


def _frame(out,width,height,d):
    out.append('<g class="hex-frame" fill="none" stroke="#080808">')
    for margin,weight,color in ((.205,.39,"#080808"),(.255,.215,"#bdbdbd"),(.245,.13,"#e1e1e1")):
        m=margin*d
        out.append(f'<rect x="{m}" y="{m}" width="{width-2*m}" height="{height-2*m}" '
                   f'stroke="{color}" stroke-width="{weight*d}"/>')
    m=.145*d
    out.append(f'<rect x="{m}" y="{m}" width="{width-2*m}" height="{height-2*m}" '
               f'stroke-width="{.1*d}" stroke-dasharray="{.09*d} {.14*d}"/>')
    for x in (.23*d,width-.23*d):
        for y in (.23*d,height-.23*d):
            out.append(f'<rect x="{x-.18*d}" y="{y-.18*d}" width="{.36*d}" height="{.36*d}" '
                       f'fill="#cccccc" stroke-width="{.055*d}"/>')
            out.append(f'<rect x="{x-.07*d}" y="{y-.07*d}" width="{.14*d}" height="{.14*d}" fill="#333"/>')
    out.append('</g>')


def _roll(seed, address, feature, purpose, bound):
    data = json.dumps([seed, "glyph-v1", address, feature, purpose],
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return int.from_bytes(hashlib.sha256(data).digest(), "big") % bound


def _choose(family, mode, seed, address, feature):
    """Use independent draws so the rare pool cannot move rare locations."""
    ordinary, rare, denominator = family
    if mode == "auto" and rare and _roll(seed, address, feature, "rare-test", denominator) == 0:
        i = _roll(seed, address, feature, "rare-index", len(rare))
        return f"{feature}-r{i+1}", rare[i]
    if mode != "off" and len(ordinary) > 1:
        i = _roll(seed, address, feature, "ordinary-index", len(ordinary))
        if i:
            return f"{feature}-v{i}", ordinary[i]
    return feature, ordinary[0]


def svg(config, world, pack):
    """The caller must filter sites and labels before passing a player map."""
    files=pack["drawings"]
    modern=pack["modern"]
    grey=config.get("palette") in ("greyscale","grayscale") or pack["native"]=="greyscale"
    style={k:_paint(v,grey) if isinstance(v,str) else v for k,v in pack["style"].items()}
    style["fills"]={k:_paint(v,grey) for k,v in style["fills"].items()}
    d = config["hex_px"]
    radius = d / math.sqrt(3)
    flat = config["orientation"] == "flat-top"
    w, h = (radius * 2, d) if flat else (d, radius * 2)
    width, height = dimensions(config)
    referee = config["view"] == "referee"
    prefix = "hm-r" if referee else "hm-p"
    cells = world["hexes"]
    centers = {a: center(a, config) for a in sorted(cells)}
    water = {a for a, cell in cells.items() if cell["terrain"] in WATER}
    fills=_fills(config,cells,style)
    priority=BUILT if not modern else ["capital"]+BUILT+list(EXTRA[1:])
    sites = {}
    for sid, site in sorted(world["sites"].items()):
        if site["type"] in priority and files.get(site["type"]):
            rank = (-site.get("priority", 0), priority.index(site["type"]), sid)
            addr = site["at"]
            if addr not in sites or rank < sites[addr][0]:
                sites[addr] = (rank, site)
    marks = {}
    selected = {}
    mode = config.get("glyph_variants", "auto")
    for addr, cell in cells.items():
        terrain = cell["terrain"]
        if terrain not in WATER | {"mountains", "volcano"} and cell.get("cover") in {"forest", "jungle"}:
            terrain = cell["cover"]
        visible = [terrain] if files[terrain] else []
        if addr in sites:
            visible.append(sites[addr][1]["type"])
        marks[addr] = []
        for feature in visible:
            token, drawing = _choose(pack["families"][feature], mode, config.get("seed"), addr, feature)
            selected[token] = drawing
            marks[addr].append((feature, token))

    out = ['<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
           f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<defs>']
    sizes = {}
    for name in sorted(selected):
        sw, sh, symbol = _symbol(selected[name], f"{prefix}-{name}",grey)
        sizes[name] = sw, sh
        out.append(symbol)
    angles = [math.radians(i * 60 + (0 if flat else 30)) for i in range(6)]
    points = " ".join(f"{radius*math.cos(t):.4f},{radius*math.sin(t):.4f}" for t in angles)
    out.append(f'<polygon id="{prefix}-cell" points="{points}"/>')
    if referee:
        for i, path in enumerate(DIGITS):
            out.append(f'<path id="{prefix}-d{i}" d="{path}"/>')
    out.extend(['</defs>', '<rect width="100%" height="100%" fill="white"/>'])
    if modern:
        out[-1]=f'<rect width="100%" height="100%" fill="{style["paper"]}"/>'
    shapes = {a: f'<use xlink:href="#{prefix}-cell" x="{x:.3f}" y="{y:.3f}"/>'
              for a, (x, y) in centers.items()}
    if modern:
        offsets=[(radius*math.cos(t),radius*math.sin(t)) for t in angles]
        _ground(out,centers,shapes,offsets,fills,water,style,d)
    else:
        out.append('<g class="hex-water" fill="#ededed">')
        out.extend(shapes[a] for a in sorted(water))
        out.append(f'</g><g class="hex-grid" stroke="#a8a8a8" stroke-width="{.007*d}" fill="none">')
        out.extend(shapes.values())
        out.append(f'</g><g class="hex-coasts" stroke="#222" stroke-width="{.021*d}" stroke-linecap="round">')
        for a in sorted(water):
            x, y = centers[a]
            for b in neighbors(a, config):
                if b in water:
                    continue
                nx, ny = centers[b]
                mx, my = (x+nx)/2, (y+ny)/2
                dx, dy = (ny-y) / math.sqrt(12), (x-nx) / math.sqrt(12)
                out.append(f'<path d="M{mx-dx:.3f} {my-dy:.3f}L{mx+dx:.3f} {my+dy:.3f}"/>')
        out.append('</g>')

    touched = set()
    for kind in ("river", "road", "trail"):
        paths = []
        for _, line in sorted(world["lines"].items()):
            if line["type"] == kind:
                paths.append(_route(line["path"], centers, h))
                touched.update(line["path"])
        if not paths:
            continue
        routes = "".join(paths)
        out.append(f'<g class="hex-{kind}s" fill="none" stroke-linejoin="round" stroke-linecap="round">')
        if modern:
            width_px=d*style[kind+"_width"]
            dash = f' stroke-dasharray="{.04*d} {.05*d}"' if kind=="trail" and pack["base"]!="color1991" else ""
            out.append(f'<path d="{routes}" stroke="{style[kind]}" stroke-width="{width_px}"{dash}/>')
            if pack["base"]=="liguo1072" and kind in {"river","road"}:
                out.append(f'<path d="{routes}" stroke="{style["fills"]["lake"] if kind=="river" else style["paper"]}" '
                           f'stroke-width="{width_px*.42}"/>')
            out.append('</g>')
            continue
        out.append(f'<path d="{routes}" stroke="white" stroke-width="{d*.045}"/>')
        if kind == "river":
            out.append(f'<path d="{routes}" stroke="#585858" stroke-width="{d*.025}"/>')
        elif kind == "road":
            out.append(f'<path d="{routes}" stroke="#242424" stroke-width="{d*.032}"/>')
            out.append(f'<path d="{routes}" stroke="white" stroke-width="{d*.012}"/>')
        else:
            out.append(f'<path d="{routes}" stroke="#333" stroke-width="{d*.014}" stroke-dasharray="{.04*d} {.04*d}"/>')
        out.append('</g>')

    out.append('<g class="hex-symbols">')
    for a, (x, y) in centers.items():
        pair = len(marks[a]) == 2
        for i, (feature, name) in enumerate(marks[a]):
            sx = x + ((i-.5)*.34*w if pair else 0)
            sy = y - .125*h
            sw, sh = sizes[name]
            size = min((.30 if pair else .64)*w/sw, .34*h/sh)
            if modern and not pair:
                if referee:
                    size=min(.64*w/sw,.36*h/sh)
                else:
                    sy=y
                    size=min(.68*w/sw,.52*h/sh) if feature in TERRAINS else min(.80*d/sw,.54*d/sh)
            if a in touched:
                paper = fills[a] if modern else ("#ededed" if a in water else "#fff")
                out.append(f'<rect x="{sx-size*sw/2:.3f}" y="{sy-size*sh/2:.3f}" '
                           f'width="{size*sw:.3f}" height="{size*sh:.3f}" rx="{.04*d}" fill="{paper}"/>')
            out.append(f'<use xlink:href="#{prefix}-{name}" transform="translate({sx:.3f} {sy:.3f}) scale({size:.8f})"/>')
    out.append('</g>')

    if referee:
        # Four digits occupy 38.6 x 15.6 units including the stroke. The lower
        # tip of a pointy hex leaves only .44d at .89h from its top.
        scale = (.16 if flat else .12) * h / 15.6
        dy = (.35 if flat else .33) * h
        out.append(f'<g class="hex-addresses" fill="none" stroke="{style["ink"]}" stroke-width="1.6" '
                   'stroke-linecap="round" stroke-linejoin="round">')
        for a, (x, y) in centers.items():
            out.append(f'<g transform="translate({x:.3f} {y+dy:.3f}) scale({scale:.6f})">')
            if a in touched:
                paper = fills[a] if modern else ("#ededed" if a in water else "#fff")
                out.append(f'<rect x="-21" y="-9" width="42" height="18" fill="{paper}" stroke="none"/>')
            for i, digit in enumerate(a):
                out.append(f'<use xlink:href="#{prefix}-d{digit}" x="{i*10-18.5}" y="-7"/>')
            out.append('</g>')
        out.append('</g>')

    if style["frame"]:
        _frame(out,width,height,d)
    out.append('<g class="hex-hits" fill="none" pointer-events="all">')
    for a in centers:
        labels = [cells[a].get("label")]
        if a in sites:
            labels.append(sites[a][1].get("label"))
        label = " / ".join(s for s in labels if s)
        title = f'<title>{escape(label)}</title>' if label else ""
        out.append(f'<g data-hex="{a}">{title}{shapes[a]}</g>')
    out.extend(['</g>', '</svg>'])
    return "\n".join(out)


def raster(svg_text, fmt, palette="greyscale"):
    """Convert the renderer's own SVG at its declared pixel size."""
    if fmt not in {"png", "jpg"}:
        raise ValueError("Expected png or jpg")
    try:
        proc = subprocess.run(["inkscape", "--pipe", "--export-type=png", "--export-filename=-"],
                              input=svg_text.encode("utf-8"), capture_output=True, check=True)
    except FileNotFoundError as e:
        raise ValueError("PNG and JPG require Inkscape on PATH") from e
    except subprocess.CalledProcessError as e:
        raise ValueError(f"Inkscape failed to render the map (exit {e.returncode})") from e
    output = io.BytesIO()
    with Image.open(io.BytesIO(proc.stdout), formats=["PNG"]) as im:
        im.convert("RGB" if palette=="rgb" else "L").save(output, format="PNG" if fmt == "png" else "JPEG", quality=95, dpi=(300, 300))
    return output.getvalue()
