# Source naming and comment policy

## Scope

Apply the policy to hand-written source owned by the project. Reject new code comments, Python docstrings and documentation comments in supported languages. Use descriptive names, types and tests to express behavior. Put decisions and rationale in the canonical documentation or ADR process. GitHub issue and PR discussion, reviews and explicit approvals remain allowed.

Use the domain vocabulary within its bounded context. Name tests for the behavior or component they exercise. Do not name source files or identifiers after transient issue, PR or ticket numbers. Preserve meaningful domain identifiers, including ADR identifiers.

Preserve shebangs and compiler directives, vendor code, generated output, YAML and other configuration, StrictDoc documents and Archi model data. The checker excludes common dependency and generated directories. Review repository-specific ownership and generated paths before using it. It does not interpret prose documents as source comments.

## Installation

The reusable files and pinned dependency are in `templates/code-comments/`. Install the dependency in a dedicated Python environment, then register `software_factory_source_policy_hook.py` as a synchronous fail-closed Hermes `pre_tool_call` hook for terminal and execute_code. Use the environment's Python and the absolute hook path. Obtain Hermes hook consent for the exact command and verify it with `hermes hooks doctor`.

The hook checks staged changes before recognized git commits and the branch against its upstream before recognized pushes. It rejects alternate commit forms that could include unstaged files. Run commits and pushes separately with the terminal workdir set to the repository. It blocks recognized git operations from execute_code. It cannot police arbitrary code execution, other clients, or every shell syntax. Use a protected CI check for independent enforcement where authorized.

Run the checker with `--root REPO --all` for an existing baseline, or with `--root REPO --base BASE --target HEAD` for a branch comparison. The default compares the index to HEAD. Exit zero means no detected additions, one means a violation, and two means verification failed. Unsupported languages and non-Python identifier semantics require additional project checks.

## Cleanup

Review hand-written source and remove explanatory comments and docstrings without altering behavior. Preserve machine directives and external or generated files. Re-run the project tests and generators in verification mode. Do not rewrite generated artifacts by hand. Rename affected files and update all references and test discovery commands together.
