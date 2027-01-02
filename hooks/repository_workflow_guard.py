import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from skill_creation_quality import added_skill_paths, check_draft, check_packages

REPO = Path(os.environ["HERMES_WORKFLOW_REPOSITORY"]).resolve()
ORIGIN = os.environ["HERMES_WORKFLOW_ORIGIN"]
DEFAULT_BRANCH = os.environ.get("HERMES_WORKFLOW_DEFAULT_BRANCH", "main")
DEFAULT_REF = "refs/heads/" + DEFAULT_BRANCH
TRACKING_REF = "refs/remotes/origin/" + DEFAULT_BRANCH
PROFILE = Path(os.environ["HERMES_HOME"]).resolve()
HERMES_ROOT = PROFILE.parents[1] if PROFILE.parent.name == "profiles" else PROFILE
RELEASE = Path(__file__).resolve().parents[1]
AUTHOR_SKILLS = os.environ.get("HERMES_WORKFLOW_AUTHOR_SKILLS") == "1"
LOCAL_CUSTOMIZATION_ROOTS = (
    PROFILE / "skills", PROFILE / "hooks", PROFILE / "agent-hooks",
    HERMES_ROOT / "hooks", HERMES_ROOT / "agent-hooks",
)
PR_LOCK = "Keep worktree while its pull request is open"
MANAGED_WORKTREES = REPO / ".worktrees"
GIT_OPTIONS = r"(?:[ \t]+(?:-C|-c|--git-dir|--work-tree)(?:[= \t]+)(?:\"[^\"]+\"|'[^']+'|[^\s;&|]+))*"
GIT_WRITE = re.compile(r"\bgit" + GIT_OPTIONS + r"\s+(?:add|commit|push|merge|rebase|checkout|switch|restore|reset|cherry-pick|revert|rm|mv|pull|apply)\b")
PR_CREATE = re.compile(r"\bgh\b[^\n;&|]*?\bpr\s+create\b")
PR_API_CREATE = re.compile(
    rf"\bgh\s+api\b(?=[^\n;&|]*\brepos/{re.escape(ORIGIN)}/pulls(?:\s|['\"]|$))"
    r"(?=[^\n;&|]*(?:--method(?:\s+|=)POST|-X\s*POST))", re.I
)
WORK_CONTAINER_CREATE = re.compile(
    r"\bgit(?:['\"])?" + GIT_OPTIONS
    + r"\s+(?:worktree\s+add\b|(?:checkout|switch)\b[^\n;&|]*?\s-[bBcC](?=\s)|branch\s+[^\s-])"
    + r"|\bhermes\b[^\n;&|]*?\s(?:-w|--worktree)(?=\s|=|$)"
)
STASH = re.compile(
    r"\bgit(?:['\"])?"
    + GIT_OPTIONS
    + r"(?:[\s,'\"]+)stash\b|--autostash\b|\brebase\.autoStash\s*=",
    re.IGNORECASE,
)


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], text=True,
                          capture_output=True, timeout=6, check=False)


def session_directory(payload):
    extra = payload.get("extra") or {}
    return Path(payload.get("cwd") or extra.get("cwd") or Path.cwd()).resolve()


def checkout(path):
    if not path.is_dir():
        path = path.parent
    while not path.is_dir() and path != path.parent:
        path = path.parent
    result = git(path, "rev-parse", "--show-toplevel", "--path-format=absolute", "--git-common-dir")
    if result.returncode:
        return None
    root, common = (Path(line).resolve() for line in result.stdout.splitlines())
    if common == REPO / ".git":
        return root
    return None


def selected_skill_worktree():
    import yaml

    config = yaml.safe_load((PROFILE / "config.yaml").read_text())
    create_dir = config.get("skills", {}).get("create_dir")
    if not create_dir:
        raise ValueError("Select one linked skills worktree before using skill_manage.")
    target = Path(os.path.expandvars(create_dir)).expanduser().resolve()
    root = checkout(target)
    if root is None or root.parent != MANAGED_WORKTREES or target != root / "skills":
        raise ValueError("Select one linked skills worktree before using skill_manage.")
    branch = git(root, "symbolic-ref", "--short", "HEAD")
    if branch.returncode or branch.stdout.strip() == DEFAULT_BRANCH:
        raise ValueError("Use a linked worktree on an authorized feature branch.")
    return root


