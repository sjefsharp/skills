---
name: commit-and-pull-request
description: Commit finished work and open a PR with approval gates.
version: 0.8.20
author: Sjef Jenniskens (sjefsharp, specification), Hermes Agent (original), Codex
  (revision)
license: MIT
metadata:
  hermes:
    category: software-development
    related_skills:
    - software-factory-mistake-remediation
    tags:
    - Git
    - Commits
    - Pull Requests
    - Reviews
    - CI
    - Approvals
    - PR Continuation
    - Process Components
    - Work Products
    - Handoff Contracts
    - Auto-Merge
    - Branch Cleanup
    - GitHub Relationships
    - Project Sync
  tags:
  - Git
  - Pull Requests
  - Verification
platforms:
- linux
- macos
---

# Commit and Pull Request Lifecycle

This skill covers committing coherent, verified work and opening a pull request in the right order, including when approvals gate merge rather than PR creation. It does not replace the general `github` skill, and it does not authorize bypasses of review, CI, or repository rules. The helper `scripts/pr_loop.py` is skill-local: run it from the skill directory containing this `SKILL.md`, not from the repository. If auto-merge is blocked by a required review, change the ruleset first only with explicit owner approval and verify the effective rules; do not use `--admin` or a ruleset bypass.

## When to Use

- After implementing or editing a coherent unit of work.
- Before deciding whether to commit to the current branch or a feature branch.
- After pushing, when deciding whether and when to open a PR.
- When an approval is pending and you need to know whether approval gates the PR or the merge.
- When starting clean, finishing clean, or tying PRs/issues/checks/reviews together end to end.
- Verifying the current head before a guarded merge, monitoring it to `MERGED`, and cleaning up the local repository after merge.
- Applying a process component contract to commits or pull requests without changing the commit/PR ports.
- Producing the commit -> PR and PR -> merge handoff contracts required before the next section/step starts.

## Prerequisites

- Authenticated `gh` (`gh auth status`).
- A Git remote and explicit owner/repo if needed (`gh repo view OWNER/REPO`).
- Repository policy for branch names, commit messages, PR titles/body, required checks, and merge rules.
- The project's test/lint/typecheck commands and commitlint wrapper if configured.
- No credentials or environment variables are required for the meta skill itself; never commit secrets.

## How to Run

Invoke through the `terminal` tool. Use `write_file`/`patch` for edits, `git add`/`git commit`/`git push` for Git, and `gh` for PR/review/CI reads. Prefer explicit JSON reads over prose summaries. A commit is a checkpoint for verified work, not a substitute for running the repository checks; a PR is the CI/review surface, not a replacement for local verification.

## Quick Reference

