---
name: git-pr-conventions
description: "Use when preparing a branch, commit, or PR."
compatibility: "Requires the agent-customizations quality tooling."
metadata:
  author: "agent-customizations"
  version: "0.1.0"
---

# Git and PR conventions

## Table of Contents

- [When to Use](#when-to-use)
- [How to Run](#how-to-run)
- [Verification](#verification)
- [Sources](#sources)

## When to Use

Use this skill when preparing a branch, commit, changelog entry, or pull request in agent-customizations. Read the repository instructions before editing or publishing.

## How to Run

1. Use the existing linked task worktree. A native Hermes branch such as hermes/quality-gates uses the repository's Conventional Branch extension. Use a lowercase slug with valid separators.
2. Follow the quality setup in the repository README. Use the same leading Gitmoji in a commit header and a PR title, for example `🐛 fix(hooks): validate pushes`. Put `!` after the scope or type for a breaking header.
3. Add a substantive entry in the appropriate changelog category under Unreleased. When the change needs no entry, supply `Changelog: not-needed - reason` in the PR body and explain the actual reason.
4. Use the `pr-risk-artifact` skill to prepare the PR body and native HTML report for the current PR head. Preserve prior reviewer prose outside managed sections. Verify both stored reports after publishing.

## Verification

Run `npm run test:conventions` in the repository. Read the shared validator's diagnostic and correct the branch, header, or changelog entry it identifies. Rebuild stale PR reports for the current head. Check the real GitHub results before requesting merge.

## Sources

- [Conventional Branch](https://conventionalbranch.org/)
- [Commitlint emoji header example](https://commitlint.js.org/reference/examples.html#include-emojis-in-commit-messages)
- [Gitmoji catalog](https://github.com/carloscuesta/gitmoji/blob/master/packages/gitmojis/src/gitmojis.json)
- [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
