# Section/step handoff contracts

## Purpose

A handoff contract makes the boundary between a producing section/step and a consuming section/step explicit. It is the SPEM 2.0 Process Component idea applied operationally: the producer defines output ports, the consumer declares matching input ports, and the next step cannot start without a verifiable handoff.

This is not a full SPEM metamodel, a process repository, or a new control plane. Use one page per real boundary; do not create a contract for every trivial internal action.

## Standards mapping

- **SPEM 2.0 §6.3.6 / §14.7 (Process Component):** a Process Component contains exactly one Process and defines Work Product Ports for required/optional inputs and outputs; it is a black box, replaceable, and reusable. A Process Component Use represents the component application inside another process. The handoff contract is the practical port/checklist for that boundary.
- **ISO/IEC/IEEE 24774:2021:** a process description requires name, purpose, and outcomes; activities, tasks, inputs, outputs, controls, and constraints are optional unless your contract makes them required. A handoff contract should therefore name the producer, consumer, purpose, and outcomes, and make ports/evidence explicit.
- **ISO/IEC/IEEE 15289:2019:** documentation is planned and managed by generic information-item/document types. The handoff contract is a working record, not a substitute for the canonical model, decision record, or run record where those exist.

## Minimum contract

1. **Identity:** handoff id, producer section/step id/name/version, consumer section/step id/name/version, status (`draft` or `ready`).
2. **Producer output:** work-product id/type, required/optional, completion criteria, verification method, evidence, and run-record link.
3. **Consumer input:** the same work-product id/type, required/optional, readiness criteria the consumer may rely on, and source/trace.
4. **Interface/dependencies:** what the consumer may rely on, what the producer must not change, assumptions, exact blockers, and change-control/approval requirements.
5. **Verification:** deterministic checks plus a separate review where judgment is needed; result is exactly `pass`, `fail`, `unverified`, or `not assessable`. Never infer `pass` from the absence of an error.
6. **Completion:** every required output meets its criteria; optional outputs are produced or explicitly waived; no orphan artifacts; handoff evidence is linked.
7. **Replacement:** preserve ports/contract, run compatibility checks, and re-verify. Changing a port, required/optional status, completion criterion, or evidence rule is a contract change and a major change with owner approval.
8. **Run record:** links producer, consumer, handoff, checks, decisions, and any approval/change-control entry.

## Rules

- Do not start the next section/step without a valid handoff contract. If it is missing or incomplete, the next step is `not started` or `blocked`; do not guess readiness.
- The consumer must read the handoff and verify readiness. A successful producer command or a green build is not proof that the consumer's readiness criteria are met.
- Required ports must have readiness and completion evidence. Optional ports must be produced or explicitly waived with a reason.
- Preserve the contract when replacing a component, tool, or internal process. Re-run verification; do not assume old evidence transfers.
- Reuse existing artifacts and fields. Do not create a second control plane or copy process definitions into every handoff.
- Use a Process Component Use to reference the producer/consumer in a larger process when that improves clarity; avoid duplicating the same process definition in several places.
- Keep public content and internal audit separate where the charter requires it.

## Worked example

| Field | Commit -> PR |
|---|---|
| Producer | Commit step in `commit-and-pull-request` |
| Consumer | PR creation step in `commit-and-pull-request` |
| Producer output | Commit object and expected tree; required, commit hash and clean intended scope |
| Consumer input | Pushed branch, PR body/template, issue references, required checks; required, readiness: pushed branch and body/template present |
| Verification | `git status`, commitlint/hygiene, commit hash/tree check; separate review for scope/secrets |
| Completion | Commit exists, commitlint/hygiene pass, no secrets/incomplete work, no unrelated files |
| Replacement | Preserve commit message policy and ports; a different commit workflow must pass compatibility checks and re-verify |

A second example is PR -> merge: producer output is PR state, checks, review threads, mergeability, and linked issue/project state; consumer input is merge readiness (required checks green, threads resolved, auto-merge enabled or immediate green, no bypass). The merge consumer must verify `MERGED` and `mergedAt`, linked-issue closure/project Status, local sync, and branch cleanup before reporting completion.

## Verification

- Open the contract and check every required field: ids, producer/consumer, ports, required/optional, readiness/completion, evidence, dependencies, replacement, and run record.
- If any required port lacks readiness/completion/evidence, mark the handoff `unverified` and fix it before the next step starts.
- Run the producer's deterministic checks and a separate review. A generated handoff or successful command is not validation.
- Test the negative path: remove a required port or evidence; the next step must not start or must be marked `blocked`/`unverified`.
- Reconcile the step ledger: every step entry should have a handoff id, status, and evidence before the next step starts.

## Pitfalls

- Starting the next section/step before the handoff is ready or verifiable.
- Treating file existence, a green build, or a copied contract as validation.
- Creating a contract for every trivial internal action instead of real boundaries.
- Changing a port or completion criterion without owner approval and re-verification.
- Letting the handoff contract become a second control plane or duplicate source of truth.
- Assuming a producer's green check satisfies the consumer's readiness criteria.
- Recording only the handoff id/status without evidence, decisions, or blockers.