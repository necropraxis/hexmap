"""Grid boundaries, stocking invariants and reproducible edits."""

import hashlib
import json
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

    def test_wilderness(self):
        from geography import generate

        cfg = dict(width=12, height=10, seed="alder-7", water=.2, stocking="bx",
                   orientation="flat-top", geography="realistic", relief="mixed", climate="temperate")
        cells, _ = generate(cfg)
        classic, original_sites = stocking.generate(cfg, cells)
        payload = (json.dumps(classic, sort_keys=True, indent=2)+"\n").encode()
        self.assertEqual(hashlib.sha256(payload).hexdigest(),
                         "dac5add3fc6071cc88f08338f7b2b78d45a8fdc9b03ccf4508f5af1b32a7c391")
        doc = stocking.load_grammar("wilderness")
        compiled = stocking.compile_grammar(doc)
        paired = False
        for seed in ["alder-7", "new", "local", "stone", "cloud"]:
            cfg["stocking_seed"] = seed
            classic, original_sites = stocking.generate(cfg, cells)
            stock, sites = stocking.generate(cfg, cells, compiled)
            self.assertEqual(original_sites, sites)
            paired |= any(key.endswith("-companion") for key in sites)
            self.assertEqual(stock.keys(), classic.keys())
            self.assertEqual((stock, sites), stocking.generate(cfg, dict(reversed(list(cells.items()))), compiled))
            for addr, record in stock.items():
                self.assertEqual(record | {"detail":classic[addr]["detail"]}, classic[addr])
                self.assertTrue(record["detail"].strip())
                self.assertNotIn("#", record["detail"])
        self.assertTrue(paired)
        self.assertEqual(stocking.generate(cfg, {"0101":{"terrain":"sea"}}, compiled), ({}, {}))

    def test_text_streams(self):
        cfg = dict(seed="alder-7", stocking="bx")
        cells = {"0103":{"terrain":"hills"}, "1106":{"terrain":"plains"}, "0202":{"terrain":"hills"}}
        rules = {k:[k] for k in ("lair", "trick", "hazard", "settlement", "cache", "reward")}
        rules.update(lair_tower=["#actor.a.capitalize# #site# #address# #terrain#"],
                     actor=[{"text":"outlaw","weight":3}, "smuggler"])
        doc = {"schema":1, "rules":rules}
        stock, _ = stocking.generate(cfg, cells, stocking.compile_grammar(doc))
        self.assertEqual(stock["0103"]["detail"], "An outlaw Bell tower 0103 hills")
        self.assertEqual(stock["1106"]["detail"], "A smuggler Bell tower 1106 plains reward")
        self.assertEqual(stock["0202"]["detail"], "cache reward")
        rules.update(lair_tower_hills=["#kind#"], reward=["gold", "silver"])
        altered, _ = stocking.generate(cfg, cells, stocking.compile_grammar(doc))
        self.assertEqual(altered["0103"]["detail"], "tower")
        self.assertEqual(altered["1106"]["detail"], "A smuggler Bell tower 1106 plains gold")
