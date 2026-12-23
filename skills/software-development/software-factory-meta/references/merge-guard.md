# Software Factory merge guard

The reusable implementation and negative tests are in `templates/merge-guard/`. The project supplies its own repository policy in `software_factory_merge_policy.json`. Do not embed repository names in the guard or generic skill.

## Installation and verification

1. Inspect the target Hermes profile, existing hooks and repository policy. Preserve existing configuration. With the profile owner's authorization, install the guard and tests into the profile's hooks directory and merge the repository's additional required checks into the adjacent policy file. Do not overwrite another repository's policy.
2. Configure a synchronous `pre_tool_call` shell hook for terminal, execute_code, GitHub and merge tools, with fail-closed behavior. Use the installed absolute script path. Have the authorized profile owner approve the exact hook through Hermes' consent mechanism. Do not silently approve changed scripts.
3. Run the bundled tests and `hermes hooks doctor`. Confirm the hook is approved and unchanged. Run `hermes hooks test pre_tool_call --for-tool terminal --payload-file FILE` with a synthetic payload containing `args.command` for an auto-merge attempt. Require a block. Start a fresh agent session and verify its hook configuration.
4. Verify effective GitHub rules and required check names separately. Where authorized, make substantive quality checks required server-side. The local hook checks recognized tool calls only and cannot secure arbitrary code execution or other clients. Never assume a local hook protects the repository globally.

## Merge procedure

Require a current open non-draft PR, clean merge state, successful checks on the exact head, resolved review threads and no existing auto-merge request. Use the standalone literal `gh pr merge N --repo OWNER/REPO --squash --match-head-commit FULL_SHA`. If blocked, investigate and repeat verification. Do not enable auto-merge, use admin bypass or direct merge APIs. Confirm the merged state and reconcile linked issues.

The policy supplements effective GitHub requirements with project-specific check names. Unknown or unavailable verification evidence blocks a merge. Changes to the guard require renewed Hermes consent and tests.
