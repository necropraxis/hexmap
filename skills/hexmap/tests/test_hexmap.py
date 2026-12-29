"""Run with python3 -B -m unittest discover -s tests."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import grid
import hexmap


class Maps(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def run_cli(self, *args, ok=True):
        p = subprocess.run([sys.executable, "-B", ROOT / "scripts/hexmap.py", *args],
                           cwd=self.out, capture_output=True, text=True)
        self.assertEqual(p.returncode == 0, ok, p.stdout + p.stderr)
        return json.loads(p.stdout if ok else p.stderr)

    def test_grid(self):
        c = dict(hexmap.DEFAULTS)
        self.assertEqual(len(list(grid.addresses(c))), 1802)
        self.assertEqual(grid.neighbors("0302", c), ["0301","0401","0402","0303","0202","0201"])
        self.assertEqual(grid.dimensions(c), (7079, 5325))
        c["orientation"] = "pointy-top"
        self.assertEqual(set(grid.neighbors("0302", c)), {"0402","0403","0303","0202","0301","0401"})
        for orientation in ("flat-top", "pointy-top"):
            c.update(width=5, height=6, orientation=orientation)
            for a in grid.addresses(c):
                for b in grid.neighbors(a, c):
                    self.assertIn(a, grid.neighbors(b, c))
                    self.assertEqual(grid.distance(a, b, c), 1)

    def test_invalid(self):
        for args in [["100", "5"],["3w"],["ref"],["view=fog"],["edit"],
                     ["geography=ref"],["6w","4h","height=3"],["bogus=3"]]:
            self.run_cli(*args, ok=False)
        self.assertFalse(list(self.out.iterdir()))

    def test_project(self):
        self.run_cli("6w", "5h", "seed=42", "name=coast", "output=repo", "hex_px=72")
        project = self.out / "coast"
        embedded = project / "skills/hexmap"
        for relative in ("SKILL.md","scripts/hexmap.py","scripts/grammar.py","assets/packs/bw1981.zip",
                         "assets/packs/color1991.zip","assets/packs/liguo1072.zip","references/grammar.md",
                         "assets/stocking/wilderness.json","agents/openai.yaml","assets/icon.svg"):
            self.assertEqual((ROOT/relative).read_bytes(),(embedded/relative).read_bytes())
        original = (project / "map.json").read_bytes()
        self.assertEqual((project / "CODE_DISCIPLINE.md").read_bytes(),
                         (ROOT / "assets/templates/CODE_DISCIPLINE.md").read_bytes())
        key = project / "key.md"
        key.write_text("## 0302\n\nPRIVATE-KEY\n")
        self.run_cli("edit","source=coast","view=pc","output=svg,html","destination=before")
        change = [{"op":"add-site","id":"secret","at":"0302","type":"tower",
                   "access":"hidden","label":"PRIVATE-TOWER"}]
        self.run_cli("edit","source=coast","changes="+json.dumps(change),"output=repo")
        self.assertEqual(original, (project / "map.json").read_bytes())
        self.run_cli("edit","source=coast","view=player","output=svg,html","destination=after")
        for ext in ("svg","html"):
            before = next((self.out/"before").glob("*."+ext)).read_bytes()
            after = next((self.out/"after").glob("*."+ext)).read_bytes()
            self.assertEqual(before, after)
            self.assertNotIn(b"PRIVATE", after)
        self.assertIn("PRIVATE-KEY", key.read_text())
        self.assertIn("secret", json.loads((project/"edits.json").read_text())["sites"])
        result = self.run_cli("edit","source=coast","changes="+json.dumps(change),ok=False)
        self.assertIn("error", result)

    def test_repeat(self):
        self.run_cli("5", "6", "pointy", "seed=stable", "output=svg", "destination=one")
        self.run_cli("5w", "6h", "orientation=pointy-top", "seed=stable", "output=svg", "destination=two")
        a, b = [next((self.out / d).glob("*.svg")).read_bytes() for d in ("one","two")]
        self.assertEqual(a,b)


    def test_edits_and_reroll(self):
        self.run_cli("6w","6h","water=0","stocking=bx","name=ridgeline","seed=1","hex_px=72","output=repo")
        project = self.out / "ridgeline"
        key = project / "key.md"
        key.write_text("## 0302 Ridge\n\nThe flint is blue.\n")
        play = project / "play.md"
        play.write_text("- Day 1 | 0402 | Went east.\n")
        snapshot = json.loads((project / "map.json").read_text())
        changes = [
            {"op":"set-hex","at":["0101","0102"],"terrain":"forest"},
            {"op":"add-line","id":"ford","type":"road","path":["0101","0102"],"known":True},
            {"op":"add-site","at":"0302","type":"tower","access":"hidden",
             "id":"watch","priority":20,"label":"High Watch","note":"vault below"}
        ]
        self.run_cli("edit","source=ridgeline","output=repo","changes="+json.dumps(changes))
        player = project/"exports/player.html"
        self.assertNotIn("High Watch",player.read_text())
        reveal = [{"op":"set-site","id":"watch","known":True}]
        self.run_cli("edit","source=ridgeline","output=repo","changes="+json.dumps(reveal))
        self.assertIn("High Watch", player.read_text())
        self.assertNotIn("vault below",player.read_text())
        self.run_cli("edit","source=ridgeline","output=repo","regenerate=stocking","stocking_seed=2")
        updated = json.loads((project / "map.json").read_text())
        self.assertEqual(snapshot["base"]["hexes"],updated["base"]["hexes"])
        for a in ("0302","0402"):
            self.assertEqual(snapshot["base"]["stock"].get(a),updated["base"]["stock"].get(a))
        self.assertIn("High Watch",player.read_text())
        self.assertIn("flint",key.read_text())
        self.assertIn("east",play.read_text())
        before = (project/"edits.json").read_bytes()
        self.run_cli("edit","source=ridgeline",'changes=[{"op":"set-line","id":"ford","path":["0101","0606"]}]',ok=False)
        self.assertEqual(before,(project/"edits.json").read_bytes())

    def test_cli_options(self):
        self.assertEqual(hexmap.prepare({"kind":"ref","geography":"ref","reference_image":"sample.png"})["view"],"referee")
        self.assertEqual(hexmap.cli(["4","5","output=image,png,jpeg","b52"])["output"],["png","jpg"])
        dry = self.run_cli("dry_run=true")
        self.assertEqual(dry["hexes"],1802)
        self.assertEqual(dry["output"],["png","repo"])
        self.assertFalse(list(self.out.iterdir()))

    def test_offline_export(self):
        request = {"width":4,"height":5,"view":"pc","hex_px":80,"output":["svg","html","jpg","png"],
                   "changes":[{"op":"add-site","at":"0102","id":"keep","type":"stronghold",
                               "known":True,"label":"</script>","note":"private contents"}]}
        (self.out/"input.json").write_text(json.dumps(request))
        receipt = self.run_cli("--request","input.json")
        self.assertEqual(len(receipt["artifacts"]),4)
        self.assertNotIn("seed",receipt)
        page = (self.out/"player-map.html").read_text()
        self.assertNotIn("private contents",page)
        self.assertEqual(page.count("</script>"),2)
        self.assertIn("default-src 'none'",page)
        from PIL import Image
        for suffix in ("jpg","png"):
            with Image.open(self.out/("player-map."+suffix)) as im:
                self.assertEqual(im.mode,"L")
                self.assertEqual(im.size,tuple(receipt["pixels"]))
                self.assertGreater(im.getextrema()[1],200)
                self.assertGreater(sum(im.histogram()[210:]),im.width*im.height*.55)
