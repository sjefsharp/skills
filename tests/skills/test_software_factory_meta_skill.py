import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FACTORY = ROOT / "skills/software-development/software-factory-meta"


class SoftwareFactorySkillTests(unittest.TestCase):
    def test_agent_instruction_audit_is_linked(self):
        skill = (FACTORY / "SKILL.md").read_text()
        standard = ROOT / "skills/software-development/agents-md-quality-standard/SKILL.md"
        self.assertTrue(standard.is_file())
        self.assertIn("agents-md-quality-standard", skill)
        self.assertIn("whenever agent instructions change", skill)

    def test_source_policy_regressions(self):
        test = FACTORY / "templates/code-comments/test_source_policy.py"
        result = subprocess.run([sys.executable, str(test)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_merge_guard_regressions(self):
        directory = FACTORY / "templates/merge-guard"
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(directory), "-p", "test_*.py"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
