# PR Review Contract and Artifact Publication

Publish a reusable artifact named "PR Review Dashboard" to the PR's Artifacts tab after CI passes and before merge. The artifact gives reviewers visual evidence, risk information, issue relationships, and a concise tour of the actual change.

**When to publish:** After all required checks are terminal SUCCESS and before merge. Publish only after the final head SHA is verified — force-pushing after publication orphans the artifact because artifacts are associated with a head commit; squash merge removes it.

**Commands:**
- `gh pr-artifact publish <PR> <file> --name "PR Review Dashboard"` — create or update by name
- `gh pr-artifact list <PR>` — list artifacts attached to the PR
- `gh pr-artifact view <PR> <artifact-number> --json body` — read back and verify head SHA association
- `gh api "repos/OWNER/REPO/pulls/<PR>/artifacts"` — API check

**Contents:**
- Plain-language change summary (what changed, why, who is affected)
- Risk indicators with labels and rationale (likelihood, impact, classification, concrete damage)
- Possible damage and mitigation
- Residual risk and uncertainty
- Before/after diagram or decision path (Mermaid for validation logic, component diagrams for architecture)
- Code tour linking to important files
- Issue hierarchy and dependency relationships
- Closing references
- Test and CI evidence
- Unresolved review questions or limitations
- PR number, base SHA, head SHA, generation time

**Verification:** Read the artifact back from GitHub and verify its content and head SHA association. If publication is unavailable (public preview, permission, or feature flag), report the exact reason and provide a Markdown fallback; leave artifact publication unverified.

## Risk contract validation

The PR body must include a structured risk contract with sections: Risk classification, Likelihood, Impact severity, Concrete potential damage, Mitigations, Residual risk and uncertainty, Confidence and evidence, Related issues and closing references, Validation results, Applicable visual evidence.

**Validation rules:**
- All sections must be present with non-placeholder content
- Risk scales must be Low/Medium/High
- Risk classification must be consistent with likelihood × impact (High+High=High, Low+Low=Low, mixed=Medium)
- Free-form sections (Mitigations, Validation results, Applicable visual evidence) must contain content beneath the heading, not just the heading
- Strip bold markdown markers (`**`) from extracted field values before validation
- Add `re.DOTALL` to placeholder regexes so `.*` matches newlines in multi-line HTML comments

## CI behavior after body edits

A `pull_request.edited` event re-triggers validation. Checking the artifact checkbox after publication triggers re-validation; if a body edit does not trigger CI, push a new commit to force a fresh run.

## PR review contract ownership

- Artifact publication responsibility: PR author
- CI validation responsibility: repository maintainer
- Do not conflate the two roles

## Load this reference when:
- Publishing or updating a PR Review Dashboard artifact
- Validating or writing a PR body risk contract
- Debugging CodeQL findings on validation regexes
- Investigating why a PR body edit did not trigger CI re-validation
- Determining who is responsible for artifact publication vs CI validation