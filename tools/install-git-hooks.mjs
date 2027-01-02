import { execFileSync, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

const cwd = fileURLToPath(new URL("../", import.meta.url));
const git = "/usr/bin/git";

try {
  const bare = execFileSync(git, ["rev-parse", "--is-bare-repository"], { cwd, encoding: "utf8" }).trim();
  const customRoot = spawnSync(git, ["config", "--local", "--get", "core.worktree"], { cwd, encoding: "utf8" });
  if (bare !== "false" || customRoot.status !== 1) {
    throw new Error("Husky setup requires a non-bare checkout without a custom shared core.worktree setting");
  }
  execFileSync(git, ["config", "--local", "extensions.worktreeConfig", "true"], { cwd });
  const path = execFileSync(git, ["rev-parse", "--path-format=absolute", "--git-path", "config.worktree"], {
    cwd, encoding: "utf8",
  }).trim();
  const cli = fileURLToPath(new URL("../node_modules/husky/bin.js", import.meta.url));
  const result = spawnSync(process.execPath, [cli], {
    cwd, env: { ...process.env, GIT_CONFIG: path }, encoding: "utf8",
  });
  const configured = execFileSync(git, ["config", "--worktree", "--get", "core.hooksPath"], {
    cwd, encoding: "utf8",
  }).trim();
  if (result.status !== 0 || configured !== ".husky/_" || !existsSync(new URL("../.husky/_/commit-msg", import.meta.url))) {
    throw new Error("Husky could not register this worktree: " + (result.stderr || result.stdout || ""));
  }
  console.log("Husky registered for this worktree.");
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
