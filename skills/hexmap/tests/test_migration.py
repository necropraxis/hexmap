"""Campaign compatibility, privacy and reproducibility across upgrades."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import geography
import hexmap
import project
import render
import stocking


def snapshot(path):
    return {str(p.relative_to(path)):sha256(p.read_bytes()).hexdigest()
            for p in path.rglob("*") if p.is_file()}


class Campaigns(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)

    def call(self, *args, ok=True, package=ROOT):
        p = subprocess.run([sys.executable, "-B", package/"scripts/hexmap.py", *args],
                           cwd=self.out, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0 if ok else 2, p.stdout + p.stderr)
        return json.loads(p.stdout if ok else p.stderr)

    def legacy(self):
        src = self.out/"old"
        src.mkdir()
        cfg = hexmap.DEFAULTS | dict(width=12, height=10, water=.2, seed="alder-7",
                                     hex_px=64, stocking="bx", palette="greyscale", symbols="bx1981")
        cfg.pop("view")
        cfg.pop("glyph_variants")
        cfg.pop("stocking_grammar",None)
        cells, lines = geography.generate(cfg)
        stock, sites = stocking.generate(cfg, cells)
        base = dict(hexes=cells,lines=lines,stock=stock,sites=sites)
        self.assertEqual(sha256(project.as_bytes(base)).hexdigest(),
                         "e8a614689cc8780c7853c4eafe2b1103f5c7cb76d0959c413e3e66ba4fe45904")
        doc = dict(schema=1,name="old",created_with="0.1.0",generated_with="0.1.0",
                   settings=cfg,base=base)
        (src/"map.json").write_bytes(project.as_bytes(doc))
        (src/"edits.json").write_bytes(project.as_bytes({key:{} for key in base}))
        (src/"key.md").write_bytes(b"## 0103 Bell\r\n\r\nKEEP-SECRET\r\n")
        (src/"play.md").write_bytes(b"Day 1 at 1106.\r\n")
        return src, doc

    def test_golden(self):
        src,doc = self.legacy()
        drawings = render.resolve_pack("bw1981")["drawings"]
        ink = b"".join(data for name, data in sorted(drawings.values()))
        self.assertEqual(sha256(ink).hexdigest(),
            "a025b82f38337059dc3e946171a079a2c460c4a05e58ac8258be234db4abcd83")
        before = snapshot(src)
        for view,expected in [
            ("referee","d447a40b278c2e003b53a6795e5f0bebd53c0239d1c90edc47cb53afebd8db0e"),
            ("player","070b5cb4077aa1faa933b9faea1c2f13d95f8b78a6b5cf7d4206d5c8196ec6f8")]:
            r = self.call("edit","source=old","output=svg","symbols=bx1981","hex_px=150","view="+view)
            self.assertIn("bw1981",str(r["warnings"]))
            f = self.out/r["artifacts"][0]["path"]
            self.assertEqual(sha256(f.read_bytes()).hexdigest(),expected)
        self.assertEqual(before,snapshot(src))

    def test_copy(self):
        src,doc = self.legacy()
        (src/"diary.txt").write_text("private")
        before = snapshot(src)
        args = ("edit","source=old","copy_as=new","symbols=color1991","output=repo")
        self.call(*args,"dry_run=true")
        self.assertFalse((self.out/"new").exists())
        res = self.call(*args)
        self.assertIn("diary.txt",str(res["warnings"]))
        new = self.out/"new"
        m = json.loads((new/"map.json").read_text())
        self.assertEqual(m["schema"],2)
        self.assertEqual(m["generated_with"],"0.1.0")
        self.assertEqual(m["base"], doc["base"])
        for file in ("play.md","key.md","edits.json"):
            self.assertEqual((src/file).read_bytes(),(new/file).read_bytes())
        self.assertEqual(m["settings"]["palette"],"auto")
        self.assertEqual(before,snapshot(src))
        self.call(*args,ok=False)
        self.call("edit","source=old","symbols=color1991","output=repo",ok=False)
        self.call("edit","source=old","copy_as=bad","regenerate=stocking",ok=False)
        self.call("edit","source=old","copy_as=bad","destination=old",ok=False)
        self.assertEqual(before,snapshot(src))
        self.call("edit","source=new","regenerate=stocking","stocking_grammar=wilderness",
                  "output=repo",package=new/"skills/hexmap")
        regen = json.loads((new/"map.json").read_text())
        for a in ("0103","1106"):
            self.assertEqual(regen["base"]["stock"][a],doc["base"]["stock"][a])
        self.assertEqual(regen["base"]["sites"],doc["base"]["sites"])
        self.assertNotEqual(regen["base"]["stock"],doc["base"]["stock"])
        self.assertEqual(before,snapshot(src))

    def test_old_write(self):
        src,_ = self.legacy()
        args=("edit","source=old","regenerate=stocking","output=repo")
        self.call(*args,"stocking_grammar=wilderness",ok=False)
        self.call(*args,"stocking_seed=new")
        doc=json.loads((src/"map.json").read_text())
        self.assertEqual(doc["schema"],1)
        self.assertEqual(doc["settings"]["symbols"],"bx1981")
        self.assertNotIn("stocking_grammar",doc["settings"])
        self.assertNotIn("glyph_variants", doc["settings"])
        self.assertEqual(doc["settings"]["palette"],"greyscale")

    def test_snapshot_and_public(self):
        rules = {k:["NEVER-PUBLISH #site#"] for k in
                 ("lair","hazard","trick","settlement","cache","reward")}
        f=self.out/"secret.json"
        f.write_text(json.dumps({"schema":1,"rules":rules}))
        args=("5","5","stocking=bx","seed=cedar-37","water=0","output=repo","hex_px=64")
        self.call(*args,"name=classic")
        self.call(*args,"name=custom","stocking_grammar=./secret.json")
        f.unlink()
        src=self.out/"custom"
        before=(src/"map.json").read_bytes()
        self.assertNotIn(b"secret.json",before)
        self.assertIn(b"NEVER-PUBLISH",before)
        self.call("edit","source=custom","regenerate=stocking","output=repo",package=src/"skills/hexmap")
        self.assertEqual((src/"map.json").read_bytes(),before)
        for ext in ("svg","html"):
            file="exports/player."+ext
            content=(src/file).read_bytes()
            self.assertNotIn(b"NEVER-PUBLISH",content)
            self.assertEqual(content,(self.out/"classic"/file).read_bytes())
        self.call("edit","source=custom","stocking_grammar=classic","output=svg",ok=False)
        self.call("edit","source=custom","stocking=none","regenerate=stocking","output=repo")
        self.assertNotIn("grammar",json.loads((src/"map.json").read_text()))

    def test_rejections(self):
        src, doc=self.legacy()
        doc["schema"]=17
        (src/"map.json").write_text(json.dumps(doc))
        self.call("edit","source=old","output=svg",ok=False)
        for a in ("copy_as=fail","stocking_grammar=wilderness","palette=purple"):
            self.call(a,"dry_run=true",ok=False)

    def test_preflight(self):
        src, _ = self.legacy()
        (self.out/"dangling").symlink_to(self.out/"missing")
        for dest in ("dangling", "dangling/maps", "old/play.md/maps"):
            self.call("1", "2", "output=svg", "destination="+dest, "dry_run=true", ok=False)
        for text in ("## 0101\n## 0101\n", "## 9999\n"):
            (src/"key.md").write_text(text)
            args = ("edit", "source=old", "output=html")
            self.call(*args, "dry_run=true", ok=False)
            self.call(*args, ok=False)
            self.call(*args, "view=player", "dry_run=true")

    def test_failed_copy(self):
        src, _ = self.legacy()
        before = snapshot(src)
        with patch.object(project, "bundle", side_effect=OSError("copy interrupted")):
            with self.assertRaisesRegex(OSError, "copy interrupted"):
                hexmap.request(dict(action="edit", source=str(src), copy_as="new"))
        self.assertEqual(before, snapshot(src))
        self.assertEqual(list(self.out.iterdir()), [src])

    def test_palette_precedence(self):
        src, _ = self.legacy()
        self.call("edit", "source=old", "copy_as=atlas", "symbols=color1991", "palette=greyscale")
        atlas = self.out/"atlas"
        saved = (atlas/"map.json").read_bytes()
        for source, options, expected in [
            ("old", [], "greyscale"),
            ("old", ["symbols=color1991"], "rgb"),
            ("old", ["symbols=color1991", "palette=greyscale"], "greyscale"),
            ("atlas", [], "greyscale"),
            ("atlas", ["symbols=color1991"], "greyscale"),
            ("atlas", ["palette=auto"], "rgb"),
            ("atlas", ["symbols=liguo1072"], "rgb"),
            ("atlas", ["symbols=liguo1072", "palette=greyscale"], "greyscale"),
        ]:
            with self.subTest(source=source, options=options):
                result = self.call("edit", "source="+source, "output=svg", *options)
                self.assertEqual(result["palette"], expected)
        self.call("edit", "source=atlas", "output=repo", "palette=auto", "hex_px=90")
        self.assertEqual((atlas/"map.json").read_bytes(), saved)
        result = self.call("edit", "source=atlas", "output=repo")
        self.assertEqual(result["pixels"], hexmap.request(dict(
            action="edit", source=str(src), output=["svg"], dry_run=True))["pixels"])
        self.assertEqual(result["palette"], "greyscale")

    def test_boundaries(self):
        allowed = {
            "hexmap": {"geography", "stocking", "project", "render"},
            "project": {"grid", "render"},
            "stocking": {"grid", "grammar"},
            "geography": {"grid"},
            "render": {"grid"},
            "grammar": set(),
            "grid": set(),
        }
        sources = {p.stem:p for p in (ROOT/"scripts").glob("*.py")}
        self.assertEqual(sources.keys(), allowed.keys())
        for name, path in sources.items():
            with self.subTest(module=name):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                imports = {}
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for item in node.names:
                            if item.name in sources:
                                imports[item.asname or item.name] = item.name
                    if isinstance(node, ast.ImportFrom) and node.module in sources:
                        self.assertIn(node.module, allowed[name])
                        self.assertTrue(all(not item.name.startswith("_") for item in node.names))
                self.assertLessEqual(set(imports.values()), allowed[name])
                for node in ast.walk(tree):
                    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                        if node.value.id in imports:
                            self.assertFalse(node.attr.startswith("_"), node.attr)
