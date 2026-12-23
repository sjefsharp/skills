# StrictDoc requirements baseline

## Purpose

Use StrictDoc 0.33.1 as the managed requirements baseline for traceable, unambiguous, and verifiable functional and non-functional requirements derived from approved strategic intent. StrictDoc is a tool, not the source of truth. The canonical requirement contract stays portable and tool-independent so the factory can replace or upgrade StrictDoc without losing traceability.

This reference supports `software-factory-meta` and `strategic-architecture-motivation`. It does not replace ISO/IEC/IEEE 29148, ArchiMate, or an approved strategy model.

## Non-goals

- Do not invent requirements, approve requirements, or treat a proposed operational contract, task description, or model as approved strategic intent.
- Do not claim full ISO/IEC/IEEE 29148 compliance; use it as an analysis framework and verify the result.
- Do not use generated HTML as the canonical source or as approval.

## Prerequisites

- StrictDoc 0.33.1, Python 3.10 or newer.
- Install with `pip install strictdoc`, or run an ephemeral install with `uvx --from strictdoc==0.33.1 strictdoc export .`.
- Approved `docs/strategy/mission.md`, `docs/strategy/vision.md`, and approved model documents; a record for approvals, clarifications, and change control.
- `clarify` available for one question at a time when ambiguity or insufficient information prevents reliable elicitation.
- No credentials are required for local authoring, export, or review.

## Canonical technology-independent requirement contract

Each requirement should carry:

- `UID`: stable, unique, never reused. Prefer a project prefix such as `ADIQ-FUNC-`, `ADIQ-NFR-`, or `ADIQ-CON-`; use whatever prefix the project already owns.
- `Title`: short and descriptive.
- `Statement`: one atomic requirement, active voice, observable, and testable. Prefer `shall` or `must`; avoid vague adjectives such as `fast`, `good`, or `user-friendly` unless a measurable criterion is attached.
- `Type`: functional, non-functional, or constraint.
- `Source trace`: mission, vision, approved strategic objective, or model element. Use ArchiMate/`derived_from` or `related` references where the model supplies them.
- `Rationale`: why the requirement exists or what need it addresses.
- `Acceptance criteria`: observable conditions that prove the requirement is met.
- `Verification method`: review, test, inspection, analysis, or another method; name the evidence and tool.
- `Status`: `proposed`, `approved`, `implemented`, `verified`, `retired`, or an approved project vocabulary. Approval requires an owner, date, and change-control record.
- `Relations`: parent/child, related, implemented, or verified links. Use StrictDoc Relations when supported; otherwise keep a companion traceability matrix.

An end-to-end trace is: strategic objective -> requirement -> design/implementation -> verification evidence. The trace must survive a tool change.

## Derive from strategic intent

1. Load the approved mission, vision, strategic objectives, and handover contract. Separate approved facts from proposed drafts.
2. Identify ambiguity or insufficient information. Ask one `clarify` question at a time; record the answer, approver, date, and scope. State a recommendation and record the decision or explicit deferral; do not leave a scope question in an approved baseline. If no answer is available, mark the requirement blocked or `unverified` and keep it out of approved scope; do not invent it.
3. Draft candidate requirements from the approved strategic objectives. Classify functional, non-functional, or constraint. Split compound statements and assign a UID.
4. Apply ISO/IEC/IEEE 29148 quality criteria: necessary, unambiguous, complete, consistent, feasible, atomic, verifiable, and traceable. Revise candidates that fail; record blocked items and reasons.
5. Define acceptance criteria and a verification method for each candidate. A requirement with no observable verification path is not ready to approve.
6. Review the candidate set for duplicates, overlaps, and conflicts. Escalate conflicts or gaps before proceeding.
7. Resolve or explicitly defer every open scope question before approval; do not approve a baseline that still carries one. Approve through change control. A strict export or green build is not approval.

## Derive from an ArchiMate motivation model

Use this when the baseline is driven by the ArchiMate Motivation/Strategy model. It adds model-specific source separation and handoff discipline to the generic derivation above.

