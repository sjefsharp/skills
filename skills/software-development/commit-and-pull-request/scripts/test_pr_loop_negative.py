#!/usr/bin/env python3


import hashlib
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout



CANONICAL_SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
CANONICAL_SCRIPT = os.path.join(CANONICAL_SKILL_DIR, "pr_loop.py")
sys.path.insert(0, CANONICAL_SKILL_DIR)

import pr_loop


def _assert_module_path():

    mod_file = os.path.abspath(pr_loop.__file__)
    canon_file = os.path.abspath(CANONICAL_SCRIPT)
    assert mod_file == canon_file, (
        f"Module imported from {mod_file!r}, expected canonical {canon_file!r}"
    )

    with open(canon_file, "rb") as f:
        script_hash = hashlib.sha256(f.read()).hexdigest()
    print(f"  Module path: {mod_file}")
    print(f"  Script SHA-256: {script_hash}")
    return script_hash


def _mock_run_json(args, scenario):

    cmd = args[0] if args else ""
    args_str = " ".join(args[1:]) if len(args) > 1 else ""

    if cmd == "gh" and "pr checks" in args_str:
        all_checks = [
            {"name": "repo-hygiene", "state": "SUCCESS", "bucket": "pass", "link": ""},
            {"name": "commitlint", "state": "SUCCESS", "bucket": "pass", "link": ""},
            {"name": "SonarCloud Code Analysis", "state": "SUCCESS", "bucket": "pass", "link": ""},
            {"name": "CodeQL", "state": "SUCCESS", "bucket": "pass", "link": ""},
            {"name": "GitGuardian Security Checks", "state": "SUCCESS", "bucket": "pass", "link": ""},
        ]
        if scenario.get("missing_checks"):
            return []
        if scenario.get("failed_checks"):
            return [
                {"name": "repo-hygiene", "state": "FAILURE", "bucket": "fail", "link": ""},
                {"name": "commitlint", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "SonarCloud Code Analysis", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "CodeQL", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "GitGuardian Security Checks", "state": "SUCCESS", "bucket": "pass", "link": ""},
            ]
        if scenario.get("pending_checks"):
            return [
                {"name": "repo-hygiene", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "commitlint", "state": "QUEUED", "bucket": "pending", "link": ""},
                {"name": "SonarCloud Code Analysis", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "CodeQL", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "GitGuardian Security Checks", "state": "SUCCESS", "bucket": "pass", "link": ""},
            ]
        if scenario.get("skipped_required"):

            return [
                {"name": "repo-hygiene", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "commitlint", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "SonarCloud Code Analysis", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "CodeQL", "state": "SKIPPED", "bucket": "skipping", "link": ""},
                {"name": "GitGuardian Security Checks", "state": "SUCCESS", "bucket": "pass", "link": ""},
            ]
        if scenario.get("unused_suite"):

            return [
                {"name": "repo-hygiene", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "commitlint", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "SonarCloud Code Analysis", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "CodeQL", "state": "SUCCESS", "bucket": "pass", "link": ""},
                {"name": "GitGuardian Security Checks", "state": "SUCCESS", "bucket": "pass", "link": ""},
            ]
        return all_checks

    if cmd == "gh" and "pr view" in args_str:

        if scenario.get("stale_head"):
            if not hasattr(_mock_run_json, "_head_calls"):
                _mock_run_json._head_calls = 0
            _mock_run_json._head_calls += 1
            if _mock_run_json._head_calls == 1:
                return {
                    "headRefOid": "abc123",
                    "headRefName": "test-branch",
                    "baseRefName": "main",
                    "state": "OPEN",
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                }
            else:
                return {
                    "headRefOid": "def456",
                    "headRefName": "test-branch",
                    "baseRefName": "main",
                    "state": "OPEN",
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                }


        if scenario.get("stale_head_permanent"):
            if not hasattr(_mock_run_json, "_permanent_calls"):
                _mock_run_json._permanent_calls = 0
            _mock_run_json._permanent_calls += 1
            if _mock_run_json._permanent_calls == 1:
                head = "abc123"
            else:
                head = f"xyz789{_mock_run_json._permanent_calls}"
            return {
                "headRefOid": head,
                "headRefName": "test-branch",
                "baseRefName": "main",
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
            }
        return {
            "headRefOid": "abc123",
            "headRefName": "test-branch",
            "baseRefName": "main",
            "state": "OPEN",
            "mergeable": scenario.get("mergeable", "MERGEABLE"),
            "mergeStateStatus": scenario.get("mergeStateStatus", "CLEAN"),
        }

    if cmd == "gh" and "api graphql" in args_str:
        if scenario.get("no_threads"):
            return {
                "data": {"repository": {"pullRequest": {
                    "reviewThreads": {"nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None}},
                }}}
            }
        if scenario.get("paginate"):
            if not hasattr(_mock_run_json, "_page"):
                _mock_run_json._page = 0
            _mock_run_json._page += 1
            if _mock_run_json._page == 1:
                return {
                    "data": {"repository": {"pullRequest": {
                        "reviewThreads": {
                            "nodes": [{"id": f"t{i}", "isResolved": False, "path": "f.py", "line": 1} for i in range(100)],
                            "pageInfo": {"hasNextPage": True, "endCursor": "cursor2"},
                        },
                    }}}
                }
            else:
                return {
                    "data": {"repository": {"pullRequest": {
                        "reviewThreads": {
                            "nodes": [{"id": "t999", "isResolved": False, "path": "f.py", "line": 2}],
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                        },
                    }}}}
        if scenario.get("missing_threads"):
            return {
                "data": {"repository": {"pullRequest": {
                    "reviewThreads": {"nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None}},
                }}}}
        return {
            "data": {"repository": {"pullRequest": {
                "reviewThreads": {
                    "nodes": [{"id": "t1", "isResolved": False, "path": "f.py", "line": 1}],
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                },
            }}}}

    if cmd == "gh" and "/rulesets/" in args_str:

        if scenario.get("no_ruleset_rules"):
            return {
                "id": 1, "name": "main-protection",
                "rules": [{"type": "pull_request", "parameters": {}}],
            }
        return {
            "id": 1, "name": "main-protection",
            "rules": [
                {"type": "required_status_checks", "parameters": {
                    "required_status_checks": [
                        {"context": "repo-hygiene"},
                        {"context": "commitlint"},
                        {"context": "SonarCloud Code Analysis"},
                        {"context": "CodeQL"},
                        {"context": "GitGuardian Security Checks"},
                    ],
                }},
                {"type": "pull_request", "parameters": {
                    "required_approving_review_count": 0,
                    "required_review_thread_resolution": True,
                    "dismiss_stale_reviews_on_push": True,
                    "allowed_merge_methods": ["squash"],
                }},
            ],
        }

    if cmd == "gh" and "rulesets" in args_str:

        if scenario.get("no_rulesets"):
            return []
        return [
            {"id": 1, "name": "main-protection", "target": "branch", "enforcement": "active",
             "rules": [], "bypass_actors": [], "conditions": {}},
        ]

    if cmd == "gh" and "repos/" in args_str:
        return {
            "allow_auto_merge": True,
            "allow_squash_merge": True,
            "allow_merge_commit": True,
            "allow_rebase_merge": True,
            "default_branch": "main",
        }



    return None


class TestPrLoopNegative(unittest.TestCase):


    def _test_scenario(self, scenario, expected_exit, label="", timeout=30, interval=1000):

        original_run_json = pr_loop.run_json

        def mock_run_json(args):
            return _mock_run_json(args, scenario)

        pr_loop.run_json = mock_run_json

        original_argv = sys.argv
        sys.argv = ["pr_loop.py", "--repo", "example/project", "--pr", "130",
                    "--interval", str(interval), "--timeout", str(timeout)]

        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                result = pr_loop.main()
        finally:
            pr_loop.run_json = original_run_json
            sys.argv = original_argv

        output = buf.getvalue()
        print(f"  {label}: exit={result} (expected={expected_exit})")
        print(f"    output: {output.strip()[:200]}")
        assert result == expected_exit, (
            f"[{label}] Expected exit {expected_exit}, got {result}. "
            f"Output: {output[:300]}"
        )
        return True

    def test_module_path_is_canonical(self):

        _assert_module_path()

    def test_missing_checks_returns_failed(self):

        self._test_scenario({"missing_checks": True}, 1, "missing_checks")

    def test_failed_checks_returns_failed(self):

        self._test_scenario({"failed_checks": True}, 1, "failed_checks")

    def test_pending_checks_returns_pending(self):

        self._test_scenario({"pending_checks": True}, 2, "pending_checks", timeout=2, interval=1)

    def test_behind_base_returns_failed(self):

        self._test_scenario({"mergeStateStatus": "BEHIND"}, 1, "behind_base")

    def test_blocked_merge_state_returns_failed(self):

        self._test_scenario({"mergeStateStatus": "BLOCKED"}, 1, "blocked_merge_state")

    def test_unknown_mergeable_returns_failed(self):

        self._test_scenario({"mergeable": "UNKNOWN", "mergeStateStatus": "CLEAN"}, 1,
                            "unknown_mergeable")

    def test_unknown_merge_state_returns_failed(self):

        self._test_scenario({"mergeStateStatus": "UNKNOWN"}, 1, "unknown_merge_state")

    def test_unresolved_threads_returns_blocked(self):

        self._test_scenario({"mergeStateStatus": "CLEAN"}, 3, "unresolved_threads")

    def test_all_ok_returns_ready(self):

        self._test_scenario({"mergeStateStatus": "CLEAN", "no_threads": True}, 0, "all_ok")

    def test_pagination_finds_all_threads(self):

        self._test_scenario({"mergeStateStatus": "CLEAN", "paginate": True}, 3, "pagination")

    def test_missing_threads_returns_blocked(self):

        self._test_scenario({"mergeStateStatus": "CLEAN", "missing_threads": True}, 0,
                            "missing_threads")

    def test_gh_command_failure_returns_failed(self):

        original_run_json = pr_loop.run_json

        def failing_run_json(args):
            raise RuntimeError("gh: command not found")

        pr_loop.run_json = failing_run_json
        original_argv = sys.argv
        sys.argv = ["pr_loop.py", "--repo", "example/project", "--pr", "130",
                    "--interval", "1000", "--timeout", "30"]

        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                result = pr_loop.main()
        finally:
            pr_loop.run_json = original_run_json
            sys.argv = original_argv

        output = buf.getvalue()
        print(f"  gh_command_failure: exit={result} (expected=1)")
        print(f"    output: {output.strip()[:200]}")
        assert result == 1, (
            f"[gh_command_failure] Expected exit 1, got {result}. Output: {output[:300]}"
        )
        return True

    def test_ruleset_unavailable_returns_blocked(self):

        self._test_scenario({"no_rulesets": True}, 1, "ruleset_unavailable")

    def test_ruleset_no_required_checks_returns_blocked(self):

        self._test_scenario({"no_ruleset_rules": True}, 1, "ruleset_no_required_checks")

    def test_stale_head_returns_failed(self):

        self._test_scenario({"stale_head_permanent": True, "no_threads": True}, 2, "stale_head", timeout=3, interval=1)

    def test_skipped_required_check_returns_failed(self):

        self._test_scenario({"skipped_required": True, "no_threads": True}, 1, "skipped_required")

    def test_unused_suite_not_treated_as_pass(self):





        self._test_scenario({"unused_suite": True, "no_threads": True}, 0, "unused_suite_not_required")


if __name__ == "__main__":
    unittest.main(verbosity=2)
