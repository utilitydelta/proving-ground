#!/usr/bin/env python3
"""Self-test for scripts/goal-lint.py: each refusal fires on its own, a good goal passes, a plain goal is exempt.

  python3 scripts/test_goal_lint.py
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parent

ALT = """## Simplest alternative
A bounded cache of read positions: 1,260 reads against 11,286 for the proposal, `sessions/session-v3-task-x/log.md`.
"""
REACTION = "jump to the first block and then read forward to fill the page"
HUMAN_TAGGED = f'# Human\n- 2026-11-12 (reacting to: agent proposal, session-v2): "{REACTION}"\n'
HUMAN_PLAIN = f'# Human\n- 2026-11-12: "{REACTION}"\n'


def goal(weight="full: a durable format", alt=ALT, body=""):
    return f"# Goal: x\n\n## Ask\n\n{body}\n## Weight\n{weight}\n\n{alt}\n## Builds on\n"


class GoalLint(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def lint(self, goal_text, human_text=""):
        (self.tmp / "goal.md").write_text(goal_text)
        (self.tmp / "human.md").write_text(human_text)
        return subprocess.run([sys.executable, str(SCRIPTS / "goal-lint.py"), str(self.tmp / "goal.md")],
                              capture_output=True, text=True)

    def assert_refused(self, out, reason):
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn(reason, out.stdout)
        self.assertEqual(sum(line.startswith("goal-lint: ") for line in out.stdout.splitlines()), 2, out.stdout)

    def test_good_goal_passes(self):
        out = self.lint(goal())
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertEqual(out.stdout, "goal-lint: ok\n")

    def test_weight_is_required(self):
        self.assert_refused(self.lint(goal(weight="")), "`## Weight` is missing or empty")

    def test_plain_weight_needs_no_alternative(self):
        for weight in ("plain: a rename", "Plain logic, one parser branch", "light"):
            self.assertEqual(self.lint(goal(weight=weight, alt="")).returncode, 0, weight)

    def test_middle_and_unnamed_weights_need_the_alternative(self):
        for weight in ("middle: a public contract", "A risk scored 5 to 11", "heavy-ish"):
            self.assert_refused(self.lint(goal(weight=weight, alt="")), "no `## Simplest alternative` section")

    def test_alternative_needs_a_number_outside_backticks(self):
        alt = "## Simplest alternative\nA bounded cache, `sessions/session-v3-task-x/log.md`.\n"
        self.assert_refused(self.lint(goal(alt=alt)), "carries no measured number")

    def test_alternative_needs_a_file_or_command(self):
        alt = "## Simplest alternative\nA bounded cache: 12 reads, measured `1.25` times faster.\n"
        self.assert_refused(self.lint(goal(alt=alt)), "names no file or command")

    def test_empty_alternative_from_the_skeleton_refuses(self):
        out = self.lint(goal(alt="## Simplest alternative\n"))
        self.assertEqual(out.returncode, 1)
        self.assertIn("refused (2)", out.stdout)

    def test_untagged_quote_of_a_reaction_refuses_even_at_plain_weight(self):
        body = f'The human: "{REACTION}"\n'
        self.assert_refused(self.lint(goal(body=body), HUMAN_TAGGED), "without `(reacting to: ...)`")
        self.assert_refused(self.lint(goal(weight="plain", alt="", body=body), HUMAN_TAGGED),
                            "without `(reacting to: ...)`")

    def test_tagged_quote_passes(self):
        body = f'The human (reacting to: agent proposal, session-v2): "{REACTION}"\n'
        self.assertEqual(self.lint(goal(body=body), HUMAN_TAGGED).returncode, 0)

    def test_empty_tag_counts_as_untagged(self):
        body = f'The human (reacting to: ): "{REACTION}"\n'
        self.assert_refused(self.lint(goal(body=body), HUMAN_TAGGED), "without `(reacting to: ...)`")

    def test_tag_in_goal_needs_the_tag_in_human_md(self):
        body = f'The human (reacting to: agent proposal, session-v2): "{REACTION}"\n'
        self.assert_refused(self.lint(goal(body=body), HUMAN_PLAIN), "human.md does not record")

    def test_quote_of_the_humans_own_words_passes_untagged(self):
        self.assertEqual(self.lint(goal(body=f'The human: "{REACTION}"\n'), HUMAN_PLAIN).returncode, 0)

    def test_usage(self):
        no_args = subprocess.run([sys.executable, str(SCRIPTS / "goal-lint.py")], capture_output=True)
        self.assertEqual(no_args.returncode, 2)
        missing = subprocess.run([sys.executable, str(SCRIPTS / "goal-lint.py"), str(self.tmp / "none.md")],
                                 capture_output=True)
        self.assertEqual(missing.returncode, 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