- `git status --short --branch`
- `git fetch origin`
- `git checkout main && git pull origin main`
- `git checkout -b feat/description` (or `fix/`, `chore/` for docs/tooling)
- `git add <specific files>`
- `git commit -m "<allowed gitmoji> <type>(scope): <summary>"`
- `git push -u origin HEAD`
- `gh pr create --title "<allowed gitmoji> <type>(scope): <summary>" --body-file /tmp/pr.md`
- `gh pr edit <N> --body-file /tmp/pr.md`
- `gh pr view <N> --json number,state,title,body,headRefName,baseRefName,mergeable,reviewDecision,commits,closingIssuesReferences,reviews,comments,statusCheckRollup`
- `gh pr checks --watch <N>`
- `python3 scripts/pr_loop.py --repo OWNER/REPO --pr N --interval 15 --timeout 600`
- `python3 scripts/test_pr_loop_negative.py` (negative regression tests for pr_loop.py exit codes)
- `gh api graphql -f query='mutation { resolveReviewThread(input: { threadId: "<thread-id>", clientMutationId: "resolve-comment" }) { clientMutationId } }'`
- `gh run list --branch <branch> --limit 5`
- `gh run view <RUN_ID> --log-failed`
- `gh api repos/OWNER/REPO --jq '.permissions.admin'`
- `gh api graphql -f query=...` (reviewThreads `isResolved`)
- `gh pr merge N --repo OWNER/REPO --squash --match-head-commit FULL_SHA` after verification
- `gh pr view <N> --json state,mergedAt,mergeStateStatus,mergeable,reviewDecision`
- `python3 scripts/pr_loop.py --repo OWNER/REPO --pr N --interval 15 --timeout 600`
- `git checkout main && git pull origin main`
- `git push origin --delete <branch>`
- `git branch -d <branch>`
- Language gate: PR bodies, comments, issue bodies, and final responses must be English; do not paste Dutch CLI/render output. Translate any Dutch before updating the PR and re-run the hygiene/validation read-back.
- Secret boundary: do not commit, print, paste, or copy key values; keep credentials in Hermes/`.env` and GitHub Actions secrets. Do not save keys outside the approved environment or in the GitHub repository.
- Publication boundary: do not describe deferred/optional audio or website/content as first-slice delivery or as published. Audio is deferred; external publication is a separate approved/manual step and requires a live check before a publication/verification claim.
- PR body editing: create/edit with `--body-file`; do not pass multiline Markdown with backticks or a mermaid block inline in a shell command. Editing a body does not always trigger a fresh workflow; if the run still sees the old body, push a new commit to trigger a fresh run.
- PR body sections: include `## Changes`, `## Functional`, `## Technical`, and `## Risk of failure` plus a mermaid diagram in its own `## Diagram` section. The repo-hygiene gate requires those headings; a body that omits one fails even when the content is complete.

## Procedure

1. Establish the baseline: `git status --short --branch`, confirm the working tree state, and fetch `origin`. Do not commit to `main` unless repository policy explicitly allows it; use a feature branch otherwise.
2. Make the smallest complete change and verify it against acceptance criteria. Run the formatter, linter, typecheck, tests, and repository-specific gates on affected areas. “Finished” means verified with live evidence, not merely written or staged.
3. Stage specific files and commit with an allowed gitmoji plus Conventional Commits. Commit coherent verified units; avoid secrets, generated junk, and unrelated drive-by changes. If commitlint is configured, run it or rely on the hook and fix the message before pushing.
4. Push the branch with `git push -u origin HEAD`. Before pushing, check the branch name against the repository's Conventional Branch policy; if it fails, rename the branch before pushing. A branch that fails repo-hygiene is not ready to open a PR. Do not open a PR before the branch is pushed and CI-checkable.
5. Open the PR promptly after push. Use `--body-file` for the PR body; do not pass multiline Markdown with backticks or a mermaid block inline in a shell command. The body must include `## Changes`, `## Functional`, `## Technical`, and `## Risk of failure`, plus a mermaid diagram in its own `## Diagram` section. It must reference or close the issues it resolves (for example `Closes #13`, `Fixes #19`, `Refs #42`), pass `repo-hygiene`, and use an allowed gitmoji plus Conventional Commits in the title. Keep the title short enough that GitHub's merge commit (`title (#N)`) stays under the commit header limit. If repository policy explicitly requires owner approval before PR creation, ask/record it; otherwise approval normally gates merge, not PR creation.
6. Read the PR back with `gh pr view <N> --json ...` and run `python3 scripts/pr_loop.py --repo OWNER/REPO --pr N --interval 15 --timeout 600` until it exits 0. Treat `gh pr checks --watch <N>` as a convenience only: do not rely on it as the sole loop, because external checks (SonarCloud) can finish later or watch can return on terminal states you did not need. Do not stop at the first failure or at pending checks; treat a failing check as a continuation: read the failure log, fix the cause, commit, push, and re-run the loop. Repeat until the script exits 0 or you must report an exact blocker. Never claim green without live `gh pr checks` evidence. If a required check suite is queued with zero check runs, do not infer pass or bypass it. Match the trigger to the check: a commit event is the natural trigger for CodeQL/security analysis (an empty commit is acceptable when no content change is needed), while an app-backed check such as SonarCloud may require a PR state change such as close/reopen to produce a check run. After re-triggering, confirm the new check suite has at least one run and the exact required check name is present; do not merge on the previous head's green checks. If it still never reports, hold and report the exact blocker.
7. Read every review thread with `gh api graphql` (reviewThreads) plus `gh pr view <N> --json reviews,comments`. Do not treat a reaction as resolution. Respond to and fix each review comment; resolve each thread with `resolveReviewThread` using both `threadId` and `clientMutationId`, then re-query and require every thread `isResolved: true`. Do not claim resolution from a successful mutation alone. If a thread asks for a substantive change, resolve it only after the fix is committed and re-read; a resolution without a fix or an explicit owner decision is not acceptable. If a thread ID returns NOT_FOUND, retry with `clientMutationId`; if it is still unresolved, report that exact blocker. No unresolved threads before merge.
8. Verify the current head, all effective required checks and project quality checks, review threads and merge state. Use the standalone literal `gh pr merge N --repo OWNER/REPO --squash --match-head-commit FULL_SHA` only after verification. Never enable auto-merge while checks are pending.

