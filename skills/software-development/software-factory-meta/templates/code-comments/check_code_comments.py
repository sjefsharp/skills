import argparse
import ast
import collections
import io
import os
import re
import subprocess
import sys
import tokenize
from pathlib import PurePosixPath

from pygments.lexers import get_lexer_by_name
from pygments.token import Comment, String

LANGUAGES = {
    ".py": "python", ".js": "javascript", ".mjs": "javascript",
    ".cjs": "javascript", ".jsx": "jsx", ".ts": "typescript",
    ".tsx": "tsx", ".sh": "bash", ".bash": "bash", ".rb": "ruby",
    ".go": "go", ".java": "java", ".c": "c", ".h": "c",
    ".cpp": "cpp", ".hpp": "cpp", ".rs": "rust", ".cs": "csharp",
    ".swift": "swift", ".kt": "kotlin", ".php": "php",
}
WORK_REFERENCE = re.compile(r"(?:^|[_.-])(?:issue|pr|pull[_-]?request|ticket|task|regression)[_-]?\d+(?=[_.-]|$)", re.I)


def transient_name(name):
    return bool(WORK_REFERENCE.search(name) or re.fullmatch(r"(?:test[_-])?\d+", name, re.I))


EXCLUDED = {".git", "node_modules", "vendor", "vendored", "third_party", "third-party", "dist", "build", "generated", "__pycache__", ".venv", "venv"}


def git(root, *args, missing=False):
    result = subprocess.run(["git", "-C", root, *args], capture_output=True)
    if result.returncode:
        if missing:
            return b""
        raise RuntimeError(result.stderr.decode("utf-8", "replace").strip())
    return result.stdout


def source_comments(path, content):
    text = content.decode("utf-8")
    suffix = PurePosixPath(path).suffix.lower()
    found = []
    if suffix == ".py":
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.COMMENT and not (token.start[0] == 1 and token.string.startswith("#!")):
                found.append(("comment", token.string, token.start[0]))
        tree = ast.parse(text, filename=path)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if ast.get_docstring(node, clean=False) is not None:
                    value = node.body[0]
                    found.append(("docstring", ast.get_docstring(node, clean=False), value.lineno))
    else:
        lexer = get_lexer_by_name(LANGUAGES[suffix], stripnl=False, ensurenl=False)
        for offset, kind, value in lexer.get_tokens_unprocessed(text):
            if kind in Comment.Hashbang or kind in Comment.Preproc or kind in Comment.PreprocFile:
                continue
            if kind in Comment or kind in String.Doc:
                line = text.count("\n", 0, offset) + 1
                found.append(("comment", value, line))
    return found


def additions(path, before, after):
    old = collections.Counter((kind, value) for kind, value, _ in source_comments(path, before)) if before else collections.Counter()
    result = []
    for kind, value, line in source_comments(path, after):
        key = (kind, value)
        if old[key]:
            old[key] -= 1
        else:
            result.append((kind, line))
    return result


def check(root, base, target, all_files=False):
    if all_files:
        paths = git(root, "ls-files", "-z").split(b"\0")
    else:
        args = ["diff", "--name-only", "-z", "--diff-filter=ACMR"]
        if target == ":":
            args += ["--cached", base]
        else:
            args += [base, target]
        paths = git(root, *args, "--").split(b"\0")
    errors = []
    for raw in paths:
        if not raw:
            continue
        path = raw.decode("utf-8", "surrogateescape")
        parts = PurePosixPath(path)
        if parts.suffix.lower() not in LANGUAGES or EXCLUDED.intersection(parts.parts):
            continue
        if all_files:
            try:
                from pathlib import Path
                after = (Path(root) / path).read_bytes()
            except FileNotFoundError:
                continue
            before = b""
        else:
            before = git(root, "show", f"{base}:{path}", missing=True)
            after = git(root, "show", f":{path}" if target == ":" else f"{target}:{path}")
        if transient_name(parts.stem) and (all_files or not before):
            errors.append(f"{path}: name refers to transient work; use the domain or behavior")
        try:
            errors.extend(f"{path}:{line}: {kind}" for kind, line in additions(path, before, after))
            if parts.suffix.lower() == ".py":
                def functions(data):
                    return {n.name for n in ast.walk(ast.parse(data)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
                for name in sorted(functions(after) - (functions(before) if before else set())):
                    if transient_name(name):
                        errors.append(f"{path}: identifier {name} refers to transient work")
        except (SyntaxError, UnicodeError, tokenize.TokenError, ValueError) as exc:
            errors.append(f"{path}: unable to verify source ({type(exc).__name__})")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--target", default=":")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    try:
        errors = check(args.root, args.base, args.target, args.all)
    except (RuntimeError, OSError) as exc:
        print(f"Code comment verification failed: {exc}", file=sys.stderr)
        return 2
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
