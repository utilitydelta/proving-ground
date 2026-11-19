#!/usr/bin/env python3
"""Self-test for scripts/blind-audit.py against the synthetic transcript in scripts/fixtures/, in a temp root.

  python3 scripts/test_blind_audit.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parent
FIXTURE = SCRIPTS / "fixtures" / "blind-transcript.jsonl"


def tool_call(name, given):
    return json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "toolu_x", "name": name, "input": given}]}}) + "\n"


class BlindAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.root = self.tmp / "bots"
        self.root.mkdir()
        self.env = dict(os.environ, PROJECT_ROOT=str(self.root))
        for key in ("HUMAN_REPO", "LEAD_WORKTREE", "BLIND_FORBID"):
            self.env.pop(key, None)
        self.write_env("HUMAN_REPO=../product\nLEAD_WORKTREE=lead\nBLIND_FORBID=harness/golden\n")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write_env(self, text):
        (self.root / "project.env").write_text(text)

    def audit(self, *args):
        return subprocess.run([sys.executable, str(SCRIPTS / "blind-audit.py"), *map(str, args)],
                              capture_output=True, text=True, env=self.env)

    def hit_lines(self, out):
        return [int(line.split()[2]) for line in out.stdout.splitlines() if line.startswith("HIT")]

    def test_fixture_hits_reads_of_forbidden_paths_only(self):
        out = self.audit(FIXTURE)
        self.assertEqual(out.returncode, 1, out.stderr)
        # 3 relative human path, 5 lead, 8 human repo as a search collection, 9 $HUMAN_REPO, 10 BLIND_FORBID.
        # Clean: a doc read, a write whose content names the product, a handback, a tool result, ../productivity.
        self.assertEqual(self.hit_lines(out), [3, 5, 8, 9, 10])
        self.assertIn("blind-audit: 9 tool calls, 5 hits", out.stdout)

    def test_absolute_and_home_forms_hit(self):
        transcript = self.tmp / "t.jsonl"
        product = (self.tmp / "product").resolve()
        transcript.write_text(tool_call("Read", {"file_path": f"{product}/src/store.py"})
                              + tool_call("Glob", {"pattern": "*.py", "path": str(product)})
                              + tool_call("Read", {"file_path": f"{product}-notes/a.md"}))
        self.assertEqual(self.hit_lines(self.audit(transcript)), [1, 2])
        home_env = dict(self.env, HOME=str(self.tmp))
        transcript.write_text(tool_call("Bash", {"command": "cat ~/product/src/store.py"}))
        out = subprocess.run([sys.executable, str(SCRIPTS / "blind-audit.py"), str(transcript)],
                             capture_output=True, text=True, env=home_env)
        self.assertEqual(self.hit_lines(out), [1], out.stdout + out.stderr)

    def test_forbid_adds_to_the_defaults(self):
        transcript = self.tmp / "t.jsonl"
        transcript.write_text(tool_call("Bash", {"command": "cat ../product/a.py"})
                              + tool_call("Bash", {"command": "cat build/expected.txt"}))
        self.assertEqual(self.hit_lines(self.audit(transcript)), [1])
        self.assertEqual(self.hit_lines(self.audit(transcript, "--forbid", r"build/expected")), [1, 2])

    def test_clean_transcript_exits_zero(self):
        transcript = self.tmp / "t.jsonl"
        transcript.write_text(tool_call("Read", {"file_path": "docs/contract.md"}))
        out = self.audit(transcript)
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn("1 tool calls, 0 hits", out.stdout)

    def test_nothing_audited_is_not_green(self):
        empty = self.tmp / "empty.jsonl"
        empty.write_text('{"type": "user", "message": {"role": "user", "content": "hi"}}\n')
        self.assertEqual(self.audit(empty).returncode, 2)
        self.assertEqual(self.audit(self.tmp / "missing.jsonl").returncode, 2)
        self.assertEqual(self.audit().returncode, 2)
        self.assertEqual(self.audit(FIXTURE, "--forbid").returncode, 2)
        self.assertEqual(self.audit(FIXTURE, "--forbid", "(").returncode, 2)
        self.write_env("HUMAN_REPO=\n")
        self.assertEqual(self.audit(FIXTURE).returncode, 2, "nothing forbidden audits nothing")


if __name__ == "__main__":
    unittest.main(verbosity=1)