def skill_create_targets(args, worktree):
    root = worktree / "skills"
    targets = set()
    for operation in args.get("operations") or [args]:
        if operation.get("action") != "create":
            raise ValueError("Use exact worktree file tools to update existing skills or add supporting files.")
        name, category = operation.get("name") or args.get("name"), operation.get("category") or ""
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64:
            raise ValueError("Supply a lowercase kebab-case name for each skill creation.")
        category_path = Path(category)
        target = root / category_path / name
        if category_path.is_absolute() or ".." in category_path.parts or target.resolve() != target:
            raise ValueError(f"Skill {name} must be created below {root} without symlinked paths.")
        if target in targets:
            raise ValueError(f"Skill {name} appears more than once in the creation batch.")
        targets.add(target)
        yield target, operation.get("content")


def verify_skill_targets(args, worktree):
    for target, content in skill_create_targets(args, worktree):
        if target.exists() or not isinstance(content, str):
            raise ValueError(f"{target.name}: skill creation requires a new package and its SKILL.md content.")
        check_draft(target.name, content)


def file_targets(args):
    path = args.get("path") or args.get("file_path")
    if path:
        yield path
    patch = args.get("patch") or args.get("command") or ""
    for line in patch.splitlines():
        match = re.fullmatch(r"\*\*\* (?:Add File|Update File|Delete File|Move File|Move to): (.+)", line)
        if match:
            yield from match[1].split(" -> ", maxsplit=1) if line.startswith("*** Move File:") else (match[1],)


