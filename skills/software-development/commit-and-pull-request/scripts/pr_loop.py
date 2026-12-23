#!/usr/bin/env python3


from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time


PENDING_STATES = {"QUEUED", "IN_PROGRESS", "WAITING", "PENDING"}
FAIL_STATES = {"FAILURE", "CANCELED", "TIMED_OUT", "ACTION_REQUIRED"}



OK_STATES = {"SUCCESS"}


BLOCKED_MERGE_STATES = {"BEHIND", "BLOCKED", "UNKNOWN", "DRAFT", "HAS_AMBIGUOUS_REF", "UNSTABLE"}

CLEAN_MERGE_STATE = "CLEAN"
MERGEABLE_MERGEABLE = "MERGEABLE"


def run_json(args: list[str]) -> dict | list | None:
    result = subprocess.run(args, text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    text = result.stdout.strip()
    return json.loads(text) if text else None


def get_checks(pr: int, repo: str) -> list[dict]:
    return run_json(["gh", "pr", "checks", str(pr), "--json", "name,state,bucket,link", "--repo", repo]) or []


def get_pr_view(pr: int, repo: str) -> dict | None:
    return run_json(["gh", "pr", "view", str(pr), "--json",
                     "headRefOid,headRefName,baseRefName,state,mergeable,mergeStateStatus", "--repo", repo])


def get_threads(repo: str, pr: int) -> list[dict]:
    owner, name = repo.split("/")
    all_threads = []
    after = None
    while True:
        after_clause = f', after: "{after}"' if after else ''
        query = (
            '{ repository(owner: "' + owner + '", name: "' + name + '") '
            '{ pullRequest(number: ' + str(pr) + ') '
            '{ reviewThreads(first: 100' + after_clause + ') { '
            'nodes { id isResolved path line }'
            ' pageInfo { hasNextPage endCursor } } } } }'
        )
        data = run_json(["gh", "api", "graphql", "-f", "query=" + query])
        if not data:
            break
        try:
            pr_data = data["data"]["repository"]["pullRequest"]
            threads = pr_data["reviewThreads"]["nodes"]
            page_info = pr_data["reviewThreads"]["pageInfo"]
        except (KeyError, TypeError) as exc:
            raise RuntimeError(f"Unexpected GraphQL response: {data}") from exc
        all_threads.extend([t for t in threads if t])
        if not page_info.get("hasNextPage"):
            break
        after = page_info["endCursor"]
    return all_threads


def get_repo_settings(repo: str) -> dict:
    return run_json(["gh", "api", f"repos/{repo}"]) or {}


def get_ruleset_required_checks(repo: str) -> set[str]:

    data = run_json(["gh", "api", f"repos/{repo}/rulesets"]) or []
    required: set[str] = set()
    for ruleset in data:
        if not isinstance(ruleset, dict):
            continue
        rs_id = ruleset.get("id")
        if not rs_id:
            continue

        detail = run_json(["gh", "api", f"repos/{repo}/rulesets/{rs_id}"]) or {}
        rules = detail.get("rules") or []
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            params = rule.get("parameters") or {}
            checks = params.get("required_status_checks") or []
            for c in checks:
                if isinstance(c, dict) and "context" in c:
                    required.add(c["context"])
    return required


def ruleset_available(repo: str) -> bool:

    data = run_json(["gh", "api", f"repos/{repo}/rulesets"]) or []
    if not data:
        return False
    for ruleset in data:
        if not isinstance(ruleset, dict):
            continue
        rs_id = ruleset.get("id")
        if not rs_id:
            continue
        detail = run_json(["gh", "api", f"repos/{repo}/rulesets/{rs_id}"]) or {}
        rules = detail.get("rules") or []
        for rule in rules:
            if isinstance(rule, dict) and rule.get("type") == "required_status_checks":
                return True
    return False


def merge_state_blocks_merge(pr_view: dict | None) -> tuple[bool, str]:

    if not pr_view:
        return True, "no PR view data available"
    status = pr_view.get("mergeStateStatus", "")
    mergeable = pr_view.get("mergeable", "")
    head = pr_view.get("headRefOid", "?")
    base = pr_view.get("baseRefName", "?")

    if status in BLOCKED_MERGE_STATES:
        return True, f"mergeStateStatus={status} (head={head}, base={base})"
    if status != CLEAN_MERGE_STATE:
        return True, f"mergeStateStatus={status!r} (head={head}, base={base})"
    if mergeable != MERGEABLE_MERGEABLE:
        return True, f"mergeable={mergeable!r} (head={head}, base={base})"
    return False, ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Poll a PR until checks are terminal and review threads are resolved.")
    parser.add_argument("--repo", required=True, help="OWNER/REPO")
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--interval", type=int, default=15)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    started = time.monotonic()
    while True:
        try:
            checks = get_checks(args.pr, args.repo)
            threads = get_threads(args.repo, args.pr)
            pr_view = get_pr_view(args.pr, args.repo)
        except Exception as exc:
            print(f"ERROR: {exc}")
            return 1


        if not checks:
            print("ERROR: no check runs found on PR; required checks missing")
            return 1

        pending = [item for item in checks if item.get("state") in PENDING_STATES]
        failed = [item for item in checks if item.get("state") in FAIL_STATES]
        unresolved = [thread for thread in threads if not thread.get("isResolved")]


        if not ruleset_available(args.repo):
            print("BLOCKED: effective ruleset unavailable; cannot establish required checks")
            return 1


        required_checks = get_ruleset_required_checks(args.repo)
        check_names = {item.get("name") for item in checks}
        missing_required = sorted(required_checks - check_names)
        if missing_required:
            print(f"MISSING REQUIRED CHECKS: {', '.join(missing_required)}")
            return 1



        skipped_or_neutral_required = [
            item for item in checks
            if item.get("state") in {"SKIPPED", "NEUTRAL"}
            and item.get("name") in required_checks
        ]
        if skipped_or_neutral_required:
            for item in skipped_or_neutral_required:
                print(f"SKIPPED/NEUTRAL REQUIRED CHECK: {item.get('name')} ({item.get('state')})")
            return 1


        blocks, reason = merge_state_blocks_merge(pr_view)
        if blocks:
            print(f"BLOCKED: {reason}")
            return 1

        if args.verbose:
            print(f"checks={len(checks)} pending={len(pending)} failed={len(failed)} "
                  f"threads={len(threads)} unresolved={len(unresolved)} "
                  f"missing_required={len(missing_required)}")

        if failed:
            for item in failed:
                print(f"FAILED CHECK: {item.get('name')} ({item.get('state')}) {item.get('link', '')}")
            return 1

        if pending:
            if time.monotonic() - started >= args.timeout:
                print(f"TIMEOUT after {args.timeout}s; pending: {', '.join(item.get('name', '?') for item in pending)}")
                return 2
            time.sleep(max(1, args.interval))
            continue

        if unresolved:
            for thread in unresolved:
                print(f"UNRESOLVED THREAD: {thread.get('id')} {thread.get('path') or '?'} line {thread.get('line') or '?'}")
            return 3



        fresh_view = get_pr_view(args.pr, args.repo)
        if fresh_view:
            fresh_head = fresh_view.get("headRefOid")
            original_head = pr_view.get("headRefOid")
            if fresh_head and original_head and fresh_head != original_head:
                if time.monotonic() - started >= args.timeout:
                    print(f"TIMEOUT after {args.timeout}s; head changed during verification "
                          f"({original_head[:8]} -> {fresh_head[:8]})")
                    return 2
                print(f"HEAD CHANGED during verification: {original_head[:8]} -> {fresh_head[:8]}; re-looping")
                time.sleep(max(1, args.interval))
                continue

            fresh_blocks, fresh_reason = merge_state_blocks_merge(fresh_view)
            if fresh_blocks:
                print(f"BLOCKED (re-check): {fresh_reason}")
                return 1

        print("READY: all required checks terminal SUCCESS and all review threads resolved.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
