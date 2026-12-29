"""Exercise pack validation, audience filtering and end-to-end color fidelity."""
import base64
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from PIL import Image, ImageChops, PngImagePlugin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hexmap
import project
import render


class Symbols(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def cli(self, *args, ok=True):
        p = subprocess.run([sys.executable, "-B", ROOT / "scripts/hexmap.py", *args],
                           cwd=self.out, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0 if ok else 2, p.stdout + p.stderr)
        return json.loads(p.stdout if ok else p.stderr)

    def test_inventory(self):
        standard = project.TERRAIN | set("city stronghold town village tower ruins shrine inn outpost bridge".split())
        extras = set("capital lighthouse sacred-tree red-tower waterfall".split())
        for name in ("bw1981", "color1991", "liguo1072"):
            with self.subTest(name=name):
                symbols = json.loads((ROOT / "assets" / name / "pack.json").read_text())["symbols"]
                self.assertEqual(set(symbols), standard if name == "bw1981" else standard | extras)
                blank = {"sea", "lake", "plains", "desert"} if name == "color1991" else set()
                self.assertEqual({k for k,v in symbols.items() if v is None}, blank)
                render.validate_pack(render.resolve_pack(name))

    def test_legacy_alias(self):
        for name in ("bx1981", "bw1981"):
            receipt = self.cli("2", "3", "seed=equal", "output=svg", "destination="+name,
                               "symbols="+name)
            self.assertEqual(receipt["palette"], "greyscale")
            if name == "bx1981":
                self.assertIn("bw1981", str(receipt["warnings"]))
        a, b = [next((self.out/name).glob("*.svg")).read_bytes() for name in ("bx1981", "bw1981")]
        self.assertEqual(a, b)

    def test_invalid_unused_art(self):
        pack = self.out / "ink"
        pack.mkdir()
        spec = {"schema":2, "base":"color1991", "symbols":{"tower":"tower.svg"}}
        (pack / "pack.json").write_text(json.dumps(spec))
        for fragment in ('<path fill="#df1" opacity="1.1"/>', '<g fill-opacity="NaN"/>',
                         '<path fill="url(#a)"/>', '<line stroke-opacity="-0.2"/>',
                         '<g onclick="run()"/>', '<script/>', '<image/>', '<g style="fill:red"/>'):
            with self.subTest(fragment=fragment):
                (pack/"tower.svg").write_text('<svg viewBox="0 0 32 32">'+fragment+'</svg>')
                self.assertIn("error", self.cli("1", "1", "symbols=ink", "dry_run=true", ok=False))
        for change in ({"schema":20}, {"base":"ink"}, {"symbols":{"tower":"../escape.svg"}},
                       {"symbols":{"tower":None}}, {"style":{"grid_opacity":2}},
                       {"style":{"paper":"javascript:bad"}}, {"symbols":{"strange":None}}):
            with self.subTest(change=change), self.assertRaises((ValueError, OSError)):
                (pack/"tower.svg").write_text('<svg viewBox="0 0 32 32"><circle r="8"/></svg>')
                (pack/"pack.json").write_text(json.dumps(spec | change))
                render.validate_pack(render.resolve_pack(pack))
        self.assertEqual(list(self.out.iterdir()), [pack])

    def test_depth_and_shared_edges(self):
        pack = render.resolve_pack("color1991")
        for orientation in ("flat-top", "pointy-top"):
            cfg = dict(hexmap.DEFAULTS, width=6, height=1, orientation=orientation, view="player")
            kinds = ["hills", "sea", "sea", "sea", "sea", "lake"]
            cells = {f"{i:02}01":{"terrain":v} for i,v in enumerate(kinds,1)}
            cells["0101"]["cover"]="forest"
            world = dict(hexes=cells, sites={}, lines={}, stock={})
            root = ET.fromstring(render.svg(cfg, world, pack))
            water = root.find(".//*[@class='hex-water']")
            self.assertEqual([node.get("fill") for node in water],
                             ["#78c8f5", "#64b4e1", "#64b4e1", "#5ba3cc", "#78c8f5"])
            terrain = root.find(".//*[@class='hex-terrain']")
            self.assertEqual(terrain[0].get("fill"),"#dbc358")
            self.assertIsNotNone(root.find(".//*[@id='hm-p-forest']"))
            grid = root.find(".//*[@class='hex-grid']")
            self.assertEqual(sum(node.get("d","").count("M") for node in grid), 6*6-5)
            self.assertIsNotNone(root.find(".//*[@class='hex-frame']"))
            world["hexes"]={a:{"terrain":"sea"} for a in cells}
            root = ET.fromstring(render.svg(cfg, world, pack))
            water = root.find(".//*[@class='hex-water']")
            self.assertEqual([node.get("fill") for node in water],["#5ba3cc"]*6)

    def test_custom_inheritance_and_validation(self):
        folder = self.out / "pack"
        folder.mkdir()
        manifest = folder/"pack.json"
        path = folder/"mark.png"
        Image.new("RGBA",(3,3),(90,100,110,80)).save(path)
        legacy = {"symbols":{"tower":"mark.png"}}
        manifest.write_text(json.dumps(legacy))
        bw = render.resolve_pack(folder)
        self.assertEqual(bw["native"],"greyscale")
        self.assertEqual(bw["files"]["forest"],ROOT/"assets/bw1981/forest.svg")
        manifest.write_text(json.dumps({"schema":2,"base":"color1991","symbols":{"forest":None},
                                        "style":{"fills":{"hills":"#abc"}}}))
        custom = render.resolve_pack(folder)
        self.assertEqual(custom["style"]["fills"]["plains"],"#96c864")
        self.assertEqual(custom["style"]["fills"]["hills"],"#abc")
        self.assertIsNone(custom["files"]["forest"])
        manifest.write_text(json.dumps(legacy | {"schema":2}))
        self.assertEqual(render.resolve_pack(folder)["native"], "rgb")
        for size,alpha in [((3,3),255), ((2049,1),128)]:
            Image.new("RGBA",size,(0,0,0,alpha)).save(path)
            with self.assertRaises(ValueError):
                render.resolve_pack(folder)
        path.unlink()
        path.symlink_to(ROOT/"assets/bw1981/forest.svg")
        with self.assertRaises(ValueError):
            render.resolve_pack(folder)

    def test_hidden_marks(self):
        private = {"hexes":{"0101":{"terrain":"plains"}, "0102":{"terrain":"sea"}},
                   "sites":{"keep":{"at":"0101","type":"capital","known":False,"label":"secret"}},
                   "lines":{"route":{"path":["0101","0102"], "type":"road", "known":False}},
                   "stock":{"0101":{"detail":"hidden"}}}
        for name in ("color1991","liguo1072"):
            cfg = dict(hexmap.DEFAULTS, width=1, height=2, symbols=name, view="player")
            pack = render.resolve_pack(name)
            before = render.svg(cfg, project.public_world(private), pack)
            empty = render.svg(cfg, project.public_world(dict(private, sites={}, lines={}, stock={})), pack)
            self.assertEqual(before, empty)
            self.assertNotIn("capital", before)
            known = dict(private, sites={"keep":dict(private["sites"]["keep"], known=True)})
            after = render.svg(cfg, project.public_world(known), pack)
            self.assertIn("capital", after)
            self.assertIn("secret", after)
            self.assertNotIn("hidden", after)
            self.assertNotIn('class="hex-addresses"', after)
            if name == "color1991":
                self.assertNotIn('id="hm-p-plains"', after)

    def test_authored_mark_priority(self):
        cfg = dict(hexmap.DEFAULTS, width=1, height=1, view="player")
        world = dict(hexes={"0101":{"terrain":"plains"}}, lines={}, stock={},
                     sites={"a":{"type":"city","at":"0101"},
                            "b":{"type":"capital","at":"0101"}})
        for name in ("color1991", "liguo1072"):
            pack = render.resolve_pack(name)
            world["sites"]["a"]["priority"] = 0
            svg = render.svg(cfg, world, pack)
            self.assertIn('id="hm-p-capital"', svg)
            self.assertNotIn('id="hm-p-city"', svg)
            world["sites"]["a"]["priority"] = 1
            svg = render.svg(cfg, world, pack)
            self.assertIn('id="hm-p-city"', svg)
            self.assertNotIn('id="hm-p-capital"', svg)

    def test_native_and_override(self):
        for name in ("color1991", "liguo1072"):
            for policy, mode in (("auto","RGB"), ("grayscale","L")):
                dest = self.out / (name+policy)
                receipt = self.cli("3", "2", "biome=forest", "water=0", "output=svg,html,png,jpg",
                                   "seed=colors", "symbols="+name, "destination="+str(dest), "palette="+policy)
                self.assertEqual(receipt["palette"], "rgb" if mode == "RGB" else "greyscale")
                svg = next(dest.glob("*.svg")).read_text()
                ET.fromstring(svg)
                chromatic = [s for s in re.findall(r'#[0-9a-fA-F]{6}\b',svg)
                             if len(set((s[1:3],s[3:5],s[5:]))) > 1]
                self.assertEqual(bool(chromatic), mode == "RGB")
                if chromatic:
                    self.assertIn(chromatic[0],next(dest.glob("*.html")).read_text())
                for fmt in ("png","jpg"):
                    with Image.open(next(dest.glob("*."+fmt))) as im:
                        self.assertEqual(im.mode, mode)
                        if mode == "RGB":
                            r, g, b = im.split()
                            self.assertGreater(ImageChops.difference(r,b).getextrema()[1], 15)

    def test_offline_views(self):
        for pack in render.PACKS:
            folder = self.out/pack
            opts = ("5", "4", "seed=mirror", "stocking=bx", "stocking_grammar=wilderness",
                    "symbols="+pack, "destination="+pack, "output=html,svg")
            self.cli(*opts)
            self.cli(*opts, "view=player")
            for view in ("referee", "player"):
                page = next(folder.glob("*"+view+"*.html")).read_text()
                payload = re.search(r'<script id="payload" type="application/json">(.*?)</script>', page)
                views = json.loads(payload[1])["views"]
                self.assertEqual(set(views), {"referee","player"} if view=="referee" else {"player"})
                for audience, data in views.items():
                    self.assertEqual(data["svg"], next(folder.glob("*"+audience+"*.svg")).read_text())
                    svg = ET.fromstring(data["svg"])
                    hits = {g.get("data-hex") for g in svg.findall(".//*[@data-hex]")}
                    self.assertEqual(len(hits), 20)
                    self.assertEqual(hits, data["info"].keys())
                    self.assertIsNotNone(svg.find(".//*[@class='hex-grid']"))
                    self.assertEqual("hex-addresses" in data["svg"], audience=="referee")

    def test_packaged_color_survives_grey_export(self):
        source = self.out / "custom-pack"
        source.mkdir()
        manifest = {"schema":2, "base":"bw1981",
                    "symbols":{"tower":"sign.png","plains":"land.svg"}}
        (source/"pack.json").write_text(json.dumps(manifest))
        (source/"land.svg").write_text(
            '<svg viewBox="0 0 32 32"><g opacity="0.9">'
            '<circle cx="16" cy="16" r="12" fill="#f00" fill-opacity="0.75" '
            'stroke="#00ff00" stroke-width="4" stroke-opacity="0.8"/></g></svg>')
        sign = Image.new("RGBA",(24,24),(0,0,255,255))
        sign.putpixel((0,0),(0,0,255,127))
        meta = PngImagePlugin.PngInfo()
        meta.add_text("Comment","internal metadata")
        sign.save(source/"sign.png",pnginfo=meta)
        site = [{"op":"add-site","at":"0101","id":"lookout","type":"tower","known":True}]
        self.cli("1", "1", "biome=plains", "water=0", "symbols=custom-pack", "name=camp", "palette=greyscale",
                 "seed=test", "output=repo", "changes="+json.dumps(site))
        local = self.out/"camp"/"symbols"
        saved = next(local.glob("*.png"))
        original = saved.read_bytes()
        vector = next(local.glob("*.svg"))
        original_vector = (source/"land.svg").read_bytes()
        self.assertNotIn(b"internal metadata", original)
        with Image.open(saved) as stored:
            self.assertEqual(stored.mode,"RGBA")
            self.assertEqual(stored.getpixel((0,0)),(0,0,255,127))
        source.rename(self.out/"offline")
        for policy in ("greyscale","auto"):
            receipt = self.cli("edit","source=camp","output=svg,png","palette="+policy,"destination="+policy)
            self.assertEqual(receipt["palette"],"rgb" if policy=="auto" else "greyscale")
            svg = next((self.out/policy).glob("*.svg")).read_text()
            self.assertIn('opacity="0.9"', svg)
            self.assertIn('fill-opacity="0.75"', svg)
            self.assertIn('stroke-opacity="0.8"', svg)
            self.assertEqual('fill="#f00"' in svg, policy == "auto")
            encoded = re.search(r'data:image/png;base64,([^"]+)',svg)[1]
            with Image.open(BytesIO(base64.b64decode(encoded))) as embedded:
                self.assertEqual(embedded.mode, "RGBA" if policy == "auto" else "LA")
                self.assertEqual(embedded.convert("RGBA").getpixel((0,0))[3],127)
            with Image.open(next((self.out/policy).glob("*.png"))) as im:
                if policy=="auto":
                    colors = im.getcolors(im.width*im.height)
                    self.assertTrue(any(b>220 and max(r,g)<40 for _,(r,g,b) in colors))
                    self.assertTrue(any(r>200 and max(g,b)<150 for _,(r,g,b) in colors))
                    self.assertTrue(any(g>180 and max(r,b)<150 for _,(r,g,b) in colors))
                else:
                    self.assertEqual(im.mode,"L")
            self.assertEqual(saved.read_bytes(), original)
            self.assertEqual(vector.read_bytes(), original_vector)