def pre_tool(payload):
    name = payload.get("tool_name")
    args = payload.get("tool_input") or {}
    cwd = session_directory(payload)
    if name == "skill_manage":
        if not AUTHOR_SKILLS:
            raise ValueError("Skill creation is disabled for this profile; use the designated authoring profile.")
        verify_skill_targets(args, selected_skill_worktree())
        return
    if name in {"write_file", "patch", "apply_patch", "edit_file"}:
        for target in file_targets(args):
            path = Path(target)
            if not path.is_absolute():
                raise ValueError("Use an absolute file path inside the linked feature worktree.")
            path = path.resolve()
            owner = checkout(path)
            if ((RELEASE != REPO and path.is_relative_to(RELEASE)) or owner == REPO
                    or (AUTHOR_SKILLS and any(path.is_relative_to(root) for root in LOCAL_CUSTOMIZATION_ROOTS))):
                raise ValueError("Write repository files in the linked feature worktree.")
            if AUTHOR_SKILLS and owner and path.is_relative_to(owner / "skills"):
                session_checkout = checkout(cwd)
                authoring_checkout = (
                    session_checkout
                    if session_checkout and session_checkout.parent == MANAGED_WORKTREES
                    else selected_skill_worktree()
                )
                if owner != authoring_checkout:
                    raise ValueError("Edit skills in this session's linked worktree.")
        return
    if name not in {"terminal", "execute_code"}:
        if checkout(cwd) and name and "github" in name:
            operation = name.partition("github")[2].partition("create")[2]
            if "pull" in operation or "pr" in operation:
                raise ValueError("Create or reuse the authorized PR from its linked worktree with gh.")
        return
    command = str(args.get("command") or args.get("code") or "")
    if STASH.search(command):
        raise ValueError("Git stash and autostash are forbidden; keep unfinished changes in their worktree.")
    if not (GIT_WRITE.search(command) or PR_CREATE.search(command) or PR_API_CREATE.search(command)
            or "createPullRequest" in command or WORK_CONTAINER_CREATE.search(command)):
        return
    workdir = Path(args.get("workdir") or "")
    if not workdir.is_absolute():
        raise ValueError("Supply the absolute worktree path in the terminal workdir field before changing Git or a PR.")
    workdir = workdir.resolve()
    if PR_API_CREATE.search(command) or ("createPullRequest" in command and checkout(workdir)):
        raise ValueError("Use a standalone gh pr create command for authorized pull request publication.")
    creates_work_container = WORK_CONTAINER_CREATE.search(command)
    if not (GIT_WRITE.search(command) or PR_CREATE.search(command) or creates_work_container):
        return
    if name == "terminal" and re.match(r"^\s*git\s+-C\s+", command):
        raise ValueError("Supply the linked worktree using the terminal workdir field.")
    selected = checkout(workdir)
    if creates_work_container and selected:
        if name != "terminal" or re.search(r"[;&|\n\r`$<>]", command):
            raise ValueError("Create an authorized branch and worktree with one standalone terminal command.")
        if selected != REPO or not default_checkout_clean():
            raise ValueError(f"Start the next task from the clean primary {DEFAULT_BRANCH} checkout.")
        base_ref = validate_worktree_creation(command)
        if not base_matches_remote(base_ref):
            raise ValueError(f"Fetch origin and create the worktree from origin/{DEFAULT_BRANCH}.")
        return
    if selected == REPO:
        raise ValueError("Use the linked feature worktree with an explicit workdir.")
    if PR_CREATE.search(command) and selected:
        if name != "terminal" or re.search(r"[;&|\n\r`$<>]", command):
            raise ValueError("Publish the verified branch head with one standalone terminal command.")
        if selected.parent != MANAGED_WORKTREES:
            raise ValueError("Publish the change from its managed linked worktree.")
        status = git(selected, "status", "--porcelain")
        status.check_returncode()
        if status.stdout.strip():
            raise ValueError("Review and commit selected changes before opening a PR.")
        branch = git(selected, "symbolic-ref", "--short", "HEAD").stdout.strip()
        for flag, short, expected in (("--repo", "-R", ORIGIN), ("--head", "-H", branch), ("--base", "-B", DEFAULT_BRANCH)):
            supplied = re.findall(rf"(?:^|\s)(?:{flag}|{short})(?:=|\s+)([^\s]+)", command)
            if any(value.strip("'\"") != expected for value in supplied):
                raise ValueError(f"Pull request publication requires {flag} {expected} for the selected worktree.")
        existing = branch_pull_requests(branch, state="all")
        if existing:
            raise ValueError(f"Reuse the pull request for this branch: {existing[0]['url']}.")
        if re.search(r"(?:^|\s)--draft(?:=true)?(?:\s|$)", command):
            raise ValueError("Keep unfinished changes in the existing worktree. Open a PR after local verification is complete.")
        git(selected, "diff", "--check", f"{TRACKING_REF}...HEAD").check_returncode()
        head = git(selected, "rev-parse", "HEAD").stdout.strip()
        remote = git(selected, "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
        if not re.fullmatch(r"[a-f0-9]{40}", head) or remote.returncode or remote.stdout.split() != [head, f"refs/heads/{branch}"]:
            raise ValueError("Push the verified head of the existing worktree before opening the PR.")


def worktrees():
    result = git(REPO, "worktree", "list", "--porcelain")
    result.check_returncode()
    for entry in result.stdout.strip().split("\n\n"):
        yield dict(line.partition(" ")[::2] for line in entry.splitlines())


def protect_pull_request_worktree(root):
    for entry in worktrees():
        if entry.get("worktree") == str(root) and "locked" not in entry:
            git(REPO, "worktree", "lock", "--reason", PR_LOCK, str(root)).check_returncode()
            return


def default_checkout_clean():
    branch = git(REPO, "symbolic-ref", "HEAD")
    status = git(REPO, "status", "--porcelain", "--untracked-files=all")
    return not branch.returncode and branch.stdout.strip() == DEFAULT_REF and not status.returncode and not status.stdout


def base_matches_remote(base_ref):
    local = git(REPO, "rev-parse", "--verify", base_ref)
    remote = git(REPO, "ls-remote", "--exit-code", "--heads", "origin", DEFAULT_REF)
    return not local.returncode and not remote.returncode and remote.stdout.split() == [local.stdout.strip(), DEFAULT_REF]


def validate_worktree_creation(command):
    words = shlex.split(command)
    if words[:4] != ["git", "worktree", "add", "-b"] or len(words) not in {6, 7}:
        raise ValueError(f"Use git worktree add -b BRANCH .worktrees/NAME origin/{DEFAULT_BRANCH} from the primary checkout.")
    branch, path = words[4:6]
    if branch.startswith("-") or git(REPO, "check-ref-format", "--branch", branch).returncode:
        raise ValueError("Supply a valid feature branch name.")
    checker = REPO / "tools/check_branch.py"
    if checker.is_file():
        result = subprocess.run(
            [sys.executable, "-B", str(checker), "--branch", branch],
            cwd=REPO, capture_output=True, text=True, timeout=20,
        )
        if result.returncode:
            detail = (result.stderr or result.stdout).strip()[:400]
            raise ValueError(f"Branch {branch} failed the shared policy. {detail}")
    target = (REPO / path).resolve()
    if target.parent != MANAGED_WORKTREES or path.startswith("-"):
        raise ValueError("Place the worktree directly under the repository's .worktrees directory.")
    base = words[6] if len(words) == 7 else "HEAD"
    if base in {f"origin/{DEFAULT_BRANCH}", TRACKING_REF}:
        return TRACKING_REF
    if base in {"HEAD", DEFAULT_BRANCH, DEFAULT_REF}:
        return DEFAULT_REF
    raise ValueError(f"Use origin/{DEFAULT_BRANCH} as the starting revision.")




def branch_pull_requests(branch, *, state):
    if not branch or branch == DEFAULT_BRANCH:
        return []
    env = {**os.environ, "GH_PROMPT_DISABLED": "1"}
    lookup = subprocess.run(
        ["gh", "pr", "list", "--repo", ORIGIN, "--head", branch,
         "--state", state, "--limit", "100", "--json", "url,headRefOid,isCrossRepository"],
        capture_output=True, text=True, timeout=7, env=env, check=True,
    )
    return [pr for pr in json.loads(lookup.stdout) if not pr["isCrossRepository"]]


def protect_pushed_pull_request_worktree(root):
    branch = git(root, "symbolic-ref", "--short", "HEAD").stdout.strip()
    upstream = git(root, "rev-parse", "--abbrev-ref", "@{upstream}").stdout.strip()
    head = git(root, "rev-parse", "HEAD").stdout.strip()
    if not branch or branch == DEFAULT_BRANCH or upstream != f"origin/{branch}":
        return None
    status = git(root, "status", "--porcelain", "--untracked-files=all")
    if status.returncode or status.stdout or not re.fullmatch(r"[a-f0-9]{40}", head):
        return None
    if git(root, "remote", "get-url", "--push", "origin").stdout.strip() not in {f"https://github.com/{ORIGIN}.git", f"git@github.com:{ORIGIN}.git"}:
        return None
    if branch_pull_requests(branch, state="open"):
        protect_pull_request_worktree(root)


def post_tool(payload):
    if not AUTHOR_SKILLS or payload.get("tool_name") != "skill_manage":
        return
    extra = payload.get("extra") or {}
    if extra.get("status", "ok") not in {"ok", "success"}:
        return
    result = extra.get("result") or {}
    if isinstance(result, str):
        result = json.loads(result)
    if not isinstance(result, dict) or result.get("staged") or result.get("error"):
        return
    root = selected_skill_worktree()
    targets = skill_create_targets(payload.get("tool_input") or {}, root)
    for target, _ in targets:
        if not (target / "SKILL.md").is_file():
            continue
        path = target.relative_to(root)
        issues = list(check_packages(root, [path]))
        report = {"time": datetime.now(timezone.utc).isoformat(), "skill": str(path),
                  "worktree": root.name, "passed": not issues, "issues": issues}
        log = PROFILE / "logs" / "skill-creation-audit.jsonl"
        log.parent.mkdir(mode=0o700, exist_ok=True)
        with log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(report) + "\n")


