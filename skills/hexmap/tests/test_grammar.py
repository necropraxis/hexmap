"""Run python3 -B -m unittest discover -s tests -p test_grammar.py."""
import ast
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import grammar
import stocking


def document(**rules):
    return {"schema": 1, "rules": rules}


def basic(**rules):
    base = {name: [name] for name in ("lair", "trick", "hazard", "settlement", "cache", "reward")}
    return document(**(base | rules))


class Grammar(unittest.TestCase):
    def test_expansion(self):
        compiled = grammar.compile_grammar(document(
            thing=["#animal.a.capitalize#"], animal=["otter"],
            start=[r"#thing##suffix# \#2 \\ #site#"], suffix=["!"]))
        self.assertEqual(grammar.expand(compiled, "start", {"site": "#unknown#"}, random.Random(1)),
                         r"An otter! #2 \ #unknown#")
        compiled = grammar.compile_grammar(document(x=["#y.a.capitalize#"], y=["red Fox"]))
        self.assertEqual(grammar.expand(compiled, "x", {}, random.Random(1)), "A red Fox")

    def test_weighted_boundary_and_draw_count(self):
        class Draws:
            def __init__(self):
                self.draws = iter([0, 2, 3, 4])
            def randrange(self, n):
                if n != 5:
                    raise AssertionError(n)
                return next(self.draws)

        data = document(x=["#y##y##y##y#"], y=[{"weight": 3, "text": "a"}, "b", "c"])
        self.assertEqual(grammar.expand(grammar.compile_grammar(data), "x", {}, Draws()), "aabc")

    def test_invalid_inputs(self):
        bad = [None, [], {}, {"schema": True, "rules": {"x": ["y"]}}, document(),
               document(thing=[]), document(site=["no"]), document(A=["no"]),
               document(x=["#x#"]), document(x=["sure", "#y#"], y=["#x#"]),
               document(x=["#bad#"]), document(x=["[x:foo]"]), document(x=["#x"]),
               document(x=["\\z"]), document(x=["#site.upper#"]), document(x=["#site.a.a.a.a#"]),
               document(x=["a\x00"]), document(x=["\ud800"]), document(x=[3]),
               document(x=["y"]*65), document(x=["\u00e9"*257]),
               document(**{f"t{i}": ["a"] for i in range(257)}),
               document(x=["a"*512] * 64, y=["b"*512] * 64)]
        bad += [document(x=[{"text": "y", "weight": w}]) for w in [True, 1.5, -2, 0, 1001]]
        for value in bad:
            with self.subTest(value=str(value)[:60]), self.assertRaisesRegex(ValueError, "grammar"):
                grammar.compile_grammar(value)

    def test_costs(self):
        rules = {"r0": ["x"]}
        for i in range(1, 12):
            rules[f"r{i}"] = [f"#r{i-1}#"]
        grammar.compile_grammar(document(**rules))
        with self.assertRaisesRegex(ValueError, "depth"):
            grammar.compile_grammar(document(**rules, r12=["#r11#"]))
        with self.assertRaisesRegex(ValueError, "visits"):
            grammar.compile_grammar(document(x=["#q#"*128], q=["a"]))
        with self.assertRaisesRegex(ValueError, "bytes"):
            grammar.compile_grammar(document(x=["#q#"*3], q=["b"*512]))
        with self.assertRaisesRegex(ValueError, "bytes"):
            stocking.compile_grammar(basic(lair=["#q#"*2], q=["b"*512]))
        with self.assertRaisesRegex(ValueError, "bytes"):
            grammar.compile_grammar(document(x=["#base#"*40]))
        with self.assertRaisesRegex(ValueError, "root"):
            stocking.compile_grammar(document(x=["ok"]))

    def test_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "local.json"
            path.write_text(json.dumps(basic()))
            self.assertEqual(stocking.load_grammar(str(path)), basic())
            for raw in ['{"x":1,"x":1}', '{"schema":', " "*65537, "["*1200 + "]"*1200]:
                path.write_text(raw)
                with self.assertRaisesRegex(ValueError, "grammar"):
                    stocking.load_grammar(str(path))

    def test_context_budget(self):
        x = grammar.compile_grammar(document(test=["#site#"]))
        with self.assertRaisesRegex(ValueError, "grammar"):
            grammar.expand(x, "test", {"site": "s"*1025}, random.Random(1))

    def test_isolation(self):
        tree = ast.parse((ROOT/"scripts/grammar.py").read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                self.assertIn(node.module, sys.stdlib_module_names)
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertIn(alias.name, sys.stdlib_module_names)
