"""Reproducible terrain, drainage and reduced reference data."""

from io import BytesIO
import json
from pathlib import Path
import sys
import unittest

from PIL import Image, PngImagePlugin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from geography import generate, reference_field
from grid import addresses, neighbors

BASE = dict(width=24, height=16, orientation="flat-top", seed="terrain", hex_px=150,
            geography="realistic", climate="temperate", relief="mixed", water=.25)


class Geography(unittest.TestCase):
    def test_water_and_rivers(self):
        for orientation in ("flat-top", "pointy-top"):
            for mode in ("realistic", "tectonic", "islands"):
                with self.subTest(orientation=orientation, mode=mode):
                    cfg = dict(BASE, orientation=orientation, geography=mode)
                    cells, lines = generate(cfg)
                    self.assertEqual((cells, lines), generate(dict(cfg, hex_px=72)))
                    self.assertEqual(set(cells), set(addresses(cfg)))
                    water = {a for a, h in cells.items() if h["terrain"] in ("sea", "lake")}
                    self.assertEqual(len(water), 96)
                    self.assertTrue(lines)
                    downstream = {}
                    for river in lines.values():
                        path = river["path"]
                        self.assertGreaterEqual(len(path), 2)
                        for a, b in zip(path, path[1:]):
                            self.assertIn(b, neighbors(a, cfg))
                            self.assertNotIn(a, downstream)
                            downstream[a] = b
                    for a in downstream:
                        seen = set()
                        while a in downstream:
                            self.assertNotIn(a, seen)
                            seen.add(a)
                            a = downstream[a]
                        self.assertTrue(a in water or len(neighbors(a, cfg)) < 6)

    def test_biome_and_extremes(self):
        cells, _ = generate(dict(BASE, geography="biome", biome="forest"))
        self.assertGreaterEqual(sum(h["terrain"] == "forest" for h in cells.values()), .68 * 288)
        for fraction, terrain in ((0, "forest"), (1, "sea")):
            cfg = dict(BASE, width=1, height=1, geography="biome", biome="forest", water=fraction)
            self.assertEqual(generate(cfg), ({"0101": {"terrain": terrain}}, {}))

    def test_reference_round_trip(self):
        cfg = dict(BASE, geography="reference", water=.5, strength=1, invert=False, fit="cover")
        image = Image.new("L", (64, 64), 0)
        image.paste(255, (32, 0, 64, 64))
        info = PngImagePlugin.PngInfo()
        info.add_text("Comment", "discard-me")
        with BytesIO() as source:
            image.save(source, "PNG", pnginfo=info)
            field = reference_field(source, cfg)
            padded = reference_field(source, dict(cfg, fit="contain"))
        self.assertLess(len(padded), len(field))
        self.assertNotIn("discard-me", json.dumps(field))
        cells, _ = generate(cfg, json.loads(json.dumps(field)))
        reverse, _ = generate(dict(cfg, invert=True), field)
        self.assertEqual(cells["0308"]["terrain"], "sea")
        self.assertEqual(reverse["2208"]["terrain"], "sea")
        self.assertNotEqual(cells["0308"], reverse["0308"])
        self.assertEqual(generate(dict(cfg, strength=0), field),
                         generate(dict(cfg, geography="realistic")))
        with self.assertRaises(ValueError):
            generate(cfg, {"0101": [0, 300, 0]})
