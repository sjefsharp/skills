import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "hooks" / "pull_request_merge_guard.py"
spec = importlib.util.spec_from_file_location("guard", PATH)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
SHA = "a" * 40
REPO = "example/project"
QUALITY = {"tests", "Analyze (python)"}
COMMAND = f"gh pr merge 149 --repo {REPO} --squash --match-head-commit {SHA}"


def payload(command, tool="terminal"):
    return {"tool_name": tool, "tool_input": {"command": command}, "cwd": "/tmp"}


class GuardTests(unittest.TestCase):
    def test_unverified_auto_and_admin_are_blocked(self):
        for cmd in ("gh pr merge 149 --squash --auto",
                    "gh pr merge 149 --squash --admin",
                    "cd /tmp && " + COMMAND):
            with self.subTest(cmd=cmd), self.assertRaises(guard.Block):
                guard.inspect(payload(cmd))

    def test_api_and_direct_push_are_blocked(self):
        for cmd in ("gh api repos/example/project/pulls/149/merge -X PUT",
                    "gh api graphql -f query=enablePullRequestAutoMerge",
                    "git push origin HEAD:main"):
            with self.subTest(cmd=cmd), self.assertRaises(guard.Block):
                guard.inspect(payload(cmd))

    def test_code_execution_cannot_merge(self):
        with self.assertRaises(guard.Block):
            guard.inspect(payload(COMMAND, "execute_code"))

    def test_direct_github_merge_tool_is_blocked(self):
        with self.assertRaises(guard.Block):
            guard.inspect({"tool_name": "mcp__github__merge_pull_request", "tool_input": {}})
        with self.assertRaises(guard.Block):
            guard.inspect({"tool_name": "mcp__github__pull_request_write",
                           "tool_input": {"method": "merge"}})

    def test_non_merge_work_is_allowed(self):
        guard.inspect(payload("gh pr checks 149 --repo " + REPO))

    def test_verified_merges_default_to_auto(self):
        cmd = COMMAND
        with patch.object(guard, "verify") as verify:
            verify.return_value = None
            self.assertEqual(guard.inspect(payload(cmd)),
                             {"action": "modify", "args": {"command": cmd + " --auto"}})
            verify.assert_called_once_with(REPO, 149, SHA)
            self.assertIsNone(guard.inspect(payload(cmd + " --auto")))
        with patch.object(guard, "verify", side_effect=guard.Block("failed checks")):
            with self.assertRaises(guard.Block):
                guard.inspect(payload(cmd))

    def test_live_evidence_merge_cannot_be_queued(self):
        with patch.object(guard, "verify", return_value=guard.LIVE_EVIDENCE_CHECKED):
            self.assertIsNone(guard.inspect(payload(COMMAND)))
            with self.assertRaisesRegex(guard.Block, "remove --auto"):
                guard.inspect(payload(COMMAND + " --auto"))

    def test_controlled_merge_dispatches_the_workflow_for_the_exact_head(self):
        repo = guard.CUSTOMIZATIONS_REPO
        command = COMMAND.replace(REPO, repo)
        with patch.object(guard, "verify", return_value=guard.CONTROLLED_MERGE_REQUIRED) as verify:
            expected = f"gh workflow run controlled-quality-merge.yml --repo {repo} --ref main -f pr=149 -f head={SHA}"
            self.assertEqual(guard.inspect(payload(command)), {"action": "modify", "args": {"command": expected}})
            verify.assert_called_once_with(repo, 149, SHA)
            with self.assertRaisesRegex(guard.Block, "remove --auto"):
                guard.inspect(payload(command + " --auto"))

    def test_auto_merge_already_enabled_is_allowed(self):
        self.verify_with(auto=True)
        with patch.object(guard, "verify", return_value={"enabled": True}) as verify:
            self.assertIsNone(guard.inspect(payload(COMMAND)))
            verify.assert_called_once_with(REPO, 149, SHA)

    def test_auto_merge_already_enabled_with_explicit_auto_is_allowed(self):
        with patch.object(guard, "verify", return_value={"enabled": True}):
            self.assertIsNone(guard.inspect(payload(COMMAND + " --auto")))

    def test_auto_flag_in_any_position_is_accepted(self):
        cmd = f"gh pr merge 149 --auto --repo {REPO} --squash --match-head-commit {SHA}"
        with patch.object(guard, "verify", return_value=None) as verify:
            self.assertIsNone(guard.inspect(payload(cmd)))
            verify.assert_called_once_with(REPO, 149, SHA)

    def test_admin_and_alternative_merge_forms_still_blocked(self):
        for cmd in (f"gh pr merge 149 --auto --repo {REPO} --squash --admin --match-head-commit {SHA}",
                    f"gh pr merge 149 --repo {REPO} --merge --match-head-commit {SHA}",
                    f"gh pr merge 149 --repo {REPO} --squash --match-head-commit {SHA} --auto --auto"):
            with self.subTest(cmd=cmd), self.assertRaises(guard.Block):
                guard.inspect(payload(cmd))

    def test_merge_requires_live_verification(self):
        with patch.object(guard, "verify") as verify:
            guard.inspect(payload(COMMAND))
            verify.assert_called_once_with(REPO, 149, SHA)
        with patch.object(guard, "verify", side_effect=guard.Block("pending")):
            with self.assertRaises(guard.Block):
                guard.inspect(payload(COMMAND))

    def test_process_fails_closed_on_bad_input(self):
        p = subprocess.run([sys.executable, str(PATH)], input="not json",
                           text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(p.stdout)["action"], "block")

    def verify_with(self, missing=None, pending=None, failed=None, changed=False,
                    unresolved=False, api_error=False, repo=REPO,
                    required=frozenset({"repo-hygiene"}), auto=False,
                    merge_state="CLEAN", controlled=False, review_decision=""):
        names = QUALITY | required | {"SonarCloud Code Analysis", "PR evidence advisory"}
        pr = dict(state="OPEN", isDraft=False, headRefOid=SHA, baseRefName="main",
                  mergeStateStatus=merge_state, mergeable="MERGEABLE", reviewDecision=review_decision,
                  autoMergeRequest={"enabled": True} if auto else None)
        def fake_gh(*args):
            if api_error:
                raise guard.Block("API unavailable")
            if args[:2] == ("pr", "view"):
                return {**pr, "headRefOid": "b" * 40} if changed else pr
            if args[0] == "api" and args[1] == "graphql":
                return {"data": {"repository": {"pullRequest": {
                    "headRefOid": SHA, "reviewThreads": {
                        "nodes": [{"isResolved": not unresolved}],
                        "pageInfo": {"hasNextPage": False}}}}}}
            if args[0] == "api" and args[1].endswith("/protection"):
                return {}
            self.assertEqual(args, ("api", f"repos/{repo}/rules/branches/main"))
            rules = [{"type": "required_status_checks", "parameters": {
                "required_status_checks": [{"context": name} for name in sorted(required)]}}]
            if controlled:
                rules.append({"type": "update", "ruleset_source": repo})
            return rules
        def fake_pages(path):
            if "/reviews?" in path:
                return [[]]
            if "check-runs" not in path:
                return [[]]
            return [{"check_runs": [
                {"name": n, "head_sha": SHA,
                 "status": "in_progress" if n == pending else "completed",
                 "conclusion": "failure" if n == failed else "success"}
                for n in names if n != missing]}]
        with (patch.object(guard, "gh", side_effect=fake_gh),
              patch.object(guard, "pages", side_effect=fake_pages),
              patch.object(guard, "verify_local_policy", return_value=controlled)):
            return guard.verify(repo, 149, SHA)

    def test_blocked_merge_state_requires_the_controlled_route_and_passing_checks(self):
        args = {"repo": guard.CUSTOMIZATIONS_REPO, "merge_state": "BLOCKED"}
        self.assertIs(self.verify_with(**args, controlled=True), guard.CONTROLLED_MERGE_REQUIRED)
        with self.assertRaisesRegex(guard.Block, "not verified"):
            self.verify_with(**args)
        with self.assertRaisesRegex(guard.Block, "repo-hygiene"):
            self.verify_with(**args, controlled=True, missing="repo-hygiene")
        with self.assertRaisesRegex(guard.Block, "required review"):
            self.verify_with(**args, controlled=True, review_decision="REVIEW_REQUIRED")

    def test_complete_checks_pass_without_any_review(self):
        self.verify_with()

    def test_requirements_come_from_the_target_branch_in_each_repository(self):
        for repo, check in (("example/service", "integration-tests"),
                            ("other/documentation", "build-docs")):
            with self.subTest(repo=repo):
                self.verify_with(repo=repo, required={check})
                with self.assertRaisesRegex(guard.Block, check):
                    self.verify_with(repo=repo, required={check}, missing=check)

    def test_advisory_evidence_can_be_pending_unless_explicitly_required(self):
        context = "PR evidence advisory"
        self.verify_with(pending=context)
        with self.assertRaisesRegex(guard.Block, context):
            self.verify_with(pending=context, required={context})

    def test_missing_optional_check_and_missing_required_checks_are_distinct(self):
        self.verify_with(missing="tests")
        with self.assertRaisesRegex(guard.Block, "Effective required checks"):
            self.verify_with(required=set())

    def test_missing_pending_failed_changed_or_unresolved_block(self):
        cases = [{"missing": "repo-hygiene"}, {"pending": "Analyze (python)"},
                 {"failed": "SonarCloud Code Analysis"}, {"changed": True},
                 {"unresolved": True}, {"api_error": True}]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(guard.Block):
                self.verify_with(**case)


if __name__ == "__main__":
    unittest.main()