Repository auto-merge permission, per-PR auto-merge and project status automation are distinct. Follow the Software Factory merge guard and current-head verification. Never bypass checks with admin access, direct APIs or auto-merge. Re-read the actual merged state and reconcile the linked issues.
9. After merge: comment on linked issues with PR link/resolution, verify PR state `MERGED` and `mergedAt`, linked issue closure (or close explicitly if work is complete) and project Status sync/reconciliation, sync local main (`git checkout main && git pull origin main`), delete the remote and local feature branch unless policy requires otherwise, and confirm `git status --short --branch` is clean. Start clean, end clean: no uncommitted files, no stale branch, no failing checks, no unresolved review threads, no open issues the PR claims to close.

## PR Review Dashboard artifact publication

Publish a reusable artifact named "PR Review Dashboard" to the PR's Artifacts tab after CI passes and before merge. The artifact gives reviewers visual evidence, risk information, issue relationships, and a concise tour of the actual change.

**When to publish:** After all required checks are terminal SUCCESS and before merge. Publish only after the final head SHA is verified — force-pushing after publication orphans the artifact because artifacts are associated with a head commit; squash merge removes it.

**Commands:**
- `gh pr-artifact publish <PR> <file> --name "PR Review Dashboard"` — create or update by name
- `gh pr-artifact list <PR>` — list artifacts attached to the PR
- `gh pr-artifact view <PR> <artifact-number> --json body` — read back and verify head SHA association
- `gh api "repos/OWNER/REPO/pulls/<PR>/artifacts"` — API check

**Contents:**
- Plain-language change summary (what changed, why, who is affected)
- Risk indicators with labels and rationale (likelihood, impact, classification, concrete damage)
- Possible damage and mitigation
- Residual risk and uncertainty
- Before/after diagram or decision path (Mermaid for validation logic, component diagrams for architecture)
- Code tour linking to important files
- Issue hierarchy and dependency relationships
- Closing references
- Test and CI evidence
- Unresolved review questions or limitations
- PR number, base SHA, head SHA, generation time

**Verification:** Read the artifact back from GitHub and verify its content and head SHA association. If publication is unavailable (public preview, permission, or feature flag), report the exact reason and provide a Markdown fallback; leave artifact publication unverified.

Review currency and contract attribution: reviews are per commit. Before merge, confirm the latest review's commit equals the PR head and every thread is resolved; a review on an older commit is not approval for the current head. If the review bot lags or the latest review is stale, request a fresh review (or a no-op commit/close-reopen if the bot does not trigger) and do not merge on the stale review. For contract/attribution findings, verify the canonical contract, UID, or handoff ID before editing; if the claim is historic, record a correction note and preserve the original rather than rewriting closed history.

