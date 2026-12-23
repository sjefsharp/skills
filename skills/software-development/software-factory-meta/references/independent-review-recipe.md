# Independent review recipe — Codex CLI read-only fact-check

Use when a separate review is required but direct repository access (`gh`, git push, GitHub API) is unreachable or guarded, and the review target is a bounded artifact that can be read directly. The reviewer must be independent of the worker/producer; same-model self-review is not independent.

## When to apply

- Independent review of a research artifact, decision record, contract draft, or verification record where `gh`/GitHub is unreachable or push/PR actions are guarded.
- Review coverage items are bounded (for example, H–L) and items already verified (A–G) are not re-litigated.

## Steps

1. Identify the artifact path and the exact review coverage items to verify.
2. Supply the exact evidence inline in the Codex prompt: file:line references, command outputs, SHA/tag pins, issue edges, and the supplied data you are verifying against. Do not require the reviewer to re-run commands or inspect files outside the read-only scope.
3. Run `codex exec --sandbox read-only --ephemeral --skip-git-repo-check --color never -c model_reasoning_effort=medium -o /tmp/review-<name>.md "<prompt>"`. Read-only sandbox; no repository modifications, no installs, no upstream contact.
4. Require per-item verdicts: VERIFIED / PARTIAL / UNVERIFIED, each with exact file:line or command output. If a claim is not shown, mark UNVERIFIED; do not infer from absence of error.
5. Require an overall verdict: PASS or PARTIAL / RESIDUAL UNVERIFIED for the coverage set.
6. Treat tool failures (timeouts, empty output, network errors) as tool failures, not findings; record them and rerun with a narrower fact-check prompt.
7. Accept the artifact only after the review coverage gap is closed or explicitly recorded as residual; do not close the underlying issue on static analysis alone if required evidence remains blocked.

## Pitfalls

- Do not let the reviewer inspect files outside the permitted scope; if it reports it cannot verify, mark UNVERIFIED rather than substituting assumptions.
- A codex `READY` smoke test does not verify review coverage; it only confirms the CLI works.
- Do not count a tool timeout or network failure as a review finding; record it and rerun narrowly.
- Do not embed the SHA of the commit that adds a revision inside that revision; record the SHA in a separate closure receipt after the commit.
