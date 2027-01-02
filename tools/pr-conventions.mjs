import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const project = fileURLToPath(new URL("../", import.meta.url));
const python = process.env.QUALITY_PYTHON || "python3";
const commitlint = fileURLToPath(new URL("../node_modules/@commitlint/cli/cli.js", import.meta.url));
const categories = new Set(["Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"]);
const sha = /^[0-9a-f]{40}$/;

function git(args) {
  return execFileSync("/usr/bin/git", args, { cwd: project, encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
}

function run(binary, args, input) {
  const result = spawnSync(binary, args, { cwd: project, input, stdio: ["pipe", "inherit", "inherit"] });
  if (result.error) {
    throw result.error;
  }
  return result.status === 0;
}

export function changedUnreleasedEntry(contents, patch) {
  const addedLines = new Set();
  let line = 0;
  let inHunk = false;
  for (const text of patch.split("\n")) {
    const hunk = /^@@ [^ ]+ \+(\d+)(?:,\d+)? @@/.exec(text);
    if (hunk) {
      line = Number(hunk[1]);
      inHunk = true;
    } else if (inHunk && text.startsWith("+")) {
      addedLines.add(line++);
    } else if (inHunk && text.startsWith(" ")) {
      line++;
    }
  }

  let inUnreleased = false;
  let category = "";
  return contents.split("\n").some((text, index) => {
    if (text.startsWith("## ")) {
      inUnreleased = /^## (?:\[Unreleased\]|Unreleased)\s*$/.test(text);
      category = "";
    } else if (text.startsWith("### ")) {
      category = text.slice(4).trim();
    }
    const bullet = /^[-*]\s+(.+)$/.exec(text);
    return inUnreleased && categories.has(category) && addedLines.has(index + 1)
      && bullet && /[\p{L}\p{N}]{2,}/u.test(bullet[1]) && !/^(?:todo|tbd|placeholder)\s*[.!]?$/i.test(bullet[1]);
  });
}

function checkChangelog(base, head, body) {
  const changedPaths = git(["diff", "--no-renames", "--name-only", "-z", base, head, "--"]).split("\0").filter(Boolean);
  if (!changedPaths.length) {
    throw new Error("Cannot verify a changelog against an empty PR diff");
  }
  const contents = git(["show", head + ":CHANGELOG.md"]);
  const patch = git(["diff", "--no-ext-diff", "--no-textconv", "--unified=0", base, head, "--", "CHANGELOG.md"]);
  if (!/^## (?:\[Unreleased\]|Unreleased)\s*$/m.test(contents)) {
    throw new Error("CHANGELOG.md must contain an Unreleased section");
  }
  if (changedUnreleasedEntry(contents, patch)) {
    return;
  }
  const noEntry = /^Changelog: not-needed - (\S.{11,})$/m.exec(body || "");
  if (!noEntry) {
    throw new Error("Add an Unreleased entry or a reviewable 'Changelog: not-needed - reason' line to the PR body");
  }
  console.log("Changelog no-entry reason requires review.");
}

function main() {
  const event = JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, "utf8"));
  const pr = event.pull_request;
  if (!pr || !sha.test(pr.head?.sha) || !sha.test(pr.base?.sha) || typeof pr.head.ref !== "string"
      || typeof pr.title !== "string" || !pr.title.trim() || /[\r\n]/.test(pr.title)) {
    throw new Error("A pull request event with a single-line title and exact refs is required");
  }
  const base = git(["merge-base", pr.base.sha, pr.head.sha]).trim();
  const live = process.argv[2] === "--live";
  if (!sha.test(base) || (!live && git(["rev-parse", "HEAD"]).trim() !== pr.head.sha)) {
    throw new Error("Check out the exact PR head with full history before running conventions");
  }
  const branchPass = run(python, ["tools/check_branch.py", "--branch", pr.head.ref]);
  const titlePass = run(process.execPath, [commitlint, "--strict"], pr.title + "\n");
  const commitsPass = run(process.execPath, [commitlint, "--strict", "--from", base, "--to", pr.head.sha]);
  checkChangelog(base, pr.head.sha, pr.body);
  return branchPass && titlePass && commitsPass ? 0 : 1;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  try {
    process.exitCode = main();
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