## PR lifecycle enforcement

Cross-cutting gate for any PR or issue work. See `software-factory-meta` for the full 11-point invariant list and `github-pr-backlog-recovery` for the sequential recovery procedure. This skill enforces:

1. **Auto-merge permission checked at initiation** — run `gh api repos/OWNER/REPO --jq '.allow_auto_merge'` before starting PR work. Record the setting for context. Follow the guarded, head-bound merge procedure when every gate is green; do not enable per-PR auto-merge.
2. **PR not complete on green CI / submitted review / requested auto-merge** — completion requires `MERGED` + `mergedAt`, all threads resolved or dispositioned, all required checks terminal green, linked issues closed, and project Status Done.
3. **Every finding gets an evidence-based disposition** — fix valid findings (commit, push, add regression test), record disposition for rejected findings, resolve the native thread only after the fix/disposition. Outdated threads are read against current code.
4. **Oldest eligible PR first in recovery sequence** — process one PR at a time in creation order; do not open the next while an earlier is blocked. Record exceptions.
5. **Stacked ancestry detected before downstream updates** — after ancestor squash merge, rebase dependent branches onto new main before any downstream work.
6. **Only unmerged changes carried forward** — verify diff after rebase contains only dependent PR changes.
7. **Checks and review bound to latest head** — after any push, re-run checks and request fresh review; a review on an older commit is not approval.
8. **Changed heads invalidate stale verification** — re-run checks and request fresh review after any commit or PR state change.
9. **Blockers prevent advancement, escalated by risk** — record exact blocker and stop; high-risk/irreversible needs owner authorization, low-risk reversible proceeds with recommendation recorded for reversal.
10. **No admin bypass or unapproved policy changes** — never use `--admin` or ruleset bypass; changing settings/rulesets/access requires explicit owner authorization.
11. **Issue closure and project status verified after actual merge** — after merge, comment linked issues, verify `MERGED`/`mergedAt`, close issues explicitly if needed, sync project Status to Done, confirm clean local/branch.

#### Deterministic checks and regression fixtures

Add or run deterministic checks for these PR lifecycle scenarios (the fixture runner is `scripts/pr_loop.py` in this skill directory):

- **Disabled auto-merge** — `allow_auto_merge=false` must block `--auto` and be reported, not bypassed.
- **Unresolved review threads** — green checks with open threads must not merge.
- **Outdated findings** — outdated threads must be read against current code before disposition, not dismissed.
- **Stacked branches** — ancestor squash merge must trigger dependent rebase with only unmerged changes carried forward.
- **Changed heads** — after a push, stale checks/reviews must be invalidated and re-verified.
- **Failed checks** — a failing check must block merge and report the exact blocker.
- **Merge cancellation** — a cancelled/rejected merge must not count as success; re-query actual PR state.

If a check or fixture is missing, mark the step `unverified` and report the gap. Do not declare completion from documentation changes alone.

## SonarCloud investigation and recovery

When a required check `SonarCloud Code Analysis` fails or a PR is blocked with `mergeStateStatus: BLOCKED` and the reason mentions SonarCloud, do NOT classify it as infrastructure or pre-existing without querying the actual Quality Gate and issues. GitHub check status alone is not sufficient: the check can report SUCCESS while a SonarCloud issue remains OPEN in the project analysis.

**Procedure:**

1. **Read PR state**: `gh pr view <N> --json headRefOid,mergeStateStatus,mergeable,statusCheckRollup`. Record head SHA. If `mergeStateStatus` is `BLOCKED` or `UNSTABLE`, read the failing check log with `gh pr checks <N> --json name,state,bucket` and `gh run list --branch <branch> --limit 5` then `gh run view <RUN_ID> --log-failed`.

