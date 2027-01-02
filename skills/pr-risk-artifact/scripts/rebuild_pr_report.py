import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import cli_safety

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"


def collect_argv(repo, pr, git_dir, out, now, workdir):
    allowed = cli_safety.allowed_roots(SKILL_ROOT, workdir)
    repo = cli_safety.safe_repo(repo, "repository")
    pr = cli_safety.safe_pr(pr, "pull request")
    git_dir = cli_safety.safe_path(git_dir, allowed, "git directory", must_exist=True, want_dir=True)
    out = cli_safety.safe_path(out, allowed, "context output", must_exist=False)
    out.parent.mkdir(parents=True, exist_ok=True)
    return [sys.executable, str(SCRIPTS / "collect_pr_context.py"), "--repo", repo, "--pr", str(pr), "--git-dir", str(git_dir), "--out", str(out), "--now", now]


def risk_argv(context_path, risk_path, now, workdir):
    allowed = cli_safety.allowed_roots(SKILL_ROOT, workdir)
    context = cli_safety.safe_path(context_path, allowed, "context", must_exist=True, want_file=True)
    out = cli_safety.safe_path(risk_path, allowed, "risk output", must_exist=False)
    out.parent.mkdir(parents=True, exist_ok=True)
    return [sys.executable, str(SCRIPTS / "risk_model.py"), "--context", str(context), "--out", str(out), "--now", now]


def body_create_argv(risk_path, criteria_path, body_out, now, artifact_name, workdir):
    allowed = cli_safety.allowed_roots(SKILL_ROOT, workdir)
    risk = cli_safety.safe_path(risk_path, allowed, "risk", must_exist=True, want_file=True)
    criteria = cli_safety.safe_path(criteria_path, allowed, "criteria", must_exist=True, want_file=True)
    body = cli_safety.safe_path(body_out, allowed, "body output", must_exist=False)
    artifact = cli_safety.safe_path(artifact_name, allowed, "artifact", must_exist=False)
    body.parent.mkdir(parents=True, exist_ok=True)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    return [sys.executable, str(SCRIPTS / "pr_body.py"), "create", "--risk", str(risk), "--criteria", str(criteria), "--out", str(body), "--now", now, "--artifact", str(artifact)]


def body_test_argv(body_out, workdir, now):
    allowed = cli_safety.allowed_roots(SKILL_ROOT, workdir)
    body = cli_safety.safe_path(body_out, allowed, "body", must_exist=True, want_file=True)
    return [sys.executable, str(SCRIPTS / "pr_body.py"), "test", str(body), "--run-checks", "--workdir", str(workdir), "--now", now]


def artifact_create_argv(risk_path, diagram_path, artifact_out, now, criteria_path, head, current, workdir):
    allowed = cli_safety.allowed_roots(SKILL_ROOT, workdir)
    risk = cli_safety.safe_path(risk_path, allowed, "risk", must_exist=True, want_file=True)
    diagram = cli_safety.safe_path(diagram_path, allowed, "diagram", must_exist=True, want_file=True)
    artifact = cli_safety.safe_path(artifact_out, allowed, "artifact output", must_exist=False)
    criteria = cli_safety.safe_path(criteria_path, allowed, "criteria", must_exist=True, want_file=True)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    args = [sys.executable, str(SCRIPTS / "pr_artifact.py"), "create", "--risk", str(risk), "--diagram", str(diagram), "--out", str(artifact), "--now", now, "--criteria", str(criteria)]
    if head:
        args.extend(["--head-sha", head])
    if current:
        args.extend(["--current-head-sha", current])
    return args


def artifact_test_argv(artifact_out, current, workdir):
    allowed = cli_safety.allowed_roots(SKILL_ROOT, workdir)
    artifact = cli_safety.safe_path(artifact_out, allowed, "artifact", must_exist=True, want_file=True)
    args = [sys.executable, str(SCRIPTS / "pr_artifact.py"), "test", str(artifact)]
    if current:
        args.extend(["--head-sha", current, "--require-fresh"])
    return args


