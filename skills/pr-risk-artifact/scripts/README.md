# Scripts

Run every command from the skill root. All scripts use the Python standard
library; `gh` is optional for collection and required for publishing. Exit
codes are `0` success/pass, `1` a check or freshness condition failed, and
`2` invalid input or an internal error.

## cli_safety.py

`scripts/cli_safety.py` holds the shared path, git-ref, repository, pull-request, artifact-name, URL, SHA, and timestamp validators used by the report scripts. Paths are resolved and confined to the allowed directories; refs and repository values reject option-like or malformed input.

## manifest_common.py

`scripts/manifest_common.py` holds the shared criteria normalization and UTC timestamp helper used by `pr_body.py` and `pr_artifact.py`. It is imported by both scripts and has no command-line interface.

## collect_pr_context.py

Reads git facts and, when available, `gh` PR/CI metadata into a `pr-context/1`
JSON file. Missing optional facts become `null` plus a warning; they are never
treated as zero risk.

```text
python3 scripts/collect_pr_context.py --repo owner/repo --pr 418 --out pr-context.json
python3 scripts/collect_pr_context.py --git-dir . --base origin/main --head HEAD --no-gh --out pr-context.json
```

Use `--strict` to require a `gh` PR conclusion and fail when it is missing.
Use `--no-gh` for offline collection.

## risk_model.py

Scores `risk/1` with fixed weights, caps, thresholds, and an uncertainty term
for unknown facts. The model is deterministic for a given context and `--now`.

```text
python3 scripts/risk_model.py --context pr-context.json --out risk.json --now 2026-12-30T19:46:57Z
```

## pr_body.py

Creates, reads, updates, tests, and deletes the Markdown PR Body with one
`pr-risk-json` manifest and a generated checklist.

```text
python3 scripts/pr_body.py create --risk risk.json --criteria criteria.json --out pr-body.md
python3 scripts/pr_body.py read pr-body.md --format json
python3 scripts/pr_body.py update pr-body.md --set AC-01.status=passed --evidence "test command passed" --commit <sha>
python3 scripts/pr_body.py test pr-body.md --run-checks --workdir .
python3 scripts/pr_body.py delete pr-body.md --yes
```

`test` is dry-run by default and does not execute acceptance commands. Add
`--run-checks` to run command-based checks, `--strict` to require every required
criterion to be passed or manually evidenced, and `--repair` to rewrite a
drifted checklist. Before executing checks, the tool verifies that the
working checkout's HEAD matches the body manifest. `update --set` requires evidence for `passed` and
`verified_at`/`commit` when the evidence is tied to the head.

## pr_artifact.py

Creates, reads, updates, tests, and deletes the self-contained HTML artifact.

```text
python3 scripts/pr_artifact.py create --risk risk.json --diagram diagram.json --out pr-artifact.html
python3 scripts/pr_artifact.py read pr-artifact.html --format json
python3 scripts/pr_artifact.py update pr-artifact.html --risk risk.json --diagram diagram.json
python3 scripts/pr_artifact.py test pr-artifact.html --head-sha <sha> --require-fresh
python3 scripts/pr_artifact.py delete pr-artifact.html --yes
```

The artifact embeds a `pr-artifact/1` manifest, three gauges whose `data-value`
attributes match the manifest, a diagram, factors, an acceptance summary, and a
freshness banner. Supply `--current-head-sha` to `create` or `update` to
compare against the bound revision. The banner is unknown without that
comparison. `test` exits `1` on structural drift, or on stale or unknown
freshness when `--require-fresh` or `--head-sha` is supplied.

## rebuild_pr_report.py

Orchestrates collection, risk scoring, body creation, artifact creation, and both
tests. `--check-only` runs the pipeline in temporary files and writes nothing.
Live GitHub collection provides the current revision for freshness checks.
With a saved context, pass `--current-head-sha` for the same check. The
offline rebuild can validate structure and report unknown freshness.

```text
python3 scripts/rebuild_pr_report.py --context pr-context.json --criteria criteria.json --diagram diagram.json --body pr-body.md --artifact pr-artifact.html --workdir .
python3 scripts/rebuild_pr_report.py --pr 418 --repo owner/repo --body pr-body.md --artifact pr-artifact.html --check-only
python3 scripts/rebuild_pr_report.py --context pr-context.json --criteria criteria.json --diagram diagram.json --body pr-body.md --artifact pr-artifact.html --current-head-sha <new-sha>
```

The rebuild exits `1` if the body checks fail or the artifact is stale/unknown
when a current SHA is supplied.

## publish_pr_report.py

The only GitHub-mutating script. It preflights `gh`, the `gh-pr-artifact`
extension, and the current PR head; it refuses stale artifacts unless
`--force-stale` is explicit. It requires `--confirm-publish` for a real write;
`--dry-run` prints the exact commands and changes nothing.

```text
python3 scripts/publish_pr_report.py --pr 418 --body pr-body.md --artifact pr-artifact.html --dry-run
python3 scripts/publish_pr_report.py --pr 418 --body pr-body.md --artifact pr-artifact.html --confirm-publish
```

Publishing order is the HTML artifact first, then the PR body. If the artifact
publish fails, the body is not updated. If the body update fails after the
artifact publish, the command exits `1` and reports the partial state.

## verify_pr_evidence.py

Checks the current GitHub PR body and native HTML artifact together for a supplied PR head. Run it from any checkout with authenticated GitHub CLI access.

```text
python3 scripts/verify_pr_evidence.py --repo owner/repo --pr 418 --head <full-sha>
```

It compares the live identity, exact revisions, report schemas, and acceptance evidence. It leaves the PR and reports untouched. A mismatch or incomplete read returns a failing result.

## Tests and clean-room checks

```text
python3 -B -m unittest discover -s tests -v
```

Run the suite from the skill root. For a clean-room check, copy the skill to an
empty directory with its real directory name, run the suite and the external
skill-quality-assurance checker from the copy, and compare the QA JSON for byte
identity. The checker is external and is not part of this package.