1. Run `archi validate` and the deterministic validator. List element IDs, types, relationships, assessments, and `document` properties; confirm the model path and canonical documents before deriving.
2. Separate approved elements and approved documents from proposed drafts, assessments, and gaps. An assessment is evidence of a need, not a requirement; a gap is a need that requires an owner decision or an explicit deferral. Do not invent approved intent to fill a gap.
3. Map each candidate requirement to an approved element/document or record the missing approval/decision. Derive functional, non-functional, or constraint requirements; split compound statements; apply ISO/IEC/IEEE 29148. Do not add ArchiMate Requirements or Constraint elements solely to populate the baseline; model changes need approval.
4. Author the portable requirement contract and StrictDoc source; use a section/step handoff contract from the strategic model to the baseline. Include source traces, acceptance criteria, verification methods, status, and relations.
5. Export and audit the baseline. Run the model/docs validator when any model or document change is approved. A clean model or StrictDoc export is not approval; record unresolved scope and decisions as `unverified`.

## StrictDoc authoring

- Use Markdown or SDoc as the canonical source. StrictDoc also supports other formats; verify the format and round-trip before relying on it.
- Use an H1 document title and H2-H6 section/requirement nodes. Requirement nodes need UID and Statement; add Status, Rationale, and Relations as needed. In Markdown, the heading text supplies TITLE; do not repeat it as a metadata field unless the project grammar requires it. The exact grammar is version-specific; check `strictdoc export` before treating a source as valid.
- Keep Relations immediately after the metadata block. Parent/child relations need a Type and ID; file relations need a Type and Path. Verify the syntax with the installed StrictDoc version.
- Do not hand-edit generated HTML or commit the generated output directory. `strictdoc export .` renders the canonical source; generated files are derived outputs.
- Use `strictdoc server .` for local review at `http://127.0.0.1:5111/`.
- If the project grammar does not model acceptance criteria or verification methods, keep a companion traceability matrix or a custom grammar. Do not silently drop those fields.

## Replaceability and traceability

- StrictDoc supports multiple input/output formats and round-trip workflows, but verify the exact capability for the installed version before depending on it.
- Keep the portable contract and the StrictDoc source together; ignore the generated output directory. The HTML export is a derived view, not the baseline.
- When replacing StrictDoc or upgrading, preserve UIDs, relations, acceptance criteria, verification methods, statuses, and source traces. Re-import/export and compare counts, IDs, and traces.
- Mark any lost field or broken trace as `unverified`; do not claim full replacement from a successful export.
- If a tool change breaks the chain, stop and record the gap rather than inferring that the requirement still holds.

## Example (illustrative, not approved)

Keep the StrictDoc source limited to fields the installed grammar accepts. The companion traceability matrix carries the rest.

```markdown
# Example delivery requirements

## Daily delivery

**UID**: DELIVERY-SYS-001
**Status**: proposed
**Statement**: The system shall produce one approved edition for each scheduled day.

## Non-functional delivery

**UID**: ADIQ-NFR-001
**Status**: proposed
**Statement**: The system shall produce the edition as UTF-8 Markdown without creating new daily files.
```

| UID | Source trace | Acceptance criteria | Verification method | Status |
| --- | --- | --- | --- | --- |
| DELIVERY-SYS-001 | Approved mission/vision and strategic objective; reference the approved model document. | On a scheduled day, the pipeline outputs a single Dutch edition with a valid edition date and content. | Integration test plus scheduled-day run review. | proposed |
| ADIQ-NFR-001 | Approved mission/vision and strategic objective; reference the approved model document. | The output is valid UTF-8 Markdown, and the run does not create a new daily file. | File-format check and workspace diff after a scheduled run. | proposed |

These are illustrative. They are not approved requirements and must be reviewed and approved through the project's change-control process.

## Verification

1. Install StrictDoc 0.33.1 and create a minimal requirement source. Run `strictdoc export .`; exit 0 and the expected HTML output must exist.
2. Audit the baseline for UID uniqueness, statement atomicity, source trace, acceptance criteria, verification method, and status.
3. Run an export/import round-trip if supported; compare IDs and traces. Record any gap as `unverified`.
4. Record the result in the step ledger. A passing export is not approval; unresolved ambiguity remains `unverified`.

## Official sources

- Documentation: https://strictdoc.readthedocs.io/en/stable/
- Source code: https://github.com/strictdoc-project/strictdoc
- Package: https://pypi.org/project/strictdoc/
- Examples: https://github.com/strictdoc-project/strictdoc-examples
- Templates: https://github.com/strictdoc-project/strictdoc-templates

Use the current version and grammar from these sources when the skill is loaded; do not rely on this summary for a version-specific syntax detail.