import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import test from "node:test";

import { changedUnreleasedEntry } from "../tools/pr-conventions.mjs";

test("the shared Commitlint preset parses Gitmoji, Conventional Commits and breaking headers", () => {
  for (const header of ["🐛 fix(hooks): validate pushes", "✨ feat(hooks)!: require signed reports", "🔒 fix(quality): verify evidence", "🔒️ fix(quality): verify evidence"]) {
    const result = spawnSync(process.execPath, ["node_modules/@commitlint/cli/cli.js", "--strict"], { input: header + "\n", encoding: "utf8" });
    assert.equal(result.status, 0, result.stdout + result.stderr);
  }
  for (const header of ["fix(hooks): 🐛 validate pushes", "fix(hooks): validate pushes", "🫠 fix: validate pushes",
    "🐛 🐛 fix: validate pushes", "🐛 UNKNOWN: validate pushes", "fixup! 🐛 fix: validate pushes"]) {
    const result = spawnSync(process.execPath, ["node_modules/@commitlint/cli/cli.js", "--strict"], { input: header + "\n", encoding: "utf8" });
    assert.notEqual(result.status, 0, header);
  }
});

test("Conventional Branch and the Hermes extension enforce one grammar", () => {
  const localPython = ".quality-venv/bin/python";
  const python = process.env.QUALITY_PYTHON || (existsSync(localPython) ? localPython : "python3");
  const branches = new Map([
    ["main", 0], ["develop", 0], ["fix/resolve-bug", 0], ["feature/describe-plan", 0],
    ["release/v1.2.0", 0], ["codex/update-tool", 0], ["hermes/publish-review-evidence", 0],
    ["hermes/Publish-Review-Evidence", 1], ["hermes/double--separator", 1], ["hermes/two/segments", 1],
    ["feature/foo.-bar", 1], ["custom/any", 1],
  ]);
  for (const [name, expected] of branches) {
    const result = spawnSync(python, ["-B", "tools/check_branch.py", "--branch", name], { encoding: "utf8" });
    assert.equal(result.status, expected, name + "\n" + result.stdout + result.stderr);
  }
  const oid = "a".repeat(40);
  const none = "0".repeat(40);
  const acceptedPush = "HEAD " + oid + " refs/heads/hermes/publish-evidence " + none + "\n"
    + "(delete) " + none + " refs/heads/LegacyName " + oid + "\n"
    + "refs/tags/v1 " + oid + " refs/tags/v1 " + none + "\n";
  const rejectedPush = acceptedPush + "HEAD " + oid + " refs/heads/hermes/Invalid " + none + "\n";
  for (const [input, expected] of [[acceptedPush, 0], [rejectedPush, 1]]) {
    const result = spawnSync(python, ["-B", "tools/check_branch.py", "--pre-push"], { input, encoding: "utf8" });
    assert.equal(result.status, expected, result.stdout + result.stderr);
  }
});

test("only a new substantive entry in Unreleased counts", () => {
  const contents = "# Changelog\n\n## [Unreleased]\n\n### Fixed\n\n- Handle stale reports.\n\n## [1.0.0]\n\n### Fixed\n\n- Old change.\n";
  assert.equal(changedUnreleasedEntry(contents, "@@ -6,0 +7 @@\n+- Handle stale reports.\n"), true);
  assert.equal(changedUnreleasedEntry(contents, "@@ -12,0 +13 @@\n+- Old change.\n"), false);
  assert.equal(changedUnreleasedEntry(contents.replace("Handle stale reports.", "TODO"), "@@ -6,0 +7 @@\n+- TODO\n"), false);
  assert.equal(changedUnreleasedEntry(contents, "@@ -6 +6 @@\n-\n+\n"), false);
});
