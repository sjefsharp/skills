# GitHub-Backed Factory Step

Use when the next factory step is repository, secure setup, ruleset, project, or issue work.

After Step 4 (project creation), create one issue for each later step or task using the `humanizer` skill. Each issue describes the next step or task. Read each issue and perform the work; do not leave an issue unperformed. Write every miscellaneous document, except Agent Customizations, with the `humanizer` skill. Work in the current working directory; do not read or take sibling folders into context. Extra repositories are allowed; access to other repositories requires explicit authorization.

## Prerequisite

Confirm the user has completed SonarQube Cloud onboarding at `https://www.sonarsource.com/products/sonarqube/cloud/signup-free/` before starting. If not, guide them there and wait; do not start Step 1.

## Strict sequence

1. Load `guided-repository-setup` for Step 1: repository creation or configuration. It is the guided repository setup path. Clarify one question at a time: purpose, location, first deliverable, version control, runtime deferral, repo name, visibility, license, and description. Verify the repo and remote. Work in the current working directory; extra repositories are allowed. Do not read or take sibling folders into context. The known second-repository mistake was corrected by merging into `ai-daily-pipeline`. Do not recreate an existing repo; verify it.
2. Load `secure-repo-hygiene` for Step 2: install and run `gh-secure` to audit and configure repository security, then add the reusable CI workflow with hygiene checks and the commitlint gate. Add the commitlint config, commit-msg hook, and CI job; plan to include `commitlint` in the Step 3 ruleset required checks. Validate the PR title with commitlint and require an allowed gitmoji on it; commits may include one optionally. Validate the PR body with required sections, checked checkboxes, and a mermaid diagram in its own section. Verify `gh secure status`, the workflow file, the commitlint config/hook, and the validator. Do not create the ruleset before this step is complete.
3. Load `github-ruleset` for Step 3: create or update the main-branch ruleset without admin bypass or mandatory reviewer approvals, retaining required status checks including `commitlint`, `repo-hygiene`, and no force-push or deletion. Verify the ruleset read-back. Do not create the project before this step is complete.
4. Load `github-project-board` for Step 4: create or configure the project, one named Kanban view, default repository, short description, README, and Todo/In Progress/Review/Done Status options. Verify the project read and view read.
5. Load `github` and use its issue reference for Step 5: clarify issue granularity, labels, and status, one question at a time. When the user supplies a large task description, group related sections into coherent workstreams; do not create one issue per contract section unless the user asks for section-level issues. Create the issues only after the project exists, add them to the project, set their status, and verify with `gh issue list` and `gh project item-list`. After Step 4, also create an issue for Step 5 and for Step 6 and any later step or task using the `humanizer` skill; read each issue and perform the work.
6. Add Step 6 only after Step 5 is verified. Create a post-creation issue for Step 6 with the `humanizer` skill. Do not pre-write Step 7 or later in the ledger, but create issues for later steps or tasks after project creation.

## PR title and body checks

- The commitlint job checks commits and PR titles with the gitmoji wrapper; PR titles require an allowed gitmoji, while commits may include one optionally.
- The repo-hygiene job checks PR body sections, requires checked checkboxes, and requires a mermaid diagram in its own identifiable section.
- The commit-msg hook covers commits; CI covers PR title/body.
- A PR body with unchecked checkboxes or a mermaid block outside a diagram section fails.

## Current-library gate

Apply this gate inside any step that changes dependencies, APIs, library behavior, or tooling. It is cross-cutting, not a numbered step.

1. Identify the library, package manager, and target version from the manifest or step inputs.
2. Resolve with `context7-mcp` or the upstash Context7 skill (`resolve-library-id`) or `find-docs` (`npx ctx7@latest library ...`).
3. Query current docs with `query-docs` or `npx ctx7@latest docs <libraryId> "<query>" --tag <version>`. One topic per query; no secrets.
4. Compare the proposed code/API/config/dependency choices to the current docs; note breaking changes, deprecations, and advisories.
5. Record library/version/source/date/deviations in the step record.
6. If resolution, docs, or the tool fails, mark the step `unverified` and pause. Do not use training data as current docs.

## Preflight

Run `gh auth status`, `git remote -v`, and `git status --short --branch`. Work in the current working directory; extra repositories are allowed. Do not read or take sibling folders into context. The known second-repository mistake was corrected by merging into `ai-daily-pipeline`. Confirm the token has the `project` and administration scopes needed for rulesets. If no remote exists, add it and push; if it exists, verify tracking and do not re-initialize.

## Pitfalls

- Do not start before SonarQube Cloud onboarding is complete.
- Do not use letter suffixes on step numbers; use sequential integers.
- Do not add CI hygiene before secure setup.
- Do not reorder the strict sequence: repository, secure setup, ruleset, project, issues.
- Do not create the project before the ruleset is verified.
- Do not create issues before the project exists.
- Do not duplicate another skill; load it instead.
- Do not choose runtime, language, architecture, or hosting for the user.
- Do not call a step complete without verification.
- Do not use training data as current library documentation; mark the step `unverified` when Context7 cannot resolve or returns stale or ambiguous results.
- Do not ignore GitHub Actions Node.js runtime warnings; update the action major when it requires a newer Node runtime.
- Do not let commitlint parse the gitmoji prefix; strip an allowed gitmoji before linting.
- Do not allow gitmojis outside the catalog; the catalog is the allowlist.
- Do not make commitlint optional or skip the PR title; include it in required checks.
- Do not allow a PR title without an allowed gitmoji.
- Do not require gitmoji on every commit when the policy allows optional commit gitmoji.
- Do not let the PR title or commits bypass commitlint; both are required checks.
- Do not allow unchecked PR body checkboxes; check them off before review.
- Do not put a mermaid diagram outside its own section; give it a heading such as `## Diagram`.
- Do not rely on a generic pre-commit hook for PR title/body; the commit-msg hook covers commits, and CI covers PR title/body.
- Use the commit-msg hook for message linting; a generic pre-commit hook does not receive the commit message.
- Do not assume a repository is already remote; check `git remote -v`.
- Taking a sibling folder into context or carrying a stale second repository forward. Work in the current working directory; extra repositories are allowed. Access to other repositories requires explicit authorization.
- Do not skip post-creation issue creation or write issues without the `humanizer` skill; read each issue and perform the work.
- Do not write a miscellaneous document without the `humanizer` skill, except Agent Customizations.
- Do not take sibling folders into context; work in the current working directory.
- Do not create or change repository visibility without explicit consent.
- Do not assume `gh project` supports view creation or default repository; use `github-project-board`.
- Use the project node ID from `gh project list` as `gh project item-edit --project-id`; `--project-id 1` fails. Read issue numbers from `gh project item-list` under `content.number`, not top-level `number`.
- Do not delete the built-in `Status` field; extend its options through `github-project-board`.
- Do not create a second Kanban view; convert the default view or remove duplicates.
- Do not let the skill become a long document; move detail to references.
