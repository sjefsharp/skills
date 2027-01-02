import argparse
import contextlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode

import cli_safety
import pr_artifact
import pr_body

ROOT = Path(__file__).resolve().parents[1]
NAME = "pr-risk-artifact"
API_ENDPOINT = re.compile(
    r"repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pulls/[1-9][0-9]*"
    r"(?:/artifacts\?commit_oid=[0-9a-f]{40}&per_page=100)?"
)
BODY_SECTIONS = tuple(
    line for line in (ROOT / "assets/pr-body-template.md").read_text(encoding="utf-8").splitlines()
    if line.startswith("## ")
)


def github_api(endpoint):
    if not API_ENDPOINT.fullmatch(endpoint):
        raise ValueError("Invalid GitHub PR evidence endpoint")
    paginated = "/artifacts?" in endpoint
    flags = ["--paginate", "--slurp"] if paginated else []
    result = subprocess.run(
        ["gh", "api", "--hostname", "github.com", "-H", "Accept: application/vnd.github+json",
         *flags, "--", endpoint], capture_output=True, text=True, timeout=30,
    )
    if result.returncode:
        raise ValueError(f"GitHub could not read {endpoint}")
    data = json.loads(result.stdout)
    return [artifact for page in data for artifact in page] if paginated else data


def pull_request(endpoint, head):
    data = github_api(endpoint)
    if data["state"] != "open" or data["head"]["sha"] != head:
        raise ValueError("The pull request is closed or its head changed; recheck current evidence")
    return data


def named_artifacts(endpoint, head, name):
    query = urlencode({"commit_oid": head, "per_page": 100})
    versions = github_api(f"{endpoint}/artifacts?{query}")
    return [artifact for artifact in versions if artifact["name"] == name]


def artifact_version(endpoint, head, name=NAME):
    matches = named_artifacts(endpoint, head, name)
    if len(matches) != 1:
        raise ValueError("Expected one published PR risk artifact for the current head; rebuild or resolve duplicates")
    artifact = matches[0]
    if artifact["type"] != "embedded_html" or artifact["commit_oid"] != head:
        raise ValueError("Published PR risk artifact must be HTML bound to the exact PR head")
    return artifact


def snapshot(pull):
    return {
        "number": pull["number"],
        "url": pull["html_url"],
        "title": pull["title"],
        "base": pull["base"]["ref"],
        "head": pull["head"]["ref"],
        "head_sha": pull["head"]["sha"],
        "base_sha": pull["base"]["sha"],
    }


def validate_criteria(items):
    normalized = pr_body.normalize_criteria(items)
    if json.dumps(items, sort_keys=True) != json.dumps(normalized, sort_keys=True):
        raise ValueError("Acceptance criteria must match the published schema and canonical order")
    fields = {"command": "command", "file_exists": "path", "git_contains": "needle", "manual": "note"}
    for item in normalized:
        if not re.fullmatch(r"AC-[0-9]{2}", item["id"]) or any(character in item["statement"] for character in "\r\n"):
            raise ValueError("Invalid acceptance criterion ID or statement")
        if item["status"] not in pr_body.STATUSES:
            raise ValueError("Invalid acceptance criterion status")
        config = item["verification"]
        field = fields.get(config["type"])
        if not field or not isinstance(config.get(field), str) or not config[field].strip():
            raise ValueError("Invalid acceptance criterion verification")
        for key in ("evidence", "verified_at", "commit"):
            if item[key] is not None and not isinstance(item[key], str):
                raise ValueError("Invalid acceptance criterion evidence metadata")
        if item["commit"] is not None:
            cli_safety.safe_sha(item["commit"], "criterion commit")
        if item["verified_at"] is not None:
            cli_safety.safe_now(item["verified_at"], "criterion timestamp")