2. **Query the actual Quality Gate** via the SonarCloud Web API (project key from `.sonarcloud.properties` or `sonar-project.properties`, typically `<owner>_<repo>`):
   - `GET https://sonarcloud.io/api/qualitygates/project_status?projectKey=<PROJECT_KEY>&pullRequest=<PR_NUMBER>`
   - Parse `projectStatus.status` and `projectStatus.conditions`. A failing condition with `errorThreshold` explains the block.
   - Also query without `pullRequest` for the main-branch gate.

3. **Query the actual issues** (paginate `ps=100`, `p=1..N`):
   - `GET https://sonarcloud.io/api/issues/search?componentKeys=<PROJECT_KEY>&pullRequest=<PR_NUMBER>&p=<P>&ps=100`
   - Also query with `types=CODE_SMELL` for main-branch issues.
   - Extract: key, rule (e.g. `python:S8786`), status (`OPEN`/`CLOSED`), line, hash, creation/update dates.

4. **Confirm the analysis matches the current head**: compare the issue hash to the current file content. A stale issue (created before the last push, hash not matching current code) may need a fresh analysis through CI. Do not merge on stale evidence.

5. **Fix the real finding** (not suppress it): implement a focused correction that removes the problematic regex/scan behavior while preserving semantics. For `python:S8786` (super-linear backtracking):
   - Replace variable-length `\s*` before literals with fixed delimiters or word boundaries (`\bfor\b` instead of `\s+for\s+` when surrounding whitespace is not semantically required).
   - Prefer O(n) patterns: single-character delimiters (`;`), word-boundary assertions (`\bfor\b`), or non-regex string operations (string search).
   - Add regression tests: delimiter with/without surrounding whitespace, "for" inside words vs standalone, long inputs (50k+ chars) that would expose O(n²) backtracking.
   - Run local tests and the repository validator before pushing.

6. **Verify the fix with a scale test**: benchmark old vs new regex on large inputs (e.g. 50k whitespace chars). The new pattern must be O(n) linear; the old must show O(n²). Include the benchmark in the PR body or a test.

7. **Push to the existing PR branch** and wait for fresh SonarCloud analysis on the new head. Re-query the Quality Gate and issues. If it still fails, investigate the new evidence and correct the cause. Do not merge until the Quality Gate is OK and all issues are CLOSED or the analysis confirms no new issues.

8. **After merge, re-query the main-branch gate** and confirm all issues are CLOSED. Stale issues from old analyses may remain in the database but must not block; verify the current main gate status.

**Prohibited for S8786:**
- Do not disable or weaken the rule or Quality Gate.
- Do not mark genuine findings as false positives merely to make CI green.
- Do not suppress the rule without a technically justified and authorized reason (and even then, document the justification).
- Do not bypass required checks or merge on stale analysis.

**Durable lesson:** A GitHub check named `SonarCloud Code Analysis` with `SUCCESS` is not sufficient proof that no SonarCloud issue exists. The quality gate and issue query are the authoritative sources. Add a verification step that queries both before declaring a PR mergeable when SonarCloud is a required check.

“After approvals” can mean two different gates: (a) wait for owner approval before committing/PR, or (b) open the PR immediately and require approval before merge. Most review workflows use (b); commit/PR is not merge. With this policy there is no mandatory approval gate; required status checks and resolved review threads still gate merge. Confirm repository policy before choosing (a), and record the choice. Do not use a PR as a substitute for tests, and do not use merge admin bypass or ruleset bypass when a check or required review/thread is still pending.

### Hook evaluation and decision

Use the Software Factory merge guard for recognized merge tool calls. Verify its registration and consent before relying on it. The guard checks the current head and evidence; GitHub rules remain the server-side authority. A local hook cannot intercept other clients or arbitrary code execution. Test blocked and allowed cases and record any limitations.

### Negative regression tests

