import argparse
import collections
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = Path("skills")
ARCH = SKILLS / "architecture"
VALIDATOR = ROOT / SKILLS / "skill-quality-assurance/scripts/validate_skill_md.py"
BLOCKING = {"BLOCKER", "MAJOR"}
SUITES = {
    SKILLS / "pr-risk-artifact": [(("-m", "unittest", "discover", "-s", "tests"), 0)],
    ARCH / "archi": [(("scripts/verify_inspect_models.py",), 0)],
    ARCH / "archimate": [(("scripts/verify_suite.py",), 0), (("scripts/verify_production.py", "--no-fixture"), 0)],
    ARCH / "architecture-elicitation": [(("scripts/verify_architecture_elicitation.py",), 0)],
    ARCH / "domain-driven-design": [
        (("scripts/validate-context-map.py", "tests/fixtures/context-map-valid.yaml"), 0),
        (("scripts/validate-context-map.py", "tests/fixtures/context-map-invalid.yaml"), 1),
    ],
}
SHA = re.compile(r"[0-9a-f]{40}")


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], timeout=30)


def catalog(root):
    return {entry.parent.relative_to(root) for entry in (root / SKILLS).rglob("SKILL.md") if entry.is_file()}


def skills_affected(changed, packages):
    return {
        max(owners, key=lambda package: len(package.parts))
        for path in changed
        if (owners := [package for package in packages if path.is_relative_to(package)])
    }


def missing_skill_manifests(head, base_packages, head_packages, changed):
    return {
        package for package in base_packages - head_packages
        if (head / package).is_dir() and package / "SKILL.md" in changed
    }


def extract_skills(revision, destination):
    payload = git("archive", "--format=tar", revision, "skills")
    with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
        archive.extractall(destination, filter="data")


def finding_key(finding):
    rule = finding["rule"]
    location = re.sub(r":\d+$", "", finding["location"])
    evidence = finding["evidence"]
    if rule == "S02":
        evidence = re.sub(r"\b(?:physical_lines|estimated_tokens)=\d+", "measurement", evidence)
    elif rule == "S03":
        evidence = re.sub(r"\b(?:lines|toc_start|entries)=\d+", "measurement", evidence)
    elif rule == "S04":
        evidence = re.sub(r"^checked=\d+ ", "", evidence)
    return rule, finding["severity"], location, evidence


def finding_keys(finding):
    key = finding_key(finding)
    if targets := finding.get("reference_targets"):
        yield from ((*key[:3], target) for target in targets)
    else:
        yield key


def qa_findings(package):
    result = subprocess.run(
        [sys.executable, "-B", str(VALIDATOR), "--skill", str(package), "--format", "json", "--fail-on", "major"],
        capture_output=True, text=True, timeout=60,
    )
    report = json.loads(result.stdout)
    if result.returncode not in {0, 1, 3} or "results" not in report:
        raise ValueError(f"{package.name}: skill QA did not complete")
    selected = collections.defaultdict(list)
    for finding in report["results"]:
        if finding["severity"] in BLOCKING and finding["status"] in {"fail", "error"}:
            for key in finding_keys(finding):
                selected[key].append(finding["evidence"])
    return selected


def main():
    parser = argparse.ArgumentParser(description="Check regression findings and fixture suites for affected skill packages")
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if not SHA.fullmatch(args.base) or not SHA.fullmatch(args.head):
        parser.error("base and head must be full commit SHAs")
    merge_base = git("merge-base", args.base, args.head).decode().strip()
    changed = {
        Path(path) for path in git("diff", "--no-renames", "--name-only", "-z", merge_base, args.head, "--").decode().split("\0")
        if path
    }
    if not any(path.is_relative_to(SKILLS) or path == Path("tools/check-changed-skills.py") for path in changed):
        print("No skill packages affected.")
        return 0
    failed = False
    with tempfile.TemporaryDirectory(prefix="skill-checks-") as directory:
        base = Path(directory) / "base"
        head = Path(directory) / "head"
        base.mkdir()
        head.mkdir()
        extract_skills(merge_base, base)
        extract_skills(args.head, head)
        head_packages = catalog(head)
        base_packages = catalog(base)
        affected = skills_affected(changed, head_packages)
        validator_package = SKILLS / "skill-quality-assurance"
        fixture_packages = affected & SUITES.keys()
        if validator_package in affected or Path("tools/check-changed-skills.py") in changed:
            affected = head_packages
            fixture_packages = head_packages & SUITES.keys()
        missing_manifests = missing_skill_manifests(head, base_packages, head_packages, changed)
        for package in sorted(missing_manifests):
            print(f"{package}: package contents remain after removing SKILL.md", file=sys.stderr)
            failed = True
        for package in sorted(affected):
            current = qa_findings(head / package)
            inherited = qa_findings(base / package) if package in base_packages else {}
            for key, evidence in sorted(current.items()):
                rule, _, location, _ = key
                for new_evidence in evidence[len(inherited.get(key, [])):]:
                    print(f"{package}/{location}: {rule} {new_evidence[:250]}", file=sys.stderr)
                    failed = True
        for package in sorted(fixture_packages):
            for command, expected in SUITES[package]:
                result = subprocess.run([sys.executable, "-B", *command], cwd=head / package, timeout=180)
                if result.returncode != expected:
                    print(f"{package}: {' '.join(command)} returned {result.returncode}; expected {expected}", file=sys.stderr)
                    failed = True
    print(f"Checked {len(affected)} affected skill packages and {len(fixture_packages)} fixture suites.")
    return int(failed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(f"Skill verification could not complete: {error}", file=sys.stderr)
        sys.exit(2)
