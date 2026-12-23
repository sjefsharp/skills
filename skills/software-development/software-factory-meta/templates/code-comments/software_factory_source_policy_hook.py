import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

CHECKER = Path(__file__).with_name("check_code_comments.py")


def run_git(root, *args):
    result = subprocess.run(["git", "-C", root, *args], text=True, capture_output=True, timeout=15)
    if result.returncode:
        raise ValueError("Cannot establish Git comparison baseline")
    return result.stdout.strip()


def inspect(payload):
    if payload.get("tool_name") not in ("terminal", "execute_code"):
        return
    args = payload.get("tool_input") or {}
    command = str(args.get("command") or args.get("code") or "")
    if not re.search(r"\bgit\b[^\n;&|]*?\b(?:commit|push)\b", command):
        return
    if payload.get("tool_name") != "terminal":
        raise ValueError("Run git commit or push through the verified terminal procedure")
    if re.search(r"[;&|\n\r`$<>]", command):
        raise ValueError("Run git commit or push separately with an explicit workdir")
    words = shlex.split(command)
    root = args.get("workdir") or payload.get("cwd") or os.getcwd()
    if words[:2] == ["git", "-C"] and len(words) >= 4:
        root = str(Path(root) / words[2])
        words = ["git", *words[3:]]
    if len(words) < 2 or words[0] != "git" or words[1] not in ("commit", "push"):
        raise ValueError("Run git commit or push as a standalone command")
    root = run_git(root, "rev-parse", "--show-toplevel")
    if words[1] == "commit":
        options = words[2:]
        while options:
            option = options.pop(0)
            if option in ("-m", "--message", "-F", "--file") and options:
                options.pop(0)
            elif option.startswith(("--message=", "--file=")):
                continue
            else:
                raise ValueError("Stage files explicitly; use only a message or message file with git commit")
        comparison = ["--base", "HEAD", "--target", ":"]
    else:
        try:
            base = run_git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
        except ValueError:
            base = run_git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
        comparison = ["--base", base, "--target", "HEAD"]
    result = subprocess.run([sys.executable, str(CHECKER), "--root", root, *comparison],
                            text=True, capture_output=True, timeout=120)
    if result.returncode:
        raise ValueError("Source policy failed. " + (result.stderr.strip()[:3000] or "Verification unavailable"))


def main():
    try:
        inspect(json.load(sys.stdin))
    except Exception as exc:
        print(json.dumps({"action": "block", "message": f"Software Factory source policy: {exc}"}))
        return
    print(json.dumps({"action": "allow"}))


if __name__ == "__main__":
    main()
