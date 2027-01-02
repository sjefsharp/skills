import argparse
import json
import subprocess
import sys
from pathlib import Path

import cli_safety

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import pr_artifact
import pr_body
from verify_pr_evidence import artifact_version, named_artifacts


def gh_auth_status(env):
    return subprocess.run(["gh", "auth", "status"], capture_output=True, text=True, env=env)


def gh_extension_list(env):
    return subprocess.run(["gh", "extension", "list"], capture_output=True, text=True, env=env)


def gh_pr_view(pr, repo, env):
    pr = cli_safety.safe_pr(pr, "pull request")
    cmd = ["gh", "pr", "view", str(pr), "--json", "number,url,headRefOid,body"]
    if repo:
        cmd.extend(["--repo", cli_safety.safe_repo(repo, "repository")])
    return subprocess.run(cmd, capture_output=True, text=True, env=env)


def publish_argv(pr, url, body, artifact, name, repo, bound):
    pr = cli_safety.safe_pr(pr, "pull request")
    name = cli_safety.safe_name(name, "artifact name")
    allowed = cli_safety.allowed_roots(SKILL_ROOT)
    cli_safety.safe_path(body, allowed, "body", must_exist=True, want_file=True)
    artifact_path = cli_safety.safe_path(artifact, allowed, "artifact", must_exist=True, want_file=True)
    if repo:
        repo = cli_safety.safe_repo(repo, "repository")
    url = cli_safety.safe_url(url, "pull request URL")
    commit_oid = cli_safety.safe_sha(bound, "artifact revision")
    artifact_cmd = ["gh", "pr-artifact", "publish", url, "--name", name, "--commit", commit_oid, str(artifact_path)]
    body_cmd = ["gh", "pr", "edit", str(pr), "--body-file", "-"]
    if repo:
        body_cmd.extend(["--repo", repo])
    return artifact_cmd, body_cmd


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pr", required=True)
    parser.add_argument("--body", required=True)
    parser.add_argument("--artifact", required=True)
    parser.add_argument("--name", default="pr-risk-artifact")
    parser.add_argument("--repo")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--confirm-publish", action="store_true")
    parser.add_argument("--force-stale", action="store_true")
    args = parser.parse_args()

    env = None
    auth = gh_auth_status(env)
    if auth.returncode != 0:
        print("error: gh is not authenticated; run 'gh auth login' first", file=sys.stderr)
        return 2
    extensions = gh_extension_list(env)
    if "gh-pr-artifact" not in extensions.stdout:
        print("error: gh-pr-artifact extension is not installed; run 'gh extension install github/gh-pr-artifact'", file=sys.stderr)
        return 2
    view = gh_pr_view(args.pr, args.repo, env)
    if view.returncode != 0:
        print("error: unable to read the pull request with gh", file=sys.stderr)
        print(view.stderr, file=sys.stderr)
        return 2
    try:
        data = json.loads(view.stdout)
        number = data["number"]
        url = data["url"]
        current = data["headRefOid"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"error: unexpected gh output: {exc}", file=sys.stderr)
        return 2
    try:
        artifact_path = cli_safety.safe_path(args.artifact, cli_safety.allowed_roots(SKILL_ROOT), "artifact", must_exist=True, want_file=True)
        manifest = pr_artifact.extract_manifest(artifact_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: unreadable PR artifact manifest: {exc}", file=sys.stderr)
        return 2
    bound = manifest["risk"]["freshness"].get("head_sha")
    if bound != current and not args.force_stale:
        print(
            f"error: artifact is stale (manifest {bound or 'unknown'} != current {current}); "
            "rerun rebuild_pr_report.py before publishing",
            file=sys.stderr,
        )
        return 1
    try:
        body_path = cli_safety.safe_path(args.body, cli_safety.allowed_roots(SKILL_ROOT), "body", must_exist=True, want_file=True)
        body_text = body_path.read_text(encoding="utf-8")
        body_manifest = pr_body.extract_manifest(body_text)
        problems = pr_body.consistency_problems(body_text, body_manifest) + pr_body.evidence_problems(body_manifest)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: unreadable PR body manifest: {exc}", file=sys.stderr)
        return 2
    body_pr = body_manifest["pr"]
    artifact_pr = manifest["pr"]
    if not bound or body_pr.get("head_sha") != bound or artifact_pr.get("head_sha") != bound:
        problems.append("body and artifact must describe the same revision")
    if body_pr.get("number") != number or artifact_pr.get("number") != number:
        problems.append("body and artifact must describe the target pull request")
    if body_manifest["acceptance_criteria"] != manifest["acceptance_criteria"]:
        problems.append("body and artifact acceptance evidence must match")
    if problems:
        print("error: " + "; ".join(problems), file=sys.stderr)
        return 1
    artifact_cmd, body_cmd = publish_argv(args.pr, url, args.body, args.artifact, args.name, args.repo, bound)
    if args.dry_run:
        print(" ".join(artifact_cmd))
        print(" ".join(body_cmd))
        print("dry run: no changes published")
        return 0
    if not args.confirm_publish:
        print("error: refusing to publish without --confirm-publish", file=sys.stderr)
        return 2
    try:
        repo = args.repo or cli_safety.safe_repo("/".join(url.split("/")[3:5]))
        endpoint = f"repos/{repo}/pulls/{number}"
        existing = [artifact for artifact in named_artifacts(endpoint, bound, args.name)
                    if artifact["commit_oid"] == bound]
        if len(existing) > 1:
            raise ValueError("Multiple artifacts already use this name at the selected head")
        if existing:
            account = subprocess.check_output(["gh", "api", "--hostname", "github.com", "user"],
                                              text=True, timeout=30)
            if existing[0]["creator"]["id"] != json.loads(account)["id"]:
                raise ValueError("The existing artifact belongs to another publisher; have that publisher update it")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"error: cannot publish the artifact: {exc}", file=sys.stderr)
        return 1
    print(f"publishing artifact bound to {bound or 'unknown'} (current {current})")
    artifact_result = subprocess.run(artifact_cmd, capture_output=True, text=True)
    if artifact_result.stdout:
        print(artifact_result.stdout, end="")
    if artifact_result.stderr:
        print(artifact_result.stderr, end="", file=sys.stderr)
    if artifact_result.returncode != 0:
        print("error: artifact publication failed; the PR body was not updated", file=sys.stderr)
        return 1
    try:
        stored = artifact_version(endpoint, bound, args.name)
        if stored.get("body") != artifact_path.read_text(encoding="utf-8"):
            raise ValueError("stored artifact body differs from the submitted file")
        confirmation = gh_pr_view(args.pr, args.repo, env)
        if confirmation.returncode != 0 or json.loads(confirmation.stdout).get("headRefOid") != current:
            raise ValueError("PR head changed or could not be verified")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"error: artifact published but readback failed; body was not updated: {exc}", file=sys.stderr)
        return 1
    body_text = pr_body.preserve_changelog_reason(body_text, json.loads(confirmation.stdout).get("body"))
    body_result = subprocess.run(body_cmd, input=body_text, capture_output=True, text=True)
    if body_result.stdout:
        print(body_result.stdout, end="")
    if body_result.stderr:
        print(body_result.stderr, end="", file=sys.stderr)
    if body_result.returncode != 0:
        print("error: artifact published but the PR body update failed", file=sys.stderr)
        return 1
    try:
        confirmation = gh_pr_view(args.pr, args.repo, env)
        updated = json.loads(confirmation.stdout) if confirmation.returncode == 0 else {}
        if updated.get("headRefOid") != current or (updated.get("body") or "").rstrip("\n") != body_text.rstrip("\n"):
            raise ValueError("PR head or saved body differs from the expected update")
    except (ValueError, TypeError) as exc:
        print(f"error: artifact and body were written but final readback failed: {exc}", file=sys.stderr)
        return 1
    print(f"published artifact {args.name} and updated PR {number}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except cli_safety.CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