def verify_reports(pull, body, html):
    if not isinstance(body, str) or not body.strip():
        raise ValueError("Missing PR body; rebuild and publish the PR report")
    if len(body) > 60000:
        raise ValueError("PR body exceeds the report size limit")
    if not isinstance(html, str) or not html.strip() or len(html) > 1000000:
        raise ValueError("Missing or oversized HTML PR risk artifact")
    expected = snapshot(pull)
    head = expected["head_sha"]
    body_manifest = pr_body.extract_manifest(body)
    artifact_manifest = pr_artifact.extract_manifest(html)
    if body_manifest["schema_version"] != "pr-body/1" or artifact_manifest["schema_version"] != "pr-artifact/1":
        raise ValueError("Unexpected PR risk report schema")
    for manifest in (body_manifest, artifact_manifest):
        if any(manifest["pr"].get(field) != value for field, value in expected.items()):
            raise ValueError("PR risk report identity or revision has changed; rebuild both reports")
        if manifest["risk"]["freshness"] != {"status": "fresh", "head_sha": head}:
            raise ValueError("PR risk report freshness does not match the live PR head")
        for field in ("files_changed", "additions", "deletions"):
            actual = pull["changed_files" if field == "files_changed" else field]
            if manifest["change"].get(field) != actual:
                raise ValueError(f"PR risk report has stale {field}; rebuild against the live diff")
    if body_manifest["update"]["stale"] is not False:
        raise ValueError("PR body marks the evidence as stale")
    headings = [line for line in body.splitlines() if line in BODY_SECTIONS]
    if tuple(headings) != BODY_SECTIONS or body.splitlines()[0] != f"# {expected['title']}":
        raise ValueError("PR body managed template sections or title do not match")
    validate_criteria(body_manifest["acceptance_criteria"])
    validate_criteria(artifact_manifest["acceptance_criteria"])
    problems = pr_body.consistency_problems(body, body_manifest)
    problems += pr_body.evidence_problems(body_manifest, expected_head=head)
    if problems or pr_body.required_open(body_manifest) or not body_manifest["acceptance_criteria"]:
        raise ValueError("PR body checklist or required current-head acceptance evidence is incomplete")
    if body_manifest["risk"] != artifact_manifest["risk"] or body_manifest["acceptance_criteria"] != artifact_manifest["acceptance_criteria"]:
        raise ValueError("PR body and published artifact risk or acceptance evidence differ")
    if body_manifest["change"].get("diagram_type") != artifact_manifest["diagram"].get("type"):
        raise ValueError("PR body and published artifact disagree on the diagram type")
    if artifact_manifest["artifact"]["template"] != "pr-artifact-template.html":
        raise ValueError("Unexpected PR risk artifact template")
    display = re.search(r'<div id="pr-risk-freshness" class="verdict fresh">([^<]+)</div>', html)
    if not display or display.group(1).strip() != f"FRESH · {head[:7]}":
        raise ValueError("PR artifact visible freshness banner differs from the current head")
    rendered = re.findall(r'<div id="pr-risk-acceptance">([\s\S]*?)</div>', html)
    if rendered != [pr_artifact.acceptance_summary(artifact_manifest["acceptance_criteria"])]:
        raise ValueError("PR artifact visible acceptance summary differs from the verified manifest")
    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        invalid = pr_artifact.test_artifact(html, artifact_manifest, head_sha=head, require_fresh=True)
    if invalid:
        raise ValueError("PR risk artifact structure does not match the expected template")


def verify(repo, number, expected_head):
    repo = cli_safety.safe_repo(repo, "repository")
    number = cli_safety.safe_pr(number, "pull request")
    head = cli_safety.safe_sha(expected_head, "expected head")
    endpoint = f"repos/{repo}/pulls/{number}"
    pull = pull_request(endpoint, head)
    artifact = artifact_version(endpoint, head)
    verify_reports(pull, pull["body"], artifact["body"])
    current = pull_request(endpoint, head)
    if snapshot(current) != snapshot(pull) or current["body"] != pull["body"]:
        raise ValueError("PR metadata or body changed during verification; recheck before merging")
    if artifact_version(endpoint, head) != artifact:
        raise ValueError("Published PR risk artifact changed during verification; recheck before merging")


def main():
    parser = argparse.ArgumentParser(description="Check the PR body and published risk artifact for an exact live PR head")
    parser.add_argument("--repo", required=True, help="GitHub owner/repository")
    parser.add_argument("--pr", required=True, help="pull request number")
    parser.add_argument("--head", required=True, help="expected full PR head SHA")
    args = parser.parse_args()
    try:
        verify(args.repo, args.pr, args.head)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f"PR evidence check failed: {error}", file=sys.stderr)
        return 1
    print(f"PR body and published risk artifact are valid for {args.repo}#{args.pr} at {args.head}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
