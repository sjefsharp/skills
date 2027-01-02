import importlib.util
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_changed_skills", ROOT / "tools/check-changed-skills.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ChangedSkillTests(unittest.TestCase):
    def test_inherited_diagnostic_counts_do_not_change_defect_identity(self):
        old = {"rule": "S03", "severity": "BLOCKER", "location": "SKILL.md",
               "evidence": "lines=229 toc_start=None threshold=100"}
        new = {**old, "evidence": "lines=230 toc_start=None threshold=100"}
        self.assertEqual(MODULE.finding_key(old), MODULE.finding_key(new))

    def test_a_new_unresolved_target_is_distinct(self):
        old = {"rule": "S04", "severity": "MAJOR", "location": "SKILL.md",
               "evidence": "checked=2 unresolved=['references/old.md']"}
        new = {**old, "evidence": "checked=3 unresolved=['references/old.md', 'references/new.md']"}
        self.assertNotEqual(MODULE.finding_key(old), MODULE.finding_key(new))

    def test_finding_keys_keep_only_the_remaining_inherited_target(self):
        old = {"rule": "S04", "severity": "MAJOR", "location": "SKILL.md",
               "evidence": "checked=2 unresolved=['old-one.md', 'old-two.md']",
               "reference_targets": ["old-one.md", "old-two.md"]}
        partially_fixed = {**old, "evidence": "checked=1 unresolved=['old-two.md']",
                           "reference_targets": ["old-two.md"]}
        self.assertTrue(set(MODULE.finding_keys(partially_fixed)) < set(MODULE.finding_keys(old)))

    def test_validator_reports_every_broken_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            skill = Path(directory) / "fixture-skill"
            skill.mkdir()
            manifest = skill / "SKILL.md"
            links = "\n".join(f"- [Guide {i}](references/guide-{i}.md)" for i in range(10))
            manifest.write_text("---\nname: fixture-skill\ndescription: Check skill references.\nlicense: MIT\n---\n" + links)
            findings = MODULE.qa_findings(skill)
            reference_keys = {key[3] for key in findings if key[0] == "S04"}
            self.assertEqual(reference_keys, {f"references/guide-{i}.md" for i in range(10)})

    def test_partial_removal_leaves_an_invalid_package(self):
        package = Path("skills/example")
        manifest = package / "SKILL.md"
        with tempfile.TemporaryDirectory() as directory:
            head = Path(directory)
            self.assertEqual(MODULE.missing_skill_manifests(head, {package}, set(), {manifest}), set())
            (head / package / "references").mkdir(parents=True)
            self.assertEqual(MODULE.missing_skill_manifests(head, {package}, set(), {manifest}), {package})


if __name__ == "__main__":
    unittest.main()
