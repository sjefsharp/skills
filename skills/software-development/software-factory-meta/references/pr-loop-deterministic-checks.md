# Deterministic checks and regression fixtures for pr_loop.py

When implementing the PR-loop gate, add or run deterministic checks for these scenarios. The fixture runner is `scripts/pr_loop.py` and `scripts/test_pr_loop_negative.py` in the `commit-and-pull-request` skill directory. Run from the canonical skill directory only (see Canonical skill path resolution in SKILL.md).

## Core merge-gating scenarios

- **Disabled auto-merge** — repository `allow_auto_merge=false` blocks `--auto`; verify the skill records the blocker rather than bypassing. Exit code: pr_loop returns 1 if required checks can't be established.
- **Unresolved review threads** — PR with green checks and open threads must not merge; verify thread resolution is enforced. pr_loop exits 3.
- **Outdated findings** — a thread marked outdated must be read against current code before disposition; verify the skill does not dismiss it blindly.
- **Stacked branches** — ancestor squash merge must trigger dependent-branch rebase; verify only unmerged changes are carried forward.
- **Changed heads** — after a push, stale verification must be invalidated; verify the skill re-runs checks and requests a fresh review.
- **Failed checks** — a failing check must block merge; verify the skill reports the exact blocker rather than treating pending as done. pr_loop exits 1.
- **Merge cancellation** — a cancelled/rejected merge must not count as success; verify the skill re-queries actual PR state.
- **Empty check list** — pr_loop returns exit 1 ("no check runs found"); READY with zero checks is not a pass.
- **`mergeStateStatus=BEHIND`** — pr_loop returns exit 1 ("PR head is behind base branch").
- **`mergeStateStatus=BLOCKED/UNKNOWN`** — pr_loop returns exit 1 ("BLOCKED: mergeStateStatus=BLOCKED"). These states never produce READY even when all checks pass and all threads are resolved.
- **`mergeable != MERGEABLE`** — pr_loop returns exit 1 ("BLOCKED: mergeable='UNKNOWN'"). Stale evidence never passes.
- **Ruleset unavailable** — if the ruleset API returns no rulesets or no `required_status_checks` rule, pr_loop returns exit 1 ("BLOCKED: effective ruleset unavailable"). No hardcoded fallback checks are used as proof.
- **`gh` command failure** — pr_loop returns exit 1 ("ERROR: ..."). Shell error propagation: do not pipe pr_loop.py output through `tail`, `head`, `grep`, or any filter — a pipe masks the nonzero exit code. Use `set -o pipefail` if you must pipe.

## Required-check state scenarios (pr_loop v0.8.17+)

- **SKIPPED/NEUTRAL required checks** — pr_loop v0.8.16 silently accepted SKIPPED/NEUTRAL required checks as pass. Fixed v0.8.17: only SUCCESS is acceptable; check 3b rejects skipped/neutral required checks against the effective ruleset (exit 1). pr_loop returns exit 1 ("SKIPPED/NEUTRAL REQUIRED CHECK"). Never treat skipped/neutral required checks as pass.
- **Stale head** — pr_loop v0.8.16 read the PR view once and never re-read the head SHA after collecting evidence, so a head change mid-verification went undetected. Fixed v0.8.17: step 4 re-reads the PR view; if head SHA changed, re-loops (or exits 2 on timeout). pr_loop returns exit 2 ("TIMEOUT after Ns; head changed during verification") when the head never stabilizes. A changed head during verification must never produce READY.

## Regression test coverage

`scripts/test_pr_loop_negative.py` runs 17 scenario tests plus a module-path test (18 total). Each scenario asserts the expected exit code and prints the pr_loop.py SHA-256. The module-path test confirms the imported `pr_loop` resolves to the canonical skill directory, never a duplicate.

## Running

```bash
cd "$CANONICAL_SKILL_DIR"
python3 scripts/test_pr_loop_negative.py
```

All scenarios must pass (exit 0 from the test runner). If any scenario fails, the pr_loop.py fix is incomplete or a regression was introduced.

## Pitfalls

- Do not treat a skipped/neutral required check as pass. Only SUCCESS is acceptable for required checks unless the repository policy explicitly allows skipped/neutral for that specific check.
- Do not trust a PR view read once before evidence collection. Re-read the head SHA after checks/threads are collected; if it changed, re-loop or exit 2.
- Do not pipe pr_loop.py output through a filter — a pipe masks a nonzero exit code.
- Do not run pr_loop.py or its tests from a duplicate or alternate skill directory.