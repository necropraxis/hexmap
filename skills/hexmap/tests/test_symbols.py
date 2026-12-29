"""Exercise pack validation, audience filtering and end-to-end color fidelity."""
import base64
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZIP_BZIP2, ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from PIL import Image, ImageChops, PngImagePlugin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hexmap
import project
import render


ART = b'<svg viewBox="0 0 32 32"><circle cx="16" cy="16" r="10" fill="#d42"/></svg>'
PACK = {"name":"ridge", "schema":2, "base":"bw1981", "symbols":{"tower":"spire.svg"}}


def archive(path, members, method=ZIP_DEFLATED):
    with ZipFile(path, "w", compression=method) as z:
        for name, data in members:
            z.writestr(name, data)


class Symbols(unittest.TestCase):
    def test_whole_family_inheritance(self):
        packs = self.out/"packs"
        shutil.copytree(render.ASSETS/"packs", packs)
        path = packs/"bw1981.zip"
        with ZipFile(path) as z:
            files = {item:z.read(item) for item in z.namelist()}
        doc = json.loads(files["bw1981/pack.json"])
        doc["schema"] = 3
        doc["symbols"]["sea"] = dict(primary=doc["symbols"]["sea"],rare=["extra.svg"])
        files["bw1981/extra.svg"] = ART.replace(b"#d42", b"#333")
        files["bw1981/pack.json"] = json.dumps(doc)
        archive(path,files.items())
        folder = self.out/"child"
        folder.mkdir()
        (folder/"local.svg").write_bytes(ART)
        with patch.object(render,"ASSETS",self.out):
            for symbols, rare, visible in [({},1,True),({"sea":None},0,False),({"sea":"local.svg"},0,True)]:
                (folder/"pack.json").write_text(json.dumps(dict(schema=3,symbols=symbols)))
                pack = render.resolve_pack(folder)
                self.assertEqual(pack["counts"]["rare_variants"],rare)
                self.assertEqual(bool(pack["drawings"]["sea"]),visible)

    def test_cover_and_priority(self):
        folder = self.out/"p"
        folder.mkdir()
        symbols = {}
        for key in ("hills","forest","mountains","city","tower"):
            names = [key+str(i)+".svg" for i in range(3)]
            symbols[key] = dict(primary=names[0],variants=names[1:])
            for name in names:
                (folder/name).write_bytes(ART)
        (folder/"pack.json").write_text(json.dumps(dict(schema=3,symbols=symbols)))
        pack = render.resolve_pack(folder)
        cfg = dict(hexmap.DEFAULTS,seed="cover",width=2,height=1,view="player")
        world = dict(hexes={"0101":dict(terrain="hills",cover="forest"),
                            "0201":dict(terrain="mountains",cover="forest")},stock={},lines={},
                     sites={"a":dict(at="0101",type="tower",known=True),
                            "b":dict(at="0101",type="city",known=False,priority=1)})
        def uses(data):
            text = render.svg(cfg,data,pack)
            return re.findall(r'href="#hm-p-([^"]+)" transform=',text)
        public = uses(project.public_world(world))
        self.assertEqual([k.split("-")[0] for k in public], ["forest","tower","mountains"])
        world["sites"]["b"]["known"] = True
        updated = uses(project.public_world(world))
        self.assertTrue(updated[1].startswith("city"))
        self.assertEqual(public[::2],updated[::2])

    def test_family_contract(self):
        folder = self.out / "ridge"
        folder.mkdir()
        family = dict(primary="p.svg", variants=["a.svg"], rare=["r.svg"])
        for fn in ("p.svg", "a.svg", "r.svg", "R.svg"):
            (folder / fn).write_bytes(ART)
        manifest = folder / "pack.json"
        def load(value, schema=3):
            manifest.write_text(json.dumps(dict(name="ridge", schema=schema,
                                                symbols={"sea": value, "lake": None})))
            return render.resolve_pack(folder)
        pack = load(family)
        self.assertIsNone(pack["drawings"]["lake"])
        self.assertEqual(pack["drawings"]["sea"][0], "p.svg")
        self.assertEqual(pack["native"], "rgb")
        for bad in ({"primary":"p.svg"}, {}, dict(variants=["a.svg"]),
                    *(family | change for change in [
                        dict(variants=[]), dict(variants=[None]), dict(rare=[]), dict(variants="p.svg"),
                        dict(rare=["a.svg"]), dict(variants=["p.svg"]), dict(variants=["a.svg","a.svg"]),
                        dict(rare=["R.svg","r.svg"]), dict(rare=["../r.svg"]), dict(rare=["lost.svg"]),
                        dict(rare_one_in=True), dict(rare_one_in=63), dict(rare_one_in=256.0), dict(foo=1)]),
                    dict(primary="p.svg",variants=["a.svg"],rare_one_in=256)):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                load(bad)
        with self.assertRaises(ValueError):
            load(family, 2)
        long_name = "x"*252+".svg"
        archive(self.out/"long.zip", [("ridge/pack.json",json.dumps(dict(schema=3,name="ridge",
                symbols={"sea":dict(primary="p.svg",rare=[long_name])}))),
                ("ridge/p.svg",ART),("ridge/"+long_name,ART)])
        with self.assertRaises(ValueError):
            render.resolve_pack(self.out/"long.zip")
        for fragment in ("", "<path/>", '<circle r="-10"/>', '<path d="15"/>'):
            (folder/"r.svg").write_text('<svg viewBox="0 0 5 5">'+fragment+'</svg>')
            with self.assertRaises(ValueError):
                load(family)
        (folder/"r.svg").write_text('<svg viewBox="0 0 5 5"><script/></svg>')
        with self.assertRaises(ValueError):
            load(family)
        self.cli("1", "1", "symbols=ridge", "glyph_variants=off", "dry_run=true", ok=False)
        self.cli("1", "1", "glyph_variants=always", "dry_run=true", ok=False)

    def test_family_zip_limit(self):
        path = self.out/"ridge.zip"
        for count in (255, 256):
            names = [f"f{x}.svg" for x in range(count)]
            family = dict(primary=names[0],variants=names[1:])
            doc = PACK | dict(schema=3, symbols={"hills":family})
            archive(path, [("ridge/pack.json",json.dumps(doc))]+[("ridge/"+n,ART) for n in names])
            if count == 255:
                self.assertEqual(render.resolve_pack(path)["counts"]["ordinary_variants"], 254)
            else:
                with self.assertRaises(ValueError):
                    render.resolve_pack(path)

    def test_variant_selection(self):
        vectors = json.loads((ROOT/"references/glyph-vectors.json").read_text())
        for v in vectors:
            self.assertEqual(render._roll(v["seed"],v["address"],v["feature"],v["purpose"],v["bound"]),
                             v["index"])
        family = (["p","a","b"], ["r"], 256)
        more = (family[0], ["r","s"], 256)
        rare = set()
        seen = set()
        for i in range(20000):
            seed = str(i)
            def pick(mode, data=family):
                return render._choose(data,mode,seed,"0101","sea")
            token, drawing = pick("auto")
            self.assertEqual(pick("off"), ("sea","p"))
            self.assertEqual(drawing=="r", pick("auto",more)[1] in ("r","s"))
            self.assertIn(pick("ordinary")[1], family[0])
            if drawing=="r":
                rare.add(i)
            else:
                self.assertEqual((token,drawing),pick("ordinary"))
            seen.add(drawing)
        self.assertEqual(seen,set("pabr"))
        self.assertTrue(45 <= len(rare) <= 115,len(rare))

    def test_family_render_and_portability(self):
        path = self.out/"ridge.zip"
        png = BytesIO()
        Image.new("RGBA",(7,6),(160,90,12,85)).save(png,format="PNG")
        sea = dict(primary="sea.svg", variants=["wave.png"], rare=["whale.svg"], rare_one_in=64)
        tower = dict(primary="tower.svg",variants=["keep.svg"])
        doc = PACK | dict(schema=3,symbols=dict(sea=sea, tower=tower))
        archive(path, [("ridge/pack.json", json.dumps(doc)), ("ridge/wave.png",png.getvalue()),
                       ("ridge/license.txt","kept")]+[("ridge/"+fn+".svg",ART)
                       for fn in ("sea","whale","tower","keep")])
        pack = render.resolve_pack(path)
        cfg = dict(hexmap.DEFAULTS,seed="repeat",width=30,height=20)
        cells = {f"{i:02}{j:02}":{"terrain":"sea"} for i in range(1,31) for j in range(1,21)}
        world = dict(hexes=cells,sites={},stock={},lines={})
        def selects(options, data):
            svg = render.svg(cfg | options,data,pack)
            root = ET.fromstring(svg)
            ids = [node.get("id") for node in root.iter() if node.get("id")]
            self.assertEqual(len(set(ids)),len(ids))
            return re.findall(r'href="#hm-[rp]-(sea[^"]*)"',svg)
        chosen = selects({},world)
        self.assertEqual(set(chosen),{"sea","sea-v1","sea-r1"})
        self.assertEqual(selects({"view":"player","palette":"greyscale","orientation":"pointy-top"},
                                 dict(world,hexes=dict(reversed(list(cells.items()))))),chosen)
        self.assertEqual(set(selects({"glyph_variants":"off"},world)),{"sea"})
        self.assertEqual(set(selects({"glyph_variants":"ordinary"},world)),{"sea","sea-v1"})
        private = dict(world,sites={"s":dict(type="tower",at="0101",known=False)})
        self.assertEqual(selects({},private),chosen)
        self.assertEqual(render.svg(cfg,project.public_world(private),pack),
                         render.svg(cfg,project.public_world(world),pack))
        receipt = self.cli("6","5","name=home","symbols=ridge.zip","seed=secret-seed",
                           "water=1","glyph_variants=ordinary","output=repo","palette=greyscale")
        self.assertEqual((receipt["schema"],receipt["pack_schema"]),(2,3))
        path.unlink()
        src = self.out/"home"
        self.assertEqual(json.loads((src/"symbols/pack.json").read_text()),doc)
        self.assertEqual((src/"symbols/license.txt").read_text(),"kept")
        with Image.open(src/"symbols/wave.png") as im:
            self.assertEqual(im.getpixel((0,0)),(160,90,12,85))
        self.assertEqual(json.loads((src/"exports/build.json").read_text())["glyph_variants"],"ordinary")
        offline = src/"skills/hexmap/scripts/hexmap.py"
        subprocess.run([sys.executable,offline,"edit","source=home","output=svg"],
                       cwd=self.out,check=True,capture_output=True)
        self.assertEqual((src/"exports/referee.svg").read_bytes(),(self.out/"home-referee.svg").read_bytes())
        public = self.cli("edit","source=home","output=svg,html","view=player")
        self.assertNotIn("seed",public)
        for file in self.out.glob("player-map.*"):
            self.assertNotIn(b"secret-seed",file.read_bytes())
        self.cli("edit","source=home","copy_as=two","glyph_variants=off")
        self.assertEqual(self.cli("edit","source=two","output=svg","dry_run=true")["glyph_variants"],"off")
        self.assertEqual(self.cli("edit","source=two","symbols=bw1981","output=svg","dry_run=true")["glyph_variants"],"auto")
        self.cli("edit","source=home","regenerate=geography","glyph_variants=off","output=svg")
        self.assertEqual(json.loads((src/"map.json").read_text())["settings"]["glyph_variants"],"ordinary")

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
        listing = self.cli("--list-symbols")
        self.assertEqual(listing["version"], hexmap.VERSION)
        self.assertEqual([p["name"] for p in listing["packs"]], list(render.bundled_names()))
        inventory = {p["name"]:p for p in listing["packs"]}
        for name in ("bw1981", "color1991", "liguo1072"):
            with self.subTest(name=name):
                with ZipFile(ROOT/"assets"/"packs"/(name+".zip")) as z:
                    symbols = json.loads(z.read(name+"/pack.json"))["symbols"]
                self.assertEqual(set(symbols), standard if name == "bw1981" else standard | extras)
                blank = {"sea", "lake", "plains", "desert"} if name == "color1991" else set()
                self.assertEqual({k for k,v in symbols.items() if v is None}, blank)
                self.assertEqual(inventory[name]["drawings"], len(symbols)-len(blank))
                self.assertEqual(set(inventory[name]["sites"]), set(symbols)-project.TERRAIN)
                self.assertEqual(inventory[name]["palette"], "greyscale" if name=="bw1981" else "rgb")
                render.validate_pack(render.resolve_pack(name))
        self.assertEqual(list(self.out.iterdir()), [])

    def test_discovery(self):
        packs = self.out/"packs"
        shutil.copytree(render.ASSETS/"packs", packs)
        names = render.bundled_names()
        archive(packs/"ridge.zip", [("ridge/pack.json", json.dumps(PACK)), ("ridge/spire.svg", ART)])
        with patch.object(render, "ASSETS", self.out):
            self.assertEqual(render.bundled_names(), tuple(sorted((*names, "ridge"))))
            resolved = render.resolve_pack("ridge")
            self.assertEqual(resolved["name"], "ridge")
            self.assertEqual(resolved["drawings"]["tower"], ("spire.svg", ART))
            self.assertEqual(resolved["drawings"]["hills"], render.resolve_pack("bw1981")["drawings"]["hills"])
            (packs/"ridge.zip").rename(packs/"bx1981.zip")
            with self.assertRaises(ValueError):
                render.bundled_names()

    def test_invalid_archive_entries(self):
        path = self.out/"custom.zip"
        manifest = ("ridge/pack.json", json.dumps(PACK))
        drawing = ("ridge/spire.svg", ART)
        good = [manifest, drawing]
        for invalid in ("/ridge/spire.svg", "../spire.svg", "ridge/../spire.svg", "ridge/./spire.svg",
                        "ridge//spire.svg", "ridge\\spire.svg", "C:/ridge/spire.svg", "other/spire.svg",
                        "ridge/more/spire.svg", "ridge/extra.svg", "ridge/nested.zip", "ridge/license.txt.exe"):
            with self.subTest(member=invalid):
                archive(path, good + [(invalid, ART)])
                with self.assertRaises(ValueError):
                    render.resolve_pack(path)
        collision = PACK | {"symbols":{"tower":"spire.svg", "inn":"Spire.svg"}}
        for members in ([], [manifest], [drawing], [("pack.json", manifest[1]), ("spire.svg", ART)],
                        [("ridge/pack.json", json.dumps(PACK | {"name":"other"})), drawing],
                        [("ridge/pack.json", json.dumps(collision)), drawing, ("ridge/Spire.svg", ART)],
                        good + [("other/pack.json", manifest[1])], good + [("ridge/license.txt", "x"*65537)],
                        good + [(f"ridge/extra{i}.svg", ART) for i in range(31)]):
            with self.subTest(count=len(members)):
                archive(path, members)
                with self.assertRaises(ValueError):
                    render.resolve_pack(path)
        for duplicate in good:
            with self.assertWarns(UserWarning):
                archive(path, good + [duplicate])
            with self.assertRaises(ValueError):
                render.resolve_pack(path)
        for mode in (0o120777, 0o010600):
            info = ZipInfo(drawing[0])
            info.create_system = 3
            info.external_attr = mode << 16
            archive(path, [manifest, (info, ART)])
            with self.assertRaises(ValueError):
                render.resolve_pack(path)
        self.assertEqual(list(self.out.iterdir()), [path])

    def test_archive_limits(self):
        path = self.out/"custom.zip"
        body = ART.ljust(4*1024*1024)
        manifest = ("ridge/pack.json", json.dumps(PACK).ljust(65536))
        archive(path, [manifest, ("ridge/spire.svg", body)])
        render.resolve_pack(path)
        for spec, art in ((manifest[1]+" ", ART), (manifest[1], body+b" ")):
            archive(path, [(manifest[0], spec), ("ridge/spire.svg", art)])
            with self.assertRaises(ValueError):
                render.resolve_pack(path)
        for method, count in ((ZIP_STORED, 4), (ZIP_DEFLATED, 8)):
            symbols = {k:k+".svg" for k in sorted(project.TERRAIN)[:count]}
            archive(path, [(manifest[0], json.dumps(PACK | {"symbols":symbols}))] +
                    [("ridge/"+filename, body) for filename in symbols.values()], method)
            with self.assertRaises(ValueError):
                render.resolve_pack(path)

    def test_archive_integrity_and_preflight(self):
        path = self.out/"custom.zip"
        members = [("ridge/pack.json", json.dumps(PACK)), ("ridge/spire.svg", ART)]
        archive(path, members, ZIP_STORED)
        original = path.read_bytes()
        self.cli("1", "1", "symbols=custom.zip", "dry_run=true")
        encrypted = bytearray(original)
        for signature, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            encrypted[original.index(signature)+offset] |= 1
        archive(path, members, ZIP_BZIP2)
        unsupported = path.read_bytes()
        archive(path, [members[0], ("ridge/spire.svg", ART.replace(b"<circle", b"<script"))])
        for label, invalid in (("unused script", path.read_bytes()), ("crc", original.replace(b"#d42", b"#a42")),
                               ("truncated", original[:-10]), ("encrypted", encrypted), ("method", unsupported)):
            with self.subTest(issue=label):
                path.write_bytes(invalid)
                self.assertIn("error", self.cli("1", "1", "symbols=custom.zip", "dry_run=true", ok=False))
                self.assertEqual(list(self.out.iterdir()), [path])
        self.assertIn("error", self.cli("1", "1", "symbols=custom.zip", "output=repo", ok=False))
        self.assertEqual(list(self.out.iterdir()), [path])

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
        self.assertEqual(bw["drawings"]["forest"],render.resolve_pack("bw1981")["drawings"]["forest"])
        manifest.write_text(json.dumps({"schema":2,"base":"color1991","symbols":{"forest":None},
                                        "style":{"fills":{"hills":"#abc"}}}))
        custom = render.resolve_pack(folder)
        self.assertEqual(custom["style"]["fills"]["plains"],"#96c864")
        self.assertEqual(custom["style"]["fills"]["hills"],"#abc")
        self.assertIsNone(custom["drawings"]["forest"])
        manifest.write_text(json.dumps(legacy | {"schema":2}))
        self.assertEqual(render.resolve_pack(folder)["native"], "rgb")
        for size,alpha in [((3,3),255), ((2049,1),128)]:
            Image.new("RGBA",size,(0,0,0,alpha)).save(path)
            with self.assertRaises(ValueError):
                render.resolve_pack(folder)
        path.unlink()
        real = self.out/"real.png"
        Image.new("RGBA",(3,3),(90,100,110,80)).save(real)
        path.symlink_to(real)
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
        for pack in render.bundled_names():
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
        manifest = {"schema":2, "name":"custom-pack", "base":"bw1981",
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
        notices = {"license.txt":b"Test license\r\n", "provenance.txt":b"Original drawings.\n"}
        for name, data in notices.items():
            (source/name).write_bytes(data)
        package = self.out/"renamed.zip"
        archive(package, [("custom-pack/"+p.name, p.read_bytes()) for p in sorted(source.iterdir())])
        packed = package.read_bytes()
        site = [{"op":"add-site","at":"0101","id":"lookout","type":"tower","known":True}]
        opts = ("1", "1", "biome=plains", "water=0", "seed=test", "changes="+json.dumps(site))
        for kind, pack in (("folder", "custom-pack"), ("archive", "renamed.zip")):
            self.cli(*opts, "symbols="+pack, "destination="+kind, "output=svg,html,png,jpg")
        for path in (self.out/"folder").iterdir():
            self.assertEqual(path.read_bytes(), (self.out/"archive"/path.name).read_bytes())
        self.cli(*opts, "symbols=renamed.zip", "name=camp", "palette=greyscale", "output=repo")
        self.assertEqual(package.read_bytes(), packed)
        package.unlink()
        local = self.out/"camp"/"symbols"
        for name, data in notices.items():
            self.assertEqual((local/name).read_bytes(), data)
        self.assertNotIn("renamed.zip", (local.parent/"map.json").read_text())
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