- Run `python3 scripts/test_pr_loop_negative.py` from the skill directory to confirm pr_loop.py does not return READY (exit 0) for missing checks, failed checks, pending checks, unresolved threads, head-behind-base, `BLOCKED` merge state, `UNKNOWN` mergeable, GraphQL pagination gaps, `gh` command failure, SKIPPED/NEUTRAL required checks (exit 1 — never treated as pass), or a stale head that never stabilizes (exit 2 on timeout — never READY). All scenarios must pass. The test asserts the imported module path resolves to the canonical skill script and prints the script SHA-256.

- Never run pr_loop.py or its tests from an alternate or duplicate skill directory. Only the canonical directory containing this SKILL.md is the installed implementation. Duplicate directories can shadow the canonical script and validate the wrong implementation.

- Before trusting READY, cross-check with `gh pr view <N> --json number,state,title,body,headRefName,baseRefName,mergeable,reviewDecision,commits,closingIssuesReferences,reviews,comments,statusCheckRollup` and `gh pr checks <N> --json name,state`. Query GraphQL `reviewThreads` for all `isResolved: true` before merge; confirm each thread has a substantive response/fix or an explicit owner decision, not only a resolution. Confirm `git status --short --branch` is clean before and after merge. Confirm every required check bucket is present and `pass`/conclusion SUCCESS; a required check that is absent or not reporting blocks completion and must be reported as an exact blocker. Confirm issue references in the PR body match the linked issues the PR is meant to close. Confirm the PR body's status, approval, and blocking claims match the final artifacts and review decisions; update them before declaring completion. Confirm the body includes `## Changes`, `## Functional`, `## Technical`, `## Risk of failure`, and a mermaid diagram in its own `## Diagram` section; confirm checked checkboxes only. Confirm a head-bound merge was used only with all gates green; the PR is `MERGED` with `mergedAt`; linked issue closure/project Status is reconciled; local main is synced; and the remote/local feature branch is deleted unless policy requires otherwise. Confirm no `--admin` or ruleset bypass was used.

If any check fails or the script exits nonzero, the verification step is not complete: read the failure log, fix, push, and re-run `python3 scripts/pr_loop.py ...` until it exits 0 or the exact blocker is reported.

Before opening a PR, confirm the commit -> PR handoff exists and the consumer readiness criteria are met. Before merge, confirm the PR -> merge handoff exists and every merge readiness port is satisfied. If a required port or evidence is missing, mark the step blocked or `unverified`; do not open or merge.

## Changelog

### 0.8.15

- Added SonarCloud investigation and recovery procedure (query Quality Gate and issues, confirm analysis matches head, fix real finding with O(n) pattern, scale-test, push, re-query, do not merge until gate OK and issues CLOSED).
- Added pitfall: GitHub check `SonarCloud Code Analysis` with `SUCCESS` is not proof no issue exists; Quality Gate and issue API are authoritative.
- Added pitfall: incomplete S8786 fix (`\s*;|\s+for\s+`) still O(n²); correct fix uses word boundaries (`\bfor\b|;`) or non-regex string search, verified by scale test.
- Added pitfall: stale SonarCloud issues from old analyses remain in database but must not block; verify current main gate after merge.
- Added durable lesson: a green GitHub check can coexist with an OPEN SonarCloud issue; query both before declaring mergeable.
- /learn captured: agent assumed SonarCloud failure was infrastructure-related; actual finding was super-linear backtracking in `scripts/validate_hygiene.py`; incomplete fix left issue OPEN on main.

### 0.8.16

- Added Hook evaluation and decision section: no pre_tool_call hook configured; documented why a decorative hook is not added (redundant with pr_loop.py and GitHub rulesets, string match incomplete)
- /learn captured: PR #134 merged with incomplete S8786 fix (`\s*;|\s+for\s+`) still O(n²); complete fix uses word-boundary `\bfor\b|;` verified by scale test
- /learn captured: PR #135 rebased onto main with complete fix; Quality Gate OK, issue CLOSED
- /learn captured: PR #137 failed repo-hygiene for missing `## Summary`/`## Impact` sections and non-Conventional branch name (`test/` not allowed)
- /learn captured: has_real_reference regex missing colon made `None/deferred` appear valid; fixed in validate_hygiene.py
- /refine applied: test file naming (behavior-based), production imports (no logic duplication), colon bug fix, canonical skill path resolution, hook decision documentation

