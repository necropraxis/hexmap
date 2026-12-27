"""Render an audience-filtered world as standalone SVG or a greyscale bitmap."""

import base64
import io
import json
import math
import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from PIL import Image

from grid import center, dimensions, neighbors

BUNDLED = Path(__file__).resolve().parents[1] / "assets" / "bx1981"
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


def pack_files(pack_dir):
    """Only named, regular files in the pack itself are eligible for embedding."""
    files = {}
    for root in dict.fromkeys((BUNDLED, Path(pack_dir).resolve())):
        manifest = root / "pack.json"
        if manifest.is_symlink() or manifest.stat().st_size > 65536:
            raise ValueError("Invalid symbol manifest")
        pack = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(pack, dict) or not isinstance(pack.get("symbols"), dict):
            raise ValueError("Expected pack.json with a symbols object")
        for name, filename in pack["symbols"].items():
            if root != BUNDLED and name not in files:
                raise ValueError(f"Unknown symbol: {name}")
            if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9_-]+\.(svg|png)", filename):
                raise ValueError(f"Expected a local SVG or PNG filename for {name}")
            path = root / filename
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 4194304:
                raise ValueError(f"Missing or invalid symbol file: {filename}")
            files[name] = path
    return files


def _read_svg(path):
    """Read drawing primitives only. Do not pass third-party XML through to a viewer."""
    raw = path.read_text(encoding="utf-8-sig")
    if "<!" in raw or "<?" in raw or "&" in raw:
        raise ValueError(f"SVG declarations and entities are not supported in {path.name}")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise ValueError(f"Malformed SVG in {path.name}: {e}") from e
    if root.tag.removeprefix("{http://www.w3.org/2000/svg}") != "svg":
        raise ValueError(f"Expected an SVG root in {path.name}")
    viewbox = root.attrib.pop("viewBox", "").replace(",", " ").split()
    if len(viewbox) != 4:
        raise ValueError(f"Expected a viewBox in {path.name}")
    x, y, w, h = map(float, viewbox)
    if not all(math.isfinite(n) and abs(n) <= 1e6 for n in (x, y, w, h)) or min(w, h) < .01:
        raise ValueError(f"Invalid viewBox in {path.name}")
    root.tag = "g"
    for node in root.iter():
        node.tag = node.tag.removeprefix("{http://www.w3.org/2000/svg}")
        if node.tag not in {"g", "path", "polygon", "polyline", "rect", "circle", "ellipse", "line"}:
            raise ValueError(f"Unsupported element in {path.name}: {node.tag}")
        if (node.text or "").strip() or (node.tail or "").strip():
            raise ValueError(f"Unexpected SVG text in {path.name}")
        for attr, val in node.attrib.items():
            if attr in {"fill", "stroke"}:
                ok = val in {"none", "white", "black"} or re.fullmatch(r"#([0-9a-fA-F]{1,2})\1\1", val)
            elif attr in {"stroke-width", "x", "y", "width", "height", "rx", "ry", "r",
                          "cx", "cy", "x1", "x2", "y1", "y2"}:
                ok = re.fullmatch(r"-?\d*\.?\d+", val) and abs(float(val)) <= 1e6
            elif attr == "d":
                ok = re.fullmatch(r"[0-9aAcChHlLmMqQsStTvVzZeE.,+\s-]+", val)
            elif attr == "points":
                ok = re.fullmatch(r"[0-9eE.,+\s-]+", val)
            else:
                ok = val in {"stroke-linecap": ("round", "butt", "square"),
                             "stroke-linejoin": ("round", "bevel", "miter"),
                             "fill-rule": ("evenodd", "nonzero")}.get(attr, ())
            if not ok:
                raise ValueError(f"Unsupported SVG attribute {attr} in {path.name}")
    return x, y, w, h, ET.tostring(root, encoding="unicode")


