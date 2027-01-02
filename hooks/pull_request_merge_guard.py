import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote


LIVE_EVIDENCE_CHECKED = object()
CONTROLLED_MERGE_REQUIRED = object()
CUSTOMIZATIONS_REPO = "sjefsharp/agent-customizations"


class Block(Exception):
    pass


MERGE_USAGE = ("Use gh pr merge N --repo OWNER/REPO --squash --match-head-commit SHA "
               "[--auto]; admin bypass and alternate merge forms are blocked")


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


def verify_local_policy(repo, number, expected, title, required, controlled=False):
    if repo != CUSTOMIZATIONS_REPO:
        return False
    root = Path(__file__).resolve().parents[1]
    if "PR conventions" in required:
        checker = root / "node_modules/@commitlint/cli/cli.js"
        if not checker.is_file():
            raise Block("Install pinned Commitlint dependencies in the shared checkout before requiring PR conventions")
        result = subprocess.run(
            ["node", str(checker), "--strict"], cwd=root, input=title + "\n",
            text=True, capture_output=True, timeout=30,
        )
        if result.returncode:
            raise Block("Live PR title failed commit lint; validate the title and install the pinned Node dependencies")
    if "PR evidence" not in required and not controlled:
        return False
    result = subprocess.run(
        [sys.executable, "-B", str(root / "skills/pr-risk-artifact/scripts/verify_pr_evidence.py"),
         "--repo", repo, "--pr", str(number), "--head", expected],
        cwd=root, text=True, capture_output=True, timeout=90,
    )
    if result.returncode:
        raise Block(result.stderr.strip()[:500] or "Live PR evidence could not be verified")
    return True


def verify(repo, number, expected):
    owner, name = repo.split("/")
    fields = "state,isDraft,title,headRefOid,baseRefName,mergeStateStatus,mergeable,reviewDecision,autoMergeRequest"

    def view():
        return gh("pr", "view", str(number), "--repo", repo, "--json", fields)

    pr = view()
    if (pr.get("state") != "OPEN" or pr.get("isDraft") or
            pr.get("headRefOid") != expected or not pr.get("baseRefName")):
        raise Block("PR must be open, non-draft and match the supplied head")
    if pr.get("mergeable") != "MERGEABLE":
        raise Block("GitHub has not verified that the PR can merge without conflicts")
    if pr.get("reviewDecision") in ("CHANGES_REQUESTED", "REVIEW_REQUIRED"):
        raise Block("GitHub reports requested changes or a required review")
    base = quote(pr["baseRefName"], safe="")
    rules = gh("api", f"repos/{repo}/rules/branches/{base}")
    controlled = repo == CUSTOMIZATIONS_REPO and base == "main" and any(
        rule.get("type") == "update" and rule.get("ruleset_source") == repo for rule in rules
    )
    accepted_states = ("CLEAN", "BLOCKED") if controlled else ("CLEAN",)
    if pr.get("mergeStateStatus") not in accepted_states:
        raise Block("GitHub has not verified that the PR is ready for its merge route")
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
    required = {r["context"] for r in requirements if r.get("context")}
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
        if r.get("name") == "PR evidence advisory" and r.get("name") not in required:
            continue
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

    verify_review_threads(owner, name, number, expected)
    if view() != pr:
        raise Block("PR state changed during verification; recheck")
    if verify_local_policy(repo, number, expected, pr.get("title", ""), required, controlled):
        if pr.get("autoMergeRequest"):
            raise Block("Disable existing auto-merge before requesting a live evidence merge")
        return CONTROLLED_MERGE_REQUIRED if controlled else LIVE_EVIDENCE_CHECKED
    return pr.get("autoMergeRequest")


def verify_review_threads(owner, name, number, expected):
    query = """query($owner:String!,$name:String!,$n:Int!,$cursor:String) {
      repository(owner:$owner,name:$name) { pullRequest(number:$n) {
        headRefOid reviewDecision reviewThreads(first:100,after:$cursor) {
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
        if data.get("reviewDecision") in ("CHANGES_REQUESTED", "REVIEW_REQUIRED"):
            raise Block("GitHub reports requested changes or a required review")
        threads = data["reviewThreads"]
        if any(not t.get("isResolved") for t in threads["nodes"]):
            raise Block("Unresolved review threads")
        info = threads["pageInfo"]
        if not info["hasNextPage"]:
            break
        if not info["endCursor"] or info["endCursor"] == cursor:
            raise Block("Invalid review-thread pagination")
        cursor = info["endCursor"]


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
    if words[:3] != ["gh", "pr", "merge"] or len(words) < 9:
        raise Block(MERGE_USAGE)
    number = words[3]
    if not number.isdigit():
        raise Block(MERGE_USAGE)
    options = {}
    auto = False
    index = 4
    while index < len(words):
        flag = words[index]
        if flag == "--auto":
            if auto:
                raise Block(MERGE_USAGE)
            auto = True
            index += 1
        elif flag in ("--repo", "--match-head-commit"):
            if flag in options or index + 1 >= len(words):
                raise Block(MERGE_USAGE)
            options[flag] = words[index + 1]
            index += 2
        elif flag == "--squash":
            if "--squash" in options:
                raise Block(MERGE_USAGE)
            options[flag] = True
            index += 1
        else:
            raise Block(MERGE_USAGE)
    if set(options) != {"--repo", "--squash", "--match-head-commit"}:
        raise Block(MERGE_USAGE)
    repo, sha = options["--repo"], options["--match-head-commit"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise Block("An explicit owner/repository is required")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Block("A literal full verified head SHA is required")
    auto_merge_request = verify(repo.lower(), int(number), sha)
    if auto_merge_request is CONTROLLED_MERGE_REQUIRED:
        if auto:
            raise Block("The controlled workflow checks live evidence; remove --auto")
        dispatch = ["gh", "workflow", "run", "controlled-quality-merge.yml", "--repo", repo.lower(),
                    "--ref", "main", "-f", f"pr={number}", "-f", f"head={sha}"]
        return {"action": "modify", "args": {"command": shlex.join(dispatch)}}
    if auto_merge_request is LIVE_EVIDENCE_CHECKED:
        if auto:
            raise Block("Live evidence was checked for an immediate merge; remove --auto")
        return None
    if not auto and not auto_merge_request:
        return {"action": "modify", "args": {"command": shlex.join([*words, "--auto"])}}


def main():
    try:
        directive = inspect(json.load(sys.stdin))
    except Exception as exc:
        print(json.dumps({"action": "block", "message": f"Pull request merge guard: {exc}"}))
        return
    print(json.dumps(directive or {"action": "allow"}))


if __name__ == "__main__":
    main()
