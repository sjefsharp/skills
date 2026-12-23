#!/usr/bin/env python3

import json
import os
import re
import shlex
import subprocess
import sys
from urllib.parse import quote

POLICY = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "software_factory_merge_policy.json")


def extra_checks(repo):

    with open(POLICY, encoding="utf-8") as f:
        policy = json.load(f)
    entry = policy.get("repositories", {}).get(repo.lower(), {})
    checks = entry.get("additional_required_checks", [])
    if not isinstance(checks, list) or not all(isinstance(x, str) and x for x in checks):
        raise Block("Invalid project merge policy")
    return set(checks)


class Block(Exception):
    pass


def gh(*args):
    try:
        p = subprocess.run(["gh", *args], text=True, capture_output=True,
                           timeout=20, check=False,
                           env={**os.environ, "GH_PROMPT_DISABLED": "1",
                                "GH_NO_UPDATE_NOTIFIER": "1", "NO_COLOR": "1"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Block("GitHub verification unavailable") from exc
    if p.returncode:
        raise Block("GitHub verification failed: " + p.stderr.strip()[:250])
    try:
        return json.loads(p.stdout)
    except ValueError as exc:
        raise Block("Invalid GitHub response") from exc


def pages(path):
    data = gh("api", "--paginate", "--slurp", path)
    if not isinstance(data, list):
        raise Block("Invalid paginated GitHub response")
    return data


def verify(repo, number, expected):
    owner, name = repo.split("/")
    fields = "state,isDraft,headRefOid,baseRefName,mergeStateStatus,mergeable,reviewDecision,autoMergeRequest"

    def view():
        return gh("pr", "view", str(number), "--repo", repo, "--json", fields)

    pr = view()
    if (pr.get("state") != "OPEN" or pr.get("isDraft") or
            pr.get("headRefOid") != expected or not pr.get("baseRefName")):
        raise Block("PR must be open, non-draft and match the supplied head")
    if pr.get("mergeStateStatus") != "CLEAN" or pr.get("mergeable") != "MERGEABLE":
        raise Block("GitHub merge state is not CLEAN / MERGEABLE")
    if pr.get("reviewDecision") == "CHANGES_REQUESTED":
        raise Block("Changes were requested")
    if pr.get("autoMergeRequest"):
        raise Block("An auto-merge request is already active; disable it and recheck")

    base = quote(pr["baseRefName"], safe="")
    rules = gh("api", f"repos/{repo}/rules/branches/{base}")
    requirements = [r for rule in rules if rule.get("type") == "required_status_checks"
                    for r in (rule.get("parameters") or {}).get("required_status_checks", [])]
    try:
        classic = gh("api", f"repos/{repo}/branches/{base}/protection")
    except Block as exc:


        if "HTTP 404" not in str(exc) or not (gh("api", f"repos/{repo}").get("permissions") or {}).get("admin"):
            raise
        classic = {}
    checks = classic.get("required_status_checks") or {}
    requirements += [{"context": c} for c in checks.get("contexts", [])]
    requirements += [{"context": c.get("context"), "integration_id": c.get("app_id")}
                     for c in checks.get("checks", []) if c.get("app_id") not in (None, -1)]
    if not requirements:
        raise Block("Effective required checks could not be established")
    required = {r["context"] for r in requirements if r.get("context")} | extra_checks(repo)
    if not required:
        raise Block("No required checks")

    runs = [r for page in pages(f"repos/{repo}/commits/{expected}/check-runs?filter=latest&per_page=100")
            for r in page.get("check_runs", [])]
    statuses = [s for page in pages(f"repos/{repo}/commits/{expected}/statuses?per_page=100")
                for s in page]
    latest = {}
    for s in statuses:
        latest.setdefault(s.get("context"), s)
    names = {r.get("name") for r in runs} | set(latest)
    missing = required - names
    if missing:
        raise Block("Missing current-head checks: " + ", ".join(sorted(missing)))
    for r in runs:
        if (r.get("head_sha") != expected or r.get("status") != "completed"
                or r.get("conclusion") != "success"):
            raise Block("Check not successful on current head: " + str(r.get("name")))
    for name, s in latest.items():
        if s.get("state") != "success":
            raise Block("Commit status not successful: " + str(name))
    for req in requirements:
        app_id = req.get("integration_id")
        if app_id is not None and not any(
                r.get("name") == req.get("context") and
                (r.get("app") or {}).get("id") == app_id for r in runs):
            raise Block("Required check from expected app missing: " + str(req.get("context")))

    query = """query($owner:String!,$name:String!,$n:Int!,$cursor:String) {
      repository(owner:$owner,name:$name) { pullRequest(number:$n) {
        headRefOid reviewThreads(first:100,after:$cursor) {
          nodes { isResolved } pageInfo { hasNextPage endCursor }
        }
      } }
    }"""
    cursor = None
    while True:
        args = ["api", "graphql", "-f", "query=" + query, "-f", f"owner={owner}",
                "-f", f"name={name}", "-F", f"n={number}"]
        if cursor:
            args += ["-f", "cursor=" + cursor]
        result = gh(*args)
        if result.get("errors"):
            raise Block("GitHub review-thread query failed")
        data = result["data"]["repository"]["pullRequest"]
        if data["headRefOid"] != expected:
            raise Block("PR head changed during verification")
        threads = data["reviewThreads"]
        if any(not t.get("isResolved") for t in threads["nodes"]):
            raise Block("Unresolved review threads")
        info = threads["pageInfo"]
        if not info["hasNextPage"]:
            break
        if not info["endCursor"] or info["endCursor"] == cursor:
            raise Block("Invalid review-thread pagination")
        cursor = info["endCursor"]
    if view() != pr:
        raise Block("PR state changed during verification; recheck")


def inspect(payload):
    name = payload.get("tool_name")
    args = payload.get("tool_input") or {}
    if isinstance(name, str) and re.search(
            r"merge.*pull.?request|pull.?request.*merge|enable.*auto.?merge", name, re.I):
        raise Block("Direct merge tools are blocked; use the verified terminal command")
    if isinstance(name, str) and "github" in name.lower() and isinstance(args, dict):
        if str(args.get("method") or args.get("action") or "").lower() in {
                "merge", "merge_pull_request", "enable_auto_merge"}:
            raise Block("Direct GitHub merge actions are blocked")
    if name not in ("terminal", "execute_code"):
        return
    command = str(args.get("command") or args.get("code") or "")

    gh_merge = bool(re.search(r"\bgh\b[^\n;&|]*?\bpr\s+merge\b", command))
    api_merge = bool(re.search(r"pulls/[^\s'\"/]+/merge\b|\bmergePullRequest\b|"
                               r"\benablePullRequestAutoMerge\b|\benablePullRequestAutoMergeById\b",
                               command, re.I))
    if api_merge:
        raise Block("Direct merge APIs are blocked; use the verified merge command")
    if re.search(r"\bgit\s+push\b", command):
        if re.search(r"(?:\bmain\b|\bmaster\b|--mirror\b|--all\b)", command):
            raise Block("Direct pushes to a protected branch are blocked")
    if not gh_merge:
        return


    if name != "terminal" or re.search(r"[;&|\n\r`$<>]", command):
        raise Block("Run the merge as a standalone literal terminal command")
    try:
        words = shlex.split(command)
    except ValueError as exc:
        raise Block("Malformed merge command") from exc
    if words[:3] != ["gh", "pr", "merge"] or len(words) != 9:
        raise Block("Use gh pr merge N --repo OWNER/REPO --squash --match-head-commit SHA")
    number = words[3]
    tail = words[4:]
    if (not number.isdigit() or tail[0] != "--repo" or tail[2] != "--squash"
            or tail[3] != "--match-head-commit"):
        raise Block("Auto-merge, admin bypass and alternate merge forms are blocked")
    repo, sha = tail[1], tail[4]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise Block("An explicit owner/repository is required")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Block("A literal full verified head SHA is required")
    verify(repo.lower(), int(number), sha)


def main():
    try:
        inspect(json.load(sys.stdin))
    except Exception as exc:
        print(json.dumps({"action": "block", "message": f"Software Factory PR guard: {exc}"}))
        return
    print(json.dumps({"action": "allow"}))


if __name__ == "__main__":
    main()
