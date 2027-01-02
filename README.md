# Agent Customizations

`skills/` contains the skills loaded by Hermes. `hooks/` contains the shared tool and repository guards. `tests/` verifies the guards and release activation, and `skills/skill-quality-assurance/scripts/validate_skill_md.py` owns structural skill quality checks S01–S09: frontmatter/name/description, line/token limits, table of contents, package-relative references and documented commands, its 28-case self-test, script/function naming, script/command integrity, reference depth/link completeness, and optional evaluation metadata. Run `python3 -B -m unittest discover -s tests`; CI adds clean-room, determinism, JSON/self-audit, and pre-existing non-gating reports. [AGENTS.md](AGENTS.md) defines the Git and review workflow.

## Skill catalog and discovery

The repository publishes reusable packages from `skills/`. Each directory containing `SKILL.md` is a package, including those grouped under `skills/architecture/`. The QA skill runs the Agent Skills reference validator in S01. The repository hook uses the same check for skill drafts and newly created packages, and CI also runs the reference validator across the catalog. Skill metadata uses string values. Linux compatibility is documented in the manifests. [Agent Skills specification](https://agentskills.io/specification)

- **Hermes profiles.** Configure `skills.external_dirs` with the checkout's `skills/` directory. Hermes supports category directories for filesystem discovery. A GitHub tap scans the immediate children of its configured path, so a tap at `skills/` only lists direct packages. Configure an architecture tap at `skills/architecture/` or install an individual package by path if distributing through taps. [Hermes skill discovery and taps](https://hermesagent.com/docs/user-guide/features/skills)
- **Codex projects.** Install a selected package directory with its supporting files under the consuming project's `.agents/skills/` or the user's `~/.agents/skills/`. [Codex skill discovery](https://developers.openai.com/codex/skills)

## Hermes skill bundles

The YAML files in `skill-bundles/` define slash commands for recurring tasks:

| Command | Use |
| --- | --- |
| `/architecture-discovery` | Stakeholder motivation, domain boundaries and vocabulary. |
| `/architecture-modeling` | ArchiMate modeling and terminology. |
| `/architecture-realization` | Native Archi operations and ArchiMate verification. |
| `/domain-design` | Reuse DDD and Ubiquitous Language in any domain-design task. |

DDD and Ubiquitous Language remain individual skill packages. CUE validates structured vocabulary and contracts where configured. Vale checks the terminology in prose against the project's vocabulary. Bundle instructions load the relevant skills for a task. The workflow and project checks control sequencing, validation and approvals.

Keep the YAML files in Git and review changes through the usual worktree and PR flow. Install the version from the primary checkout into each consuming Hermes profile:

```sh
python -B tools/install-skill-bundles.py \
  --profile-dir "$HOME/.hermes" \
  --profile-dir "$HOME/.hermes/profiles/architect" \
  --gateway-aliases
```

The installer copies the tracked YAML into each profile. Run it after updating the primary checkout to deploy bundle changes and remove retired bundles. The installer preserves independently configured files and commands, including identical copies, and reports conflicts with profile-local edits. Use `/bundles` in the profile to inspect the installed commands. The `--gateway-aliases` option uses documented Hermes quick commands for gateway versions that reject a bundle name at dispatch. Those aliases support up to five bare skill names per bundle. After upgrading to native bundle dispatch, run the installer without `--gateway-aliases` to retire the previously managed aliases. After alias changes, verify the commands through each profile's gateway. Restart a gateway serving a messaging adapter if it still uses the previous quick command configuration. Run the installer in the QA Python environment, which includes PyYAML.

Run `python -B tools/validate-skill-bundles.py` before pushing. Its reserved command list in `tools/hermes-reserved-commands.txt` includes the built-in names, aliases and retired commands from the installed Hermes Agent release. Refresh the list from the new release's slash command catalog when upgrading Hermes. [Hermes skill bundles](https://hermesagent.com/docs/user-guide/features/skills#skill-bundles)

## Quality check development

Install the Node version required by `package.json`, then use the same local setup in a clone or task worktree:

```sh
npm ci --ignore-scripts
uv venv .quality-venv
uv pip install --python .quality-venv/bin/python -r tools/quality-requirements.txt
npm run hooks:install
npm run test:conventions
```

Husky checks staged whitespace and the source comment policy before a commit, uses Commitlint for the message file, and checks outgoing branch names before a push. Install the hooks in each worktree that opts in. Registration uses worktree-specific Git configuration. GitHub CI checks the PR independently of local hook installation.

Use a branch such as `hermes/quality-gates` or `fix/validate-reports`. Use a commit subject and PR title such as `🐛 fix(hooks): validate pushes`. A catalog emoji starts the header. Put breaking-change markers after the type and scope. List or search the Gitmoji catalog with `gitmoji -l` or `gitmoji -s QUERY`. Keep the Husky hook stack as the only local formatter gate.

Add a meaningful `Unreleased` entry for a notable change. For a change that needs no entry, put `Changelog: not-needed - reason` on its own line in the PR body. Reviewers verify the reason against the diff.

Publish the reports through `pr-risk-artifact`. Inspect the current remote pair with:

```sh
python3 -B skills/pr-risk-artifact/scripts/verify_pr_evidence.py --repo OWNER/REPO --pr NUMBER --head HEAD_SHA
```

To recheck artifact-only changes in advisory mode, run the **Published PR evidence** workflow for the PR number. This reads the published body and artifact. Before requiring PR conventions, run `npm ci --ignore-scripts` in the primary shared checkout, and check that the installed Commitlint CLI accepts a valid PR title there. Hermes runs the merge guard from that checkout. The rollout uses the `PR_CONVENTIONS_ENFORCE` and `PR_EVIDENCE_ENFORCE` GitHub variables after piloting and verifying each check source. They affect CI enforcement independently of the ruleset.

To make the live evidence recheck mandatory for every merge, run **Controlled quality merge** from the default branch with the PR number and the exact reviewed head. After the branch update rule is active, the Hermes merge hook routes an eligible `gh pr merge` command to this workflow. Its job must use a dedicated GitHub App installed only on this repository. Grant Contents write and Pull requests read. Configure the app client ID as `QUALITY_MERGE_APP_CLIENT_ID` and keep its private key in the `quality-merge` environment as `QUALITY_MERGE_APP_PRIVATE_KEY`. Restrict that environment to the default branch.

Test branch-update restriction separately. The merge app can be the sole pull-request-only bypass actor for a dedicated update restriction. Keep `main-protection` and its review and required checks separately in force for the app. Verify that ordinary UI, direct API, and auto-merge routes cannot update the protected branch while a verified app request can. Enable `PR_EVIDENCE_ENFORCE` and require `PR evidence` only after that pilot. The advisory workflow reports `PR evidence advisory` before activation. The merge request binds the exact head, and the verifier rereads mutable reports immediately before it. GitHub does not provide an atomic condition on the artifact revision.

## Authoring

Use the task's existing linked worktree, branch and pull request. For new work, fetch the remote and start one worktree from `origin/main`. Independent sessions can work in separate checkouts at the same time. Start an Architect session in the repository or linked worktree where its task belongs. A workflow job can use its own `workdir`. [Hermes worktrees](https://hermesagent.com/docs/user-guide/git-worktrees) · [Hermes scheduled jobs](https://hermesagent.com/docs/user-guide/features/cron)

For native skill creation, set the authoring profile's `skills.create_dir` to the chosen task worktree's `skills/` directory with `hermes config set`. This setting selects one native creation destination per profile and exposes those draft skills to that profile's skill discovery. Resolve pending skill approvals before changing the destination. Edit existing shared skills with exact file tools in the session's linked worktree and publish through the task's pull request. A workflow that must consume only released skills can use a profile configured with the primary checkout's `skills/` as its external directory and without the authoring destination. [Hermes skill discovery](https://hermesagent.com/docs/user-guide/features/skills)

Write hook changes under the same worktree's `hooks/` directory. Run the tests and open or update the task's pull request. Record the change, rationale, verification and exact head in the PR. Use squash auto-merge after successful checks and review.

## Hermes hook policy

The repository's `hooks/` directory contains the shared shell commands and their policy helpers. Hermes loads shell-hook registrations from the consuming profile's `config.yaml`. The `~/.hermes/agent-hooks/` location is a convention for installed commands. This deployment points those registrations directly to the primary checkout. Hermes gateway hook packages use a separate `HOOK.yaml` and `handler.py` layout. Codex and Claude Code use their own configuration and event contracts. [Hermes events](https://hermesagent.com/docs/user-guide/features/hooks) · [Codex hooks](https://developers.openai.com/codex/hooks) · [Claude Code hooks](https://code.claude.com/docs/en/hooks)

Register the guards as [Hermes shell hooks](https://hermesagent.com/docs/user-guide/features/hooks#shell-hooks). Give the comment and repository guards a user-managed Python interpreter with Pygments. Before activating this revision, install the pinned QA dependencies from [the skill requirements](skills/skill-quality-assurance/requirements.txt) into the interpreter used by the repository guard:

```sh
uv pip install --python "$hook_python" -r skills/skill-quality-assurance/requirements.txt
```

Run the command from the repository root with `hook_python` set to the absolute interpreter path from the hook registration. The QA check runs locally on each draft and package. If a dependency is unavailable, the draft check blocks and reports the installation requirement.

Pass the profile home, repository path and expected origin in the repository guard command as before. Both guards use the documented hook JSON on stdin and have no Hermes Python imports.

- Use a fail-closed `pre_tool_call` registration for the repository guard on terminal, code execution, skill management, and file-write calls. It permits `skill_manage` only in the authoring profile and validates new drafts against the selected worktree. Use `skill_manage` for creation only, then use full-file writes or exact replacements within the selected worktree for subsequent edits and supporting files. Add `skills.write_approval: true` for the profile so Hermes stages skill creation for operator review.
- Run the repository guard on `post_tool_call` with the `^skill_manage$` matcher to audit successfully created packages. The hook skips staged requests. The `pre_verify` check requests a correction pass when a new skill in the changed paths has quality findings. The required pull-request workflow validates every newly added skill package in the diff, including creations applied through `/skills approve`.
- Use a fail-closed `pre_tool_call` registration for the comment guard on file edits and Git commit or push commands. The guard checks full-file writes and exact replacements with Pygments. Use absolute paths for file edits and an explicit absolute terminal `workdir` for Git writes so the hook and tool act on the same worktree. If a patch depends on fuzzy matching or arrives as an opaque patch body, re-read the file and provide an exact replacement or a full-file write. Git staging and pull-request checks also inspect the resulting source diff.
- Use Hermes [terminal deny rules](https://hermesagent.com/docs/user-guide/security#user-defined-deny-rules-approvalsdeny) for stash and autostash, while the repository guard also checks tool arguments that may carry a Git command. Retain the pull-request merge check as a fail-closed shell hook for exact-head checks and thread disposition. GitHub enforces the configured protected-branch requirements.

## Use the primary checkout

For direct loading, configure each Hermes profile's `skills.external_dirs` with the primary checkout's `skills/` directory and register the shared shell hooks from its `hooks/` directory. Keep the primary checkout on the remote default branch and use linked worktrees for changes. Verify the loaded skill paths in fresh sessions, approve the new hook commands per profile and run `hermes hooks doctor`. Keep live profile settings, credentials and approvals outside Git. Repository instructions belong in `AGENTS.md` and load in the project worktree.

Hook consent is scoped to the event and command. A file update at the same path can change what an installed hook executes without a fresh consent prompt. Review those changes on the PR before merge. The snapshot utility in `tools/activate-release.py` remains available for profiles that use the previous release directory.

## Periodic update and delivery

Use one Hermes script-only job for the primary checkout. Its script wrapper runs this command with an absolute checkout path. The updater writes `shared/agent-customizations-checkout.json` in the installation's Hermes home.

```sh
python3 -B "$checkout/tools/reconcile-default.py" --repository "$checkout"
```

The updater validates `origin` against this repository, reads the GitHub default branch and corresponding SHA, checks the local branch and worktree, and takes a repository lock. It advances the primary checkout only by fast-forward to the fetched SHA and confirms the result. A local change, a different branch, divergent history or a remote failure records a blocked status. The job preserves a successful update event through subsequent unchanged runs.

Each consuming profile uses a read-only wrapper under its own Hermes `scripts/` directory:

```sh
python3 -B "$checkout/tools/report-checkout.py"
```

Use the wrapper as both `monitor_script` and `script` in a Hermes notification job. The monitor suppresses repeated output and the pre-run script skips the agent when there is no report. Use `deliver: inbox,all` for the inbox and configured home channels of that profile. Set `enabled_toolsets: []` on these jobs. Ask the delivery agent to forward the report verbatim. Check the execution and delivery outcomes separately. [Hermes scheduled tasks](https://hermesagent.com/docs/user-guide/features/cron)

Use [Hermes worktree maintenance](https://hermesagent.com/docs/user-guide/git-worktrees) to inspect and reclaim eligible worktrees. Close the authoring session and clear its temporary `skills.create_dir` selection when the task is done. A selection pointing to a removed worktree cannot authorize skill writes.
