# Section/step handoff contract

Copy this shape for one producer section/step and one consumer section/step. Keep it to one page unless the boundary genuinely needs more. Do not build a full SPEM metamodel or a new control plane.

```text
Handoff id: <stable-id>
Producer: <section/step id and name>, version
Consumer: <section/step id and name>, version
Status: draft or ready

## Producer output
- Work product: <id, type>
- Required/optional: required
- Completion criteria: <observable conditions>
- Verification method: <review/test/inspection/analysis>
- Evidence: <command/report/record>
- Run record: <link>

## Consumer input
- Work product: <same id, type>
- Required/optional: required
- Readiness criteria: <what the consumer may rely on>
- Source/trace: <producer, requirement, decision>

## Interface and dependencies
- The consumer may rely on: <ports/contracts>
- The producer must not change: <ports, status, evidence, assumptions>
- Assumptions: <...>
- Blockers: <none or exact blocker>
- Change control: <owner/approval requirement>

## Verification
- Deterministic check: <command/check>
- Separate review: <judgment review>
- Result: pass, fail, unverified, or not assessable

## Completion and replacement
- Completion: every required output meets its criteria; optional outputs are produced or explicitly waived; no orphan artifacts.
- Replacement: preserve ports/contract, run compatibility checks, re-verify; a contract change is a major change with owner approval.
```

The handoff is complete only when the producer evidence is available and the consumer can verify readiness. A generated or copied contract is not validation.