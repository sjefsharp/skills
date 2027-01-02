import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
CONTEXT = FIXTURES / "pr-context-payment-webhook.json"
CRITERIA = FIXTURES / "acceptance-criteria-passing.json"
DIAGRAM = FIXTURES / "diagram-flow.json"
NOW = "2026-12-30T19:46:57Z"
HEAD = "0123456789abcdef0123456789abcdef01234567"
OTHER_HEAD = "ffffffffffffffffffffffffffffffffffffffff"


class RebuildPublishTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.body = self.dir / "pr-body.md"
        self.artifact = self.dir / "pr-artifact.html"
        subprocess.run(["git", "init", "-q"], cwd=self.dir, check=True)
        git_args = ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid"]
        subprocess.run(git_args + ["commit", "--allow-empty", "-qm", "Fixture"], cwd=self.dir, check=True)
        self.head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.dir, text=True).strip()
        self.context = self.dir / "context.json"
        self.context.write_text(CONTEXT.read_text(encoding="utf-8").replace(HEAD, self.head), encoding="utf-8")
        self.criteria = self.dir / "criteria.json"
        self.criteria.write_text(CRITERIA.read_text(encoding="utf-8").replace(HEAD, self.head), encoding="utf-8")
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        self.log = self.dir / "gh.log"
        self.fake_gh = self.bin / "gh"
        self.fake_gh.write_text(
            """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

log = os.environ.get("GH_LOG", "")

def record(args):
    if log:
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(" ".join(args) + "\\n")

if sys.argv[1:3] == ["auth", "status"]:
    print("Logged in")
    sys.exit(0)
if sys.argv[1:3] == ["extension", "list"]:
    if os.environ.get("FAKE_NO_EXT") == "1":
        print("gh-cli 2.0.0")
        sys.exit(0)
    print("gh-pr-artifact 1.0.0")
    sys.exit(0)
if sys.argv[1:3] == ["pr", "view"]:
    body = Path(log + ".body")
    print(json.dumps({
        "number": 418,
        "url": "https://github.com/o/r/pull/418",
        "headRefOid": os.environ.get("FAKE_HEAD", "old"),
        "body": body.read_text(encoding="utf-8") if body.exists() else "",
    }))
    sys.exit(0)
if sys.argv[1:3] == ["pr-artifact", "publish"]:
    record(sys.argv)
    args = sys.argv
    artifact = {
        "name": args[args.index("--name") + 1],
        "type": "embedded_html",
        "commit_oid": args[args.index("--commit") + 1],
        "creator": {"id": 1},
        "body": Path(args[-1]).read_text(encoding="utf-8"),
    }
    Path(log + ".artifact").write_text(json.dumps([[artifact]]), encoding="utf-8")
    sys.exit(0)
if sys.argv[1] == "api" and "/artifacts?" in sys.argv[-1]:
    artifact_store = Path(log + ".artifact")
    print(artifact_store.read_text(encoding="utf-8") if artifact_store.exists() else "[[]]")
    sys.exit(0)
if sys.argv[1] == "api" and sys.argv[-1] == "user":
    print(json.dumps({"id": 1}))
    sys.exit(0)
if sys.argv[1:2] == ["pr"] and "edit" in sys.argv:
    record(sys.argv)
    source = sys.argv[sys.argv.index("--body-file") + 1]
    Path(log + ".body").write_text(sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8"), encoding="utf-8")
    sys.exit(0)
sys.exit(1)
""",
            encoding="utf-8",
        )
        self.fake_gh.chmod(self.fake_gh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def run_script(self, script, args, env=None):
        merged = dict(os.environ)
        merged["PATH"] = f"{self.bin}:{merged.get('PATH', '')}"
        merged["GH_LOG"] = str(self.log)
        if env:
            merged.update(env)
        return subprocess.run(
            [sys.executable, str(SCRIPTS / script), *args],
            capture_output=True, text=True, cwd=self.dir, env=merged,
        )

    def rebuild(self, *extra, check_only=False):
        args = [
            "--context", str(self.context), "--criteria", str(self.criteria), "--diagram", str(DIAGRAM),
            "--body", str(self.body), "--artifact", str(self.artifact),
            "--workdir", str(self.dir), "--now", NOW,
        ]
        if check_only:
            args.append("--check-only")
        args.extend(extra)
        return self.run_script("rebuild_pr_report.py", args)

    def test_rebuild_creates_and_passes(self):
        result = self.rebuild()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.body.exists())
        self.assertTrue(self.artifact.exists())
        manifest = json.loads(
            subprocess.run(
                [sys.executable, str(SCRIPTS / "pr_artifact.py"), "read", str(self.artifact), "--format", "json"],
                capture_output=True, text=True, cwd=self.dir,
            ).stdout
        )
        self.assertEqual(manifest["risk"]["failure_chance"], 74)
        self.assertEqual(manifest["risk"]["potential_damage"], 97)
        self.assertEqual(manifest["risk"]["overall_risk_index"], 71)
        self.assertEqual(manifest["risk"]["freshness"]["status"], "unknown")
        self.assertEqual(manifest["diagram"]["type"], "flow")
        self.assertEqual(
            [(item["id"], item["status"]) for item in manifest["acceptance_criteria"]],
            [("AC-01", "passed"), ("AC-02", "passed"), ("AC-03", "manual")],
        )

    def test_explicit_diagram_updates_both_report_formats(self):
        context = json.loads(self.context.read_text(encoding="utf-8"))
        context.pop("diagram", None)
        self.context.write_text(json.dumps(context), encoding="utf-8")
        diagram = self.dir / "explicit-diagram.json"
        diagram.write_text(json.dumps({
            "type": "sequence", "title": "Evidence flow", "nodes": [
                {"id": "author", "label": "Author", "change": "unchanged"},
                {"id": "review", "label": "Review", "change": "modified"},
            ],
            "edges": [{"from": "author", "to": "review", "label": "Verify", "change": "modified"}],
        }), encoding="utf-8")
        result = self.rebuild("--diagram", str(diagram))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"diagram_type": "sequence"', self.body.read_text(encoding="utf-8"))
        self.assertIn('"type": "sequence"', self.artifact.read_text(encoding="utf-8"))

    def test_rebuild_check_only_does_not_write(self):
        result = self.rebuild(check_only=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.body.exists())
        self.assertFalse(self.artifact.exists())

    def test_rebuild_does_not_overwrite_input_criteria(self):
        criteria = json.loads(self.criteria.read_text(encoding="utf-8"))
        criteria_path = self.dir / "criteria-input.json"
        criteria_path.write_text(json.dumps(criteria, indent=2) + "\n", encoding="utf-8")
        original = criteria_path.read_text(encoding="utf-8")
        result = self.rebuild("--criteria", str(criteria_path), check_only=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(criteria_path.read_text(encoding="utf-8"), original)

    def test_rebuild_keeps_the_existing_changelog_reason(self):
        reason = "Changelog: not-needed - test-only fixture updates"
        self.body.write_text(reason + "\n", encoding="utf-8")
        result = self.rebuild()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(reason, self.body.read_text(encoding="utf-8"))

    def test_publish_keeps_the_existing_github_changelog_reason(self):
        reason = "Changelog: not-needed - test-only fixture updates"
        Path(str(self.log) + ".body").write_text(reason + "\n", encoding="utf-8")
        self.assertEqual(self.rebuild().returncode, 0)
        result = self.run_script(
            "publish_pr_report.py",
            ["--pr", "418", "--body", str(self.body), "--artifact", str(self.artifact),
             "--repo", "o/r", "--confirm-publish"],
            {"FAKE_HEAD": self.head},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(reason, Path(str(self.log) + ".body").read_text(encoding="utf-8"))

    def test_rebuild_rejects_stale_manual_evidence_commit(self):
        criteria = json.loads(self.criteria.read_text(encoding="utf-8"))
        ac03 = next(item for item in criteria["criteria"] if item["id"] == "AC-03")
        ac03["required"] = True
        ac03["commit"] = OTHER_HEAD
        criteria_path = self.dir / "criteria-stale.json"
        criteria_path.write_text(json.dumps(criteria), encoding="utf-8")
        result = self.rebuild("--criteria", str(criteria_path), "--current-head-sha", self.head)
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not match head", result.stderr + result.stdout)

    def test_rebuild_requires_context_or_pr(self):
        result = self.run_script(
            "rebuild_pr_report.py",
            ["--body", str(self.body), "--artifact", str(self.artifact), "--workdir", str(self.dir)],
        )
        self.assertEqual(result.returncode, 2)

    def test_rebuild_rejects_outside_body(self):
        outside = self.dir.parent / "outside-body.md"
        result = self.run_script(
            "rebuild_pr_report.py",
            ["--context", str(self.context), "--criteria", str(self.criteria), "--diagram", str(DIAGRAM),
             "--body", str(outside), "--artifact", str(self.artifact),
             "--workdir", str(self.dir), "--now", NOW],
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(outside.exists())

    def test_rebuild_rejects_outside_criteria(self):
        outside = self.dir.parent / "outside-criteria.json"
        result = self.run_script(
            "rebuild_pr_report.py",
            ["--context", str(self.context), "--criteria", str(outside), "--diagram", str(DIAGRAM),
             "--body", str(self.body), "--artifact", str(self.artifact),
             "--workdir", str(self.dir), "--now", NOW],
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(outside.exists())

    def test_rebuild_rejects_bad_head(self):
        result = self.rebuild("--current-head-sha", "not-a-sha")
        self.assertEqual(result.returncode, 2)

    def test_rebuild_rejects_bad_now(self):
        result = self.rebuild("--now", "not-a-timestamp")
        self.assertEqual(result.returncode, 2)

    def test_rebuild_stale_fails(self):
        result = self.rebuild("--current-head-sha", OTHER_HEAD)
        self.assertEqual(result.returncode, 1)
        self.assertIn("stale", (result.stderr + result.stdout).lower())

    def test_publish_dry_run(self):
        self.assertEqual(self.rebuild().returncode, 0)
        result = self.run_script(
            "publish_pr_report.py",
            ["--pr", "418", "--body", str(self.body), "--artifact", str(self.artifact),
             "--repo", "o/r", "--dry-run"],
            {"FAKE_HEAD": self.head},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.log.exists())
        self.assertIn("gh pr-artifact publish", result.stdout)
        self.assertIn("gh pr edit", result.stdout)

    def test_publish_refuses_mismatched_body_before_remote_writes(self):
        self.assertEqual(self.rebuild().returncode, 0)
        self.body.write_text(self.body.read_text(encoding="utf-8").replace(self.head, OTHER_HEAD), encoding="utf-8")
        result = self.run_script(
            "publish_pr_report.py",
            ["--pr", "418", "--body", str(self.body), "--artifact", str(self.artifact),
             "--repo", "o/r", "--confirm-publish"],
            {"FAKE_HEAD": self.head},
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("body and artifact must describe the same revision", result.stderr)
        self.assertFalse(self.log.exists())

    def test_publish_refuses_another_publishers_artifact_before_writing(self):
        self.assertEqual(self.rebuild().returncode, 0)
        existing = {"name": "pr-risk-artifact", "commit_oid": self.head, "creator": {"id": 2}}
        Path(str(self.log) + ".artifact").write_text(json.dumps([[existing]]), encoding="utf-8")
        result = self.run_script(
            "publish_pr_report.py",
            ["--pr", "418", "--body", str(self.body), "--artifact", str(self.artifact),
             "--repo", "o/r", "--confirm-publish"],
            {"FAKE_HEAD": self.head},
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("belongs to another publisher", result.stderr)
        self.assertFalse(self.log.exists())

    def test_publish_requires_confirm(self):
        self.assertEqual(self.rebuild().returncode, 0)
        result = self.run_script(
            "publish_pr_report.py",
            ["--pr", "418", "--body", str(self.body), "--artifact", str(self.artifact),
             "--repo", "o/r"],
            {"FAKE_HEAD": self.head},
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.log.exists())

    def test_publish_stale_refused(self):
        self.assertEqual(self.rebuild().returncode, 0)
        result = self.run_script(
            "publish_pr_report.py",
            ["--pr", "418", "--body", str(self.body), "--artifact", str(self.artifact),
             "--repo", "o/r", "--confirm-publish"],
            {"FAKE_HEAD": OTHER_HEAD},
        )
        self.assertEqual(result.returncode, 1)
        self.assertFalse(self.log.exists())

    def test_publish_force_stale(self):
        self.assertEqual(self.rebuild().returncode, 0)
        result = self.run_script(
            "publish_pr_report.py",
            ["--pr", "418", "--body", str(self.body), "--artifact", str(self.artifact),
             "--repo", "o/r", "--confirm-publish", "--force-stale"],
            {"FAKE_HEAD": OTHER_HEAD},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        log = self.log.read_text(encoding="utf-8")
        self.assertIn("pr-artifact publish", log)
        self.assertIn("pr edit", log)

    def test_publish_missing_extension(self):
        self.assertEqual(self.rebuild().returncode, 0)
        result = self.run_script(
            "publish_pr_report.py",
            ["--pr", "418", "--body", str(self.body), "--artifact", str(self.artifact),
             "--repo", "o/r", "--confirm-publish"],
            {"FAKE_HEAD": self.head, "FAKE_NO_EXT": "1"},
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.log.exists())

    def test_publish_rejects_outside_body(self):
        self.assertEqual(self.rebuild().returncode, 0)
        result = self.run_script(
            "publish_pr_report.py",
            ["--pr", "418", "--body", str(self.dir.parent / "outside-body.md"), "--artifact", str(self.artifact),
             "--repo", "o/r", "--dry-run"],
            {"FAKE_HEAD": self.head},
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.log.exists())

    def test_publish_rejects_outside_artifact(self):
        self.assertEqual(self.rebuild().returncode, 0)
        result = self.run_script(
            "publish_pr_report.py",
            ["--pr", "418", "--body", str(self.body), "--artifact", str(self.dir.parent / "outside-artifact.html"),
             "--repo", "o/r", "--dry-run"],
            {"FAKE_HEAD": self.head},
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
