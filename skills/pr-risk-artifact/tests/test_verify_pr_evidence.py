import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import pr_artifact
import pr_body
import verify_pr_evidence

FIXTURES = ROOT / "tests/fixtures"
NOW = "2026-12-30T12:00:00Z"


class PublishedEvidenceTests(unittest.TestCase):
    def setUp(self):
        risk = json.loads((FIXTURES / "risk-payment-webhook.json").read_text())
        criteria = json.loads((FIXTURES / "acceptance-criteria-passing.json").read_text())
        diagram = json.loads((FIXTURES / "diagram-flow.json").read_text())
        pr = risk["pr"]
        self.head = pr["head_sha"]
        self.pull = {
            "number": pr["number"],
            "html_url": pr["url"],
            "title": pr["title"],
            "state": "open",
            "head": {"ref": pr["head"], "sha": self.head},
            "base": {"ref": pr["base"], "sha": pr["base_sha"]},
            "changed_files": risk["change"]["files_changed"],
            "additions": risk["change"]["additions"],
            "deletions": risk["change"]["deletions"],
        }
        accepted = pr_body.normalize_criteria(criteria)
        self.body = pr_body.render_body(
            pr_body.DEFAULT_TEMPLATE.read_text(), pr_body.manifest_from_risk(risk, accepted, NOW, "pr-risk-artifact.html"),
            accepted, risk,
        )
        artifact = pr_artifact.build_manifest(risk, accepted, diagram, NOW, self.head, self.head)
        self.html = pr_artifact.render_body(pr_artifact.DEFAULT_TEMPLATE.read_text(), artifact, risk, diagram, accepted)
        self.pull["body"] = self.body
        self.version = {
            "id": 8, "name": "pr-risk-artifact", "type": "embedded_html",
            "commit_oid": self.head, "body": self.html,
        }

    def test_published_pair_passes(self):
        with patch.object(verify_pr_evidence, "github_api", side_effect=[self.pull, [self.version], self.pull, [self.version]]):
            verify_pr_evidence.verify("owner/repo", self.pull["number"], self.head)

    def test_evidence_disappearance_or_same_head_edit_blocks(self):
        changed_body = {**self.pull, "body": self.body + "\nRevision changed."}
        changed_artifact = {**self.version, "body": self.html + "\nRevision changed."}
        cases = [
            ([self.pull, [], self.pull, [self.version]], "one published"),
            ([self.pull, [self.version], changed_body, [self.version]], "changed during verification"),
            ([self.pull, [self.version], self.pull, [changed_artifact]], "changed during verification"),
            ([self.pull, [{**self.version, "commit_oid": None}], self.pull, [self.version]], "bound to the exact"),
        ]
        for sequence, message in cases:
            with self.subTest(message=message):
                with patch.object(verify_pr_evidence, "github_api", side_effect=sequence):
                    with self.assertRaisesRegex(ValueError, message):
                        verify_pr_evidence.verify("owner/repo", self.pull["number"], self.head)

    def test_template_drift_fails(self):
        with self.assertRaisesRegex(ValueError, "template sections"):
            verify_pr_evidence.verify_reports(self.pull, self.body.replace("## Summary", "## Old"), self.html)
        with self.assertRaisesRegex(ValueError, "freshness banner"):
            verify_pr_evidence.verify_reports(self.pull, self.body, self.html.replace("verdict fresh", "verdict stale", 1))

    def test_changed_visible_acceptance_summary_fails(self):
        altered = self.html.replace("Required: 2/2 satisfied.", "Required: 0/2 satisfied.", 1)
        self.assertNotEqual(altered, self.html)
        with self.assertRaisesRegex(ValueError, "visible acceptance summary"):
            verify_pr_evidence.verify_reports(self.pull, self.body, altered)

    def test_duplicate_acceptance_ids_fail_schema_validation(self):
        criteria = pr_body.extract_manifest(self.body)["acceptance_criteria"]
        with self.assertRaisesRegex(ValueError, "duplicate criterion id"):
            verify_pr_evidence.validate_criteria([criteria[0], criteria[0]])

    def test_head_or_report_identity_mismatch_fails(self):
        with self.assertRaisesRegex(ValueError, "identity or revision"):
            verify_pr_evidence.verify_reports({**self.pull, "number": self.pull["number"] + 1}, self.body, self.html)


if __name__ == "__main__":
    unittest.main()