def _symbol(path, ident):
    if path.suffix == ".svg":
        x, y, w, h, art = _read_svg(path)
    else:
        try:
            source = Image.open(path, formats=["PNG"])
        except (OSError, Image.DecompressionBombError) as exc:
            raise ValueError(f"Cannot read PNG symbol {path.name}") from exc
        with source as im:
            if max(im.size) > 2048 or im.is_animated:
                raise ValueError(f"Expected a static PNG up to 2048 x 2048 in {path.name}")
            im = im.convert("LA")
            im.info.clear()
            if im.getchannel("A").getextrema()[0] == 255:
                raise ValueError(f"Expected a transparent PNG in {path.name}")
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


def svg(config, world, pack_dir):
    """The caller must filter sites and labels before passing a player map."""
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
    sites = {}
    for sid, site in sorted(world["sites"].items()):
        if site["type"] in BUILT:
            rank = (-site.get("priority", 0), BUILT.index(site["type"]), sid)
            addr = site["at"]
            if addr not in sites or rank < sites[addr][0]:
                sites[addr] = (rank, site)
    marks = {}
    for addr, cell in cells.items():
        terrain = cell["terrain"]
        if terrain not in WATER | {"mountains", "volcano"} and cell.get("cover") in {"forest", "jungle"}:
            terrain = cell["cover"]
        marks[addr] = [terrain]
        if addr in sites:
            marks[addr].append(sites[addr][1]["type"])

    out = ['<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
           f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<defs>']
    files = pack_files(pack_dir)
    sizes = {}
    for name in sorted({key for names in marks.values() for key in names}):
        if name not in files:
            raise ValueError(f"Unknown terrain or symbol: {name}")
        sw, sh, symbol = _symbol(files[name], f"{prefix}-{name}")
        sizes[name] = sw, sh
        out.append(symbol)
    angles = [math.radians(i * 60 + (0 if flat else 30)) for i in range(6)]
    points = " ".join(f"{radius*math.cos(t):.4f},{radius*math.sin(t):.4f}" for t in angles)
    out.append(f'<polygon id="{prefix}-cell" points="{points}"/>')
    if referee:
        for i, path in enumerate(DIGITS):
            out.append(f'<path id="{prefix}-d{i}" d="{path}"/>')
    out.extend(['</defs>', '<rect width="100%" height="100%" fill="white"/>'])
    shapes = {a: f'<use xlink:href="#{prefix}-cell" x="{x:.3f}" y="{y:.3f}"/>'
              for a, (x, y) in centers.items()}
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
        for i, name in enumerate(marks[a]):
            sx = x + ((i-.5)*.34*w if pair else 0)
            sy = y - .125*h
            sw, sh = sizes[name]
            size = min((.30 if pair else .64)*w/sw, .34*h/sh)
            if a in touched:
                paper = "#ededed" if a in water else "#fff"
                out.append(f'<rect x="{sx-size*sw/2:.3f}" y="{sy-size*sh/2:.3f}" '
                           f'width="{size*sw:.3f}" height="{size*sh:.3f}" rx="{.04*d}" fill="{paper}"/>')
            out.append(f'<use xlink:href="#{prefix}-{name}" transform="translate({sx:.3f} {sy:.3f}) scale({size:.8f})"/>')
    out.append('</g>')

    if referee:
        # Four digits occupy 38.6 x 15.6 units including the stroke. The lower
        # tip of a pointy hex leaves only .44d at .89h from its top.
        scale = (.16 if flat else .12) * h / 15.6
        dy = (.35 if flat else .33) * h
        out.append('<g class="hex-addresses" fill="none" stroke="#262626" stroke-width="1.6" '
                   'stroke-linecap="round" stroke-linejoin="round">')
        for a, (x, y) in centers.items():
            out.append(f'<g transform="translate({x:.3f} {y+dy:.3f}) scale({scale:.6f})">')
            if a in touched:
                paper = "#ededed" if a in water else "#fff"
                out.append(f'<rect x="-21" y="-9" width="42" height="18" fill="{paper}" stroke="none"/>')
            for i, digit in enumerate(a):
                out.append(f'<use xlink:href="#{prefix}-d{digit}" x="{i*10-18.5}" y="-7"/>')
            out.append('</g>')
        out.append('</g>')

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


def raster(svg_text, fmt):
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
        im.convert("L").save(output, format="PNG" if fmt == "png" else "JPEG", quality=95, dpi=(300, 300))
    return output.getvalue()
