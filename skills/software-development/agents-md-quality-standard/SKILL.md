---
name: agents-md-quality-standard
description: Set and audit AGENTS.md files with a quality standard.
version: 0.3.0
license: MIT
author: Sjef Jenniskens (sjefsharp, specification), Hermes Agent (original), Codex
  (revision)
metadata:
  hermes:
    tags:
    - AGENTS.md
    - Instructions
    - Documentation
    - Quality
  tags:
  - Agent Instructions
  - Documentation
  - Quality
platforms:
- linux
- macos
---

# AGENTS.md Quality Standard

This skill helps you write, review, audit, or refactor AGENTS.md files as a coherent execution contract. It does not design software, approve architecture, or replace a repository's own documentation. Use the current repository as the workspace. Read another repository only when the task explicitly authorizes it. Apply it in every Hermes profile that creates or changes agent instructions, and keep one canonical copy in this skill rather than duplicating it across profiles or files.

## When to Use

- Creating a root or nested AGENTS.md.
- Reviewing an existing AGENTS.md for clarity, scope, or obligation level.
- Auditing a repository's AGENTS.md hierarchy and its references.
- Refactoring instructions after a repository change.
- Deciding whether a requirement belongs in AGENTS.md, docs/, or a skill.
- Resolving a disagreement about the ~100-line guidance.

## Prerequisites

- Read access to the repository's AGENTS.md files and the documents they reference.
- No credentials, environment variables, or installs are required for the standard itself.
- Primary references: ISO/IEC/IEEE 29148:2018 (https://www.iso.org/standard/72089.html), IETF BCP 14 (https://www.rfc-editor.org/info/bcp14), RFC 2119 (https://www.rfc-editor.org/rfc/rfc2119), RFC 8174 (https://www.rfc-editor.org/rfc/rfc8174), and the AGENTS.md specification (https://agents.md/).

## How to Run

Use this skill directly in a conversation: name the repository and the task, such as "review the root AGENTS.md" or "refactor the nested AGENTS.md files." Name the current working directory and its scope. Read another repository only when the task explicitly authorizes it. There is no CLI. For a repository audit, discover files with `search_files`, inspect them with `read_file`, and apply changes with `patch` or `write_file`. Run any repository-specific checks through the `terminal` tool only when the repository defines them.

## Quick Reference

- Root AGENTS.md: shared execution contract and context router.
- Placement: highest scope where a rule is universally valid, lowest scope where it stays relevant.
- Nested AGENTS.md: scope-specific behavior only; no inherited duplicates.
- AGENTS.md is an evolving execution contract, not an append-only list.
- ~100 lines: a maintainability heuristic, not a limit or quality gate.
- Normative keywords: BCP 14. Use MUST for mandatory, SHOULD for recommended, and avoid MUST for preferences.
- Progressive disclosure: explicit, conditional references to canonical docs, specs, ADRs, and skills.
- Enforcement: use hooks, linters, tests, and CI where feasible; do not rely on prose when a check exists.
- Prefer portable instructions; make runtime-specific behavior explicit.
- Audit: inspect the whole hierarchy before changing anything; revalidate after.

## Procedure

1. Discover and inspect every AGENTS.md file and its referenced documentation. Use `search_files` to locate them and `read_file` to read each file and its targets.
2. Build the effective hierarchy: root, nested files, inheritance, applicability, and authority. Identify which document is the source of truth for each requirement. Check repository scope: the current working directory is the workspace; extra repositories are allowed and must be documented explicitly. Do not read or take sibling folders into context.
3. Evaluate every instruction against the quality bar: concise, atomic, unambiguous, actionable, consistent, feasible, and verifiable. Check BCP 14 keywords, domain-specific ubiquitous language, and a Trigger → Action → Expected Outcome shape where it fits.
4. Flag instructions that are redundant, conflicting, ambiguous, obsolete, misplaced, or unverifiable. Separate style problems from behavioral ones.
5. Decide placement by semantic relevance, applicability, authority, and scope. Do not decide by file length. Move a rule only when the new scope is more accurate.
6. Refactor the hierarchy as a whole. Consolidate repeated rules, rewrite unclear ones, relocate misplaced ones, and remove obsolete ones. Do not append a new instruction when an existing one can be updated.
7. Apply progressive disclosure. Link explicitly to canonical documentation, specifications, ADRs, and skills when the detail belongs there. Never hide an essential behavioral requirement behind an optional or ambiguous reference. Do not create a new doc when an appropriate canonical resource already exists. Name files by domain, subject, and purpose, and say when and why to load them. Load only context relevant to the task. Keep detailed procedures, domain knowledge, and implementation guidance in dedicated skills or canonical docs. Do not duplicate authoritative information or introduce competing sources of truth. Keep relocated content discoverable, accessible, and traceable.
8. Move deterministically enforceable requirements into hooks, linters, tests, or CI quality gates where feasible. Do not use behavioral instructions as a substitute for a check that already exists.
9. Correct non-compliant instructions without changing their intended meaning, scope, or obligation level. Preserve MUST/SHOULD distinctions unless the source clearly requires a change.
10. Verify that every referenced resource exists and is accessible. Check that no effective requirement was lost, weakened, duplicated, or unintentionally introduced.
11. Revalidate the complete hierarchy and report any remaining non-conformities. If any instruction was added, changed, or removed, repeat the holistic evaluation.
12. Keep one canonical definition. Do not duplicate this standard across profiles, skills, or instruction files.

## Pitfalls

- Treating ~100 lines as a hard limit. Correctness, completeness, coherence, and placement outrank brevity.
- Relocating or rejecting a correct instruction only to satisfy a line-count target.
- Duplicating shared rules in nested AGENTS.md files.
- Putting domain detail in the root when it belongs in docs/ or a dedicated skill.
- Hiding essential behavior behind an optional link.
- Using MUST for preferences or SHOULD for mandatory obligations.
- Creating a new documentation file without checking for an existing canonical resource.
- Changing instructions without re-reading the rest of the hierarchy.
- Claiming a reference exists without checking it.
- This standard supersedes any rule that treats ~100 lines as a hard limit or automatically sends new requirements to separate documentation files.
- Keep universal rules in the appropriate AGENTS.md even when the file grows, and treat a long file as a signal to review information density, redundancy, scope, and progressive disclosure.
- Taking a sibling folder into context or carrying a stale second repository forward. Work in the current working directory; extra repositories are allowed.

## Verification

Use this single check: every instruction has one clear scope, one obligation level, and one verifiable outcome, and every reference resolves to an accessible canonical resource. Confirm the hierarchy identifies the workspace and states when access to another repository is authorized.  If any instruction fails that check or a requirement was lost, the hierarchy is not ready.