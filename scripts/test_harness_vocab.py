#!/usr/bin/env python3
"""Self-test for scripts/harness-vocab.py over a throwaway product tree, harness and registry, plus the commented sample
rows harness/vocab.tsv ships, uncommented, over a tiny product.

  python3 scripts/test_harness_vocab.py
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parent
VOCAB = SCRIPTS / "harness-vocab.py"

PRODUCT = """class Op(Enum):
    PUT = 1
    DROP = 2

def handle_scan(req): ...
def handle_trim(req): ...
"""

HARNESS = """import product
# Op.DROP named in a comment never counts
def test_put():
    send(Op.PUT)
    reply = call("scan")
    '''docstring naming Op.DROP never counts'''
"""

REGISTRY = """# comment
set\top\tproduct.py\t^    ([A-Z]+) = \\d+$
set\tcommand\tproduct.py\t^def handle_(\\w+)\\(\t"{name}"
harness\tsim\tharness/*.py,harness/*.patch\top,command
"""


class HarnessVocab(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.tree = self.root / "tree"
        (self.root / "harness").mkdir()
        self.tree.mkdir()
        (self.tree / "product.py").write_text(PRODUCT)
        (self.root / "harness" / "test_sim.py").write_text(HARNESS)
        (self.root / "harness" / "drop.patch").write_text("+    send(Op.DROP)\n+    call(\"trim\")\n")
        self.registry = self.root / "vocab.tsv"
        self.baseline = self.root / "vocab.baseline"

    def tearDown(self):
        shutil.rmtree(self.root)

    def vocab(self, rows="", *args):
        self.registry.write_text(REGISTRY + rows)
        return subprocess.run([sys.executable, str(VOCAB), "--tree", str(self.tree), "--root", str(self.root),
                               "--registry", str(self.registry), "--baseline", str(self.baseline), *args],
                              capture_output=True, text=True)

    def test_vocabulary_comes_from_the_tree(self):
        out = self.vocab("", "--vocab")
        self.assertEqual(out.stdout.splitlines(), ["op\tDROP PUT", "command\tscan trim"])

    def test_comments_docstrings_and_plants_never_cover(self):
        out = self.vocab()
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("MISSING sim op::DROP", out.stdout)
        self.assertIn("MISSING sim command::trim", out.stdout)
        self.assertNotIn("op::PUT", out.stdout)
        self.assertIn("COVERED sim command::scan harness/test_sim.py:5", self.vocab("", "--all").stdout)

    def test_waivers_turn_it_green_and_planned_is_counted(self):
        rows = ("exempt\tsim\top::*\tno-decision\tops travel as bytes the sim never decodes\n"
                "planned\tsim\tcommand::trim\tRM-1\ta trim after a crash\n")
        out = self.vocab(rows)
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn("EXEMPT sim op::DROP no-decision", out.stdout)
        self.assertIn("harness sim: 4 cells, 2 covered, 1 exempt, 1 planned, 0 missing", out.stdout)

    def test_alias_covers_and_goes_stale_when_its_line_moves(self):
        self.assertEqual(self.vocab("alias\tsim\top::DROP\tsend\\(Op\\.PUT\\)\n"
                                    "alias\tsim\tcommand::trim\tcall\\(\"scan\"\\)\n").returncode, 0)
        out = self.vocab("alias\tsim\top::DROP\tnever_here\\(\nalias\tsim\tcommand::trim\tcall\n")
        self.assertEqual(out.returncode, 1)
        self.assertIn("STALE alias sim op::DROP: its regex matches no code line", out.stdout)

    def test_a_new_kind_in_the_product_is_missing(self):
        rows = "exempt\tsim\top::DROP\tD-1\tx\nexempt\tsim\tcommand::trim\tD-2\ty\n"
        self.assertEqual(self.vocab(rows).returncode, 0)
        (self.tree / "product.py").write_text(PRODUCT.replace("DROP = 2", "DROP = 2\n    MERGE = 3"))
        out = self.vocab(rows)
        self.assertEqual(out.returncode, 1)
        self.assertIn("MISSING sim op::MERGE", out.stdout)

    def test_stale_rows(self):
        cases = {
            "exempt\tsim\top::GONE\tD-1\tx\n": "op::GONE is not in the vocabulary",
            "exempt\tnobody\top::PUT\tD-1\tx\n": "no harness nobody",
            "planned\tsim\top::*\tRM-1\tx\n": "never a wildcard",
            "exempt\tsim\top::DROP\tD-1\tx\nplanned\tsim\top::DROP\tRM-1\tx\n": "second waiver",
            "alias\tsim\top::DROP\t.*\n": "must not match an empty line",
            "exempt\tsim\top::DROP\n": "'exempt' row with 3 columns",
            "set\tghost\tnothing.py\t(x)\n": "set ghost finds no name",
            "harness\tother\tnowhere/*.py\top\n": "harness other paths nowhere/*.py hold no file",
        }
        for rows, expected in cases.items():
            with self.subTest(rows=rows):
                out = self.vocab(rows)
                self.assertEqual(out.returncode, 1, out.stdout)
                self.assertIn(expected, out.stdout)

    def test_ratchet_holds_debt_to_the_baseline(self):
        rows = "planned\tsim\tcommand::trim\tRM-1\tx\n"
        out = self.vocab(rows, "--ratchet")
        self.assertEqual(out.returncode, 1)
        self.assertIn("OVER-BASELINE sim command::trim", out.stdout)
        self.assertIn("OVER-BASELINE sim op::DROP", out.stdout)
        self.assertEqual(self.vocab(rows, "--write-baseline").returncode, 0)
        self.assertEqual(self.vocab(rows, "--ratchet").returncode, 0)
        self.assertEqual(self.vocab(rows).returncode, 1, "a MISSING cell is red without --ratchet")
        rows += "exempt\tsim\top::DROP\tD-1\tx\n"
        out = self.vocab(rows, "--ratchet")
        self.assertEqual(out.returncode, 1)
        self.assertIn("STALE vocab.baseline: sim\top::DROP is no longer MISSING or PLANNED", out.stdout)

    def test_nothing_to_grade_is_blind(self):
        self.registry.write_text("# empty\n")
        out = subprocess.run([sys.executable, str(VOCAB), "--tree", str(self.tree), "--registry", str(self.registry)],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 2)

    def test_the_shipped_samples_parse_once_uncommented(self):
        shipped = (SCRIPTS.parent / "harness" / "vocab.tsv").read_text().splitlines()
        rows = [line[2:] for line in shipped if line.startswith("# ") and "\t" in line]
        self.assertTrue(rows, "harness/vocab.tsv ships commented sample rows")
        (self.tree / "src").mkdir()
        (self.tree / "src" / "commands.py").write_text("class Put(Command):\nclass Ping(Command):\n")
        (self.tree / "src" / "messages.py").write_text("class Stored(Message):\n")
        (self.tree / "src" / "errors.py").write_text("class LimitExceeded(UserError):\n")
        (self.root / "harness" / "python").mkdir()
        (self.root / "harness" / "e2e").mkdir()
        (self.root / "harness" / "python" / "sim.py").write_text("emit(Stored)\nexpect(LimitExceeded)\n")
        (self.root / "harness" / "python" / "model.py").write_text("x = 1\n")
        (self.root / "harness" / "e2e" / "test_api.py").write_text("send(Put)\nexpect(LimitExceeded)\n")
        self.registry.write_text("\n".join(rows) + "\n")
        out = subprocess.run([sys.executable, str(VOCAB), "--tree", str(self.tree), "--root", str(self.root),
                              "--registry", str(self.registry), "--baseline", str(self.baseline)],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("PLANNED", out.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