### 0.8.17

- Fixed pr_loop.py: SKIPPED/NEUTRAL required checks were silently accepted (OK_STATES included SKIPPED/NEUTRAL). Now only SUCCESS is acceptable; SKIPPED/NEUTRAL required checks return exit 1. Added check 3b: rejects skipped/neutral required checks against the effective ruleset.
- Fixed pr_loop.py: stale head not detected. Added step 4: re-reads PR view after evidence collection; if head SHA changed, re-loops (or exits 2 on timeout). Added timeout check for head-change re-loops.
- Added negative regression tests: stale_head_permanent (exit 2), skipped_required (exit 1). Total 17 scenarios.
- /learn captured: pr_loop.py treated SKIPPED as OK and didn't re-read head SHA — both bypassed Phase 3 requirements. Negative tests caught both bugs.
- /refine applied: pr_loop.py fixes + test additions verified with 17/17 passing negative tests

- /learn captured: AGENTS.md (protected file) required user approval to edit; after approval, PR #139 merged with AGENTS.md containing SonarCloud procedure, pr_loop rules, and test naming conventions (commit b9da408)
- /refine applied: AGENTS.md updated via PR #139; all lessons now in both skills and project instructions

### 0.8.20

- Fixed Quick Reference branch examples: removed invalid `docs/`, `ci/`, `refactor/` prefixes; use `chore/` for docs/tooling changes
- Added pitfall: Conventional Branch pattern allows only `feature|feat|bugfix|fix|hotfix|release|chore|ai|copilot|cursor|claude|codex`; `docs/` is rejected by repo-hygiene (PR #149 failed, renamed to `chore/`)
- Added pitfall: PR body checkboxes are validated when present, not required to be all template boxes; a docs-only PR omitting the artifact checkbox passed (PR #150)

### 0.8.19

- Added pitfall: validation scripts must not run at module import time; guard behind `if __name__ == "__main__"` with `main()` for test imports
- Added pitfall: CI test jobs need `EVENT_NAME=push` and `HEAD_SHA` env vars; `git rev-parse HEAD` returns merge commit in CI
- Added pitfall: resolve CI head SHA via `GITHUB_HEAD_REF` / `origin/${ref}` instead of `HEAD`
- Historical pitfall superseded: if a head-bound merge fails under branch policy, investigate the blocker; never retry with `--auto` or bypass.
- /learn captured: force-pushing after artifact publication orphans artifact; republish with corrected head SHA before merge

### 0.8.18

- Added PR Review Dashboard artifact publication workflow to SKILL.md procedures
- /learn captured: PR artifact must be published AFTER final head SHA verification (force-pushing after publication orphans the artifact; squash merge removes it)
- /learn captured: CI re-runs on body edits (pull_request `edited` event) - checking artifact checkbox after publication triggers re-validation
- /learn captured: codex-code-review-connector found P1 (bold markdown in field labels breaks scale extraction) and P2 (free-form sections need content validation) - both fixed in validate_hygiene.py
- /refine applied: pr_loop.py head SHA re-read verified working on PR #140 (all 8 checks pass, CLEAN + MERGEABLE)
- AGENTS.md updated via PR #139 with SonarCloud, pr_loop, and test naming conventions
## Pitfalls

- A green check on an older head does not establish readiness. Recheck the current head and resolved review threads.
- A local hook cannot replace server-side branch protection.

## Verification

- Run the canonical PR loop and its negative tests. Confirm the current head, effective required checks, review threads, and actual merged state.