def pre_verify(payload):
    extra = payload.get("extra") or {}
    if extra.get("attempt") or not extra.get("coding"):
        return
    cwd = session_directory(payload)
    paths = [cwd / path for path in extra.get("changed_paths") or []]
    checkouts = {checkout(path.resolve()) for path in [cwd, *paths]}
    local_worktrees = {root for root in checkouts - {None, REPO} if root.parent == MANAGED_WORKTREES}
    for root in sorted(local_worktrees):
        base = git(root, "rev-parse", "--verify", TRACKING_REF)
        base.check_returncode()
        created = added_skill_paths(root, base.stdout.strip(), include_untracked=True)
        touched = [skill for skill in created if any(path.resolve().is_relative_to(root / skill) for path in paths)]
        issues = list(check_packages(root, touched))
        if issues:
            return {"action": "continue", "message": "Fix new skill quality findings:\n" + "\n".join(issues)}
    if len(local_worktrees) == 1:
        try:
            protect_pushed_pull_request_worktree(next(iter(local_worktrees)))
        except (ValueError, KeyError, OSError, subprocess.SubprocessError):
            pass


def pre_llm(payload):
    extra = payload.get("extra") or {}
    if not extra.get("is_first_turn") or not checkout(session_directory(payload)):
        return
    selected = ""
    if AUTHOR_SKILLS:
        try:
            selected = f"Selected skills worktree: {selected_skill_worktree()}. "
        except (ValueError, KeyError, OSError):
            selected = "Select the linked skills worktree before editing. "
    return {"context": (selected +
        f"Before changing {ORIGIN}, check the selected Git worktree, its branch, "
        "status and open PR. For an existing task continue that task's linked worktree. "
        "Use a separate linked worktree for each independent task. Follow the repository's verification "
        "and pull-request workflow for the task you are performing. "
        "Use the primary checkout for reading. Keep unfinished changes in their worktree and never stash."
    )}


def main():
    events = {"pre_verify": pre_verify, "pre_llm_call": pre_llm, "post_tool_call": post_tool}
    try:
        payload = json.load(sys.stdin)
        event = payload.get("hook_event_name")
        if event in events:
            directive = events[event](payload)
            if directive:
                print(json.dumps(directive))
            return
        pre_tool(payload)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        print(json.dumps({"action": "block", "message": str(error)}))
        return
    print(json.dumps({"action": "allow"}))


if __name__ == "__main__":
    main()
