"""Grid boundaries, stocking invariants and reproducible edits."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import grid
import stocking


class Wilderness(unittest.TestCase):
    def test_grid_limits(self):
        cfg = dict(width=1, height=1, hex_px=150, orientation="flat-top")
        for orientation, size, steps in [("flat-top", (324, 300), 4),
                                         ("pointy-top", (300, 324), 5)]:
            cfg.update(orientation=orientation, width=1, height=1)
            self.assertEqual(grid.dimensions(cfg), size)
            self.assertEqual(grid.neighbors("0101", cfg), [])
            for bad in ["0001", "0100", "0102", "101", 101, "1e10"]:
                with self.assertRaises(ValueError):
                    grid.center(bad, cfg)
            cfg.update(width=99, height=99)
            self.assertEqual(grid.distance("0101", "0502", cfg), steps)
            self.assertEqual(grid.neighbors("0101", cfg), ["0201", "0102"])
            self.assertEqual(list(grid.addresses(cfg))[-1], "9999")

    def test_stocking_locality(self):
        cfg = dict(width=12, height=12, seed="local", stocking="none")
        hexes = {a: {"terrain": "hills"} for a in grid.addresses(cfg)}
        self.assertEqual(stocking.generate(cfg, hexes), ({}, {}))
        cfg["stocking"] = "bx"
        stock, sites = stocking.generate(cfg, hexes)
        self.assertEqual({e["result"] for e in stock.values()}, {"lair", "hazard", "special", "empty"})
        self.assertTrue(all(not s["known"] for s in sites.values()))
        self.assertTrue(any(s["type"] == "stronghold" for s in sites.values()))
        self.assertTrue(any(s["type"] == "outpost" for s in sites.values()))
        self.assertEqual(stocking.generate(dict(cfg, seed="other", stocking_seed="local"), hexes),
                         (stock, sites))
        flooded = {"0101": {"terrain": "sea"}, "0502": {"terrain": "lake"}}
        hexes.update(flooded)
        remaining = dict(reversed(list(hexes.items())))
        self.assertEqual(stocking.generate(cfg, remaining),
                         ({a: s for a, s in stock.items() if a not in flooded},
                          {k: s for k, s in sites.items() if s["at"] not in flooded}))