def require(result, label):
    if result.returncode != 0:
        print(f"error: {label} failed ({result.returncode})", file=sys.stderr)
        if result.stdout:
            print(result.stdout, file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        raise SystemExit(result.returncode or 1)


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--body", required=True)
    parser.add_argument("--artifact", required=True)
    parser.add_argument("--context")
    parser.add_argument("--risk")
    parser.add_argument("--criteria")
    parser.add_argument("--diagram")
    parser.add_argument("--pr", type=int)
    parser.add_argument("--repo")
    parser.add_argument("--now")
    parser.add_argument("--workdir", default=".")
    parser.add_argument("--current-head-sha")
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--skip-collect", action="store_true")
    parser.add_argument("--skip-risk", action="store_true")
    args = parser.parse_args()

    skill_root = Path(__file__).resolve().parents[1]
    try:
        workdir = cli_safety.safe_path(args.workdir, cli_safety.allowed_roots(skill_root, args.workdir), "work directory", must_exist=False, want_dir=False)
        workdir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"error: work directory: {exc}", file=sys.stderr)
        return 2
    os.chdir(workdir)
    allowed = cli_safety.allowed_roots(skill_root, workdir)
    if args.now:
        try:
            parsed_now = datetime.fromisoformat(args.now.replace("Z", "+00:00"))
        except ValueError:
            print("error: --now must be an ISO-8601 timestamp", file=sys.stderr)
            return 2
        now = parsed_now.isoformat().replace("+00:00", "Z")
    else:
        now = now_utc()
    with tempfile.TemporaryDirectory(prefix="pr-risk-rebuild-", dir=workdir) as tmp:
        tmp_path = Path(tmp)
        context_path = cli_safety.safe_path(args.context, allowed, "context", must_exist=True, want_file=True) if args.context else tmp_path / "context.json"
        observed_head = None
        if not args.skip_collect:
            if args.context:
                pass
            elif args.repo and args.pr:
                repo = cli_safety.safe_repo(args.repo, "repository")
                pr = cli_safety.safe_pr(args.pr, "pull request")
                result = subprocess.run(collect_argv(repo, pr, workdir, context_path, now, workdir), capture_output=True, text=True)
                require(result, "collect_pr_context.py")
                collected_pr = json.loads(context_path.read_text(encoding="utf-8"))["pull_request"]
                observed_head = collected_pr["head_sha"]
            else:
                print("error: provide --context or --repo with --pr", file=sys.stderr)
                return 2
        elif not args.context:
            print("error: provide --context with --skip-collect", file=sys.stderr)
            return 2
        risk_path = cli_safety.safe_path(args.risk, allowed, "risk", must_exist=True, want_file=True) if args.risk else tmp_path / "risk.json"
        if args.skip_risk and not args.risk:
            print("error: provide --risk with --skip-risk", file=sys.stderr)
            return 2
        if not args.skip_risk:
            if not context_path.exists():
                print("error: context file not found", file=sys.stderr)
                return 2
            result = subprocess.run(risk_argv(context_path, risk_path, now, workdir), capture_output=True, text=True)
            require(result, "risk_model.py")
        risk = json.loads(risk_path.read_text(encoding="utf-8"))
        criteria_path = cli_safety.safe_path(args.criteria, allowed, "criteria", must_exist=True, want_file=True) if args.criteria else None
        if criteria_path is None:
            body_in = cli_safety.safe_path(args.body, allowed, "body", must_exist=True, want_file=True)
            from pr_body import extract_manifest
            manifest = extract_manifest(body_in.read_text(encoding="utf-8"))
            criteria_path = tmp_path / "criteria.json"
            criteria_path.write_text(json.dumps({"criteria": manifest.get("acceptance_criteria", [])}), encoding="utf-8")
        diagram_path = cli_safety.safe_path(args.diagram, allowed, "diagram", must_exist=True, want_file=True) if args.diagram else None
        diagram = json.loads(diagram_path.read_text(encoding="utf-8")) if diagram_path else risk.get("diagram")
        if not isinstance(diagram, dict) or not diagram.get("nodes"):
            print("error: provide --diagram or a risk with a diagram", file=sys.stderr)
            return 2
        if diagram_path is None:
            diagram_path = tmp_path / "diagram.json"
            diagram_path.write_text(json.dumps(diagram), encoding="utf-8")
        if diagram != risk.get("diagram") or (risk.get("change") or {}).get("diagram_type") != diagram.get("type"):
            risk = {**risk, "diagram": diagram, "change": {**(risk.get("change") or {}), "diagram_type": diagram.get("type")}}
            risk_path = tmp_path / "render-risk.json"
            risk_path.write_text(json.dumps(risk), encoding="utf-8")
        head = (risk.get("pr") or {}).get("head_sha")
        current = args.current_head_sha or observed_head
        if head:
            head = cli_safety.safe_sha(head, "head SHA")
        if current:
            current = cli_safety.safe_sha(current, "current SHA")
        if args.check_only:
            body_out = tmp_path / "pr-body.md"
            artifact_out = tmp_path / "pr-artifact.html"
        else:
            body_out = cli_safety.safe_path(args.body, allowed, "body output", must_exist=not bool(args.criteria))
            artifact_out = cli_safety.safe_path(args.artifact, allowed, "artifact output", must_exist=False)
        previous = body_out.read_text(encoding="utf-8") if body_out.is_file() else ""
        result = subprocess.run(body_create_argv(risk_path, criteria_path, body_out, now, artifact_out, workdir), capture_output=True, text=True)
        require(result, "pr_body.py create")
        result = subprocess.run(body_test_argv(body_out, workdir, now), capture_output=True, text=True)
        require(result, "pr_body.py test")
        from pr_body import extract_manifest, preserve_changelog_reason, write_body
        rendered = preserve_changelog_reason(body_out.read_text(encoding="utf-8"), previous)
        write_body(body_out, rendered)
        updated_manifest = extract_manifest(rendered)
        updated_criteria_path = tmp_path / "criteria.updated.json"
        updated_criteria_path.write_text(json.dumps({"criteria": updated_manifest.get("acceptance_criteria", [])}), encoding="utf-8")
        result = subprocess.run(artifact_create_argv(risk_path, diagram_path, artifact_out, now, updated_criteria_path, head, current, workdir), capture_output=True, text=True)
        require(result, "pr_artifact.py create")
        result = subprocess.run(artifact_test_argv(artifact_out, current, workdir), capture_output=True, text=True)
        require(result, "pr_artifact.py test")
        print(f"rebuild ok: body={body_out} artifact={artifact_out} head={head or ''} current={current or ''}")
        return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except cli_safety.CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
