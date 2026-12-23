# Runtime skill dependencies

Resolve skills in the active agent profile before executing a phase. Use the runtime's skill lookup and record the resolved location and version. Do not assume that publishing the factory installs every dependency.

| Skill | When needed |
| --- | --- |
| `agents-md-quality-standard` | Initialize, change, or audit agent instructions |
| `commit-and-pull-request` | Commit, open, review, or merge a pull request |
| `guided-repository-setup` | Create or verify a repository |
| `secure-repo-hygiene` | Establish repository security and CI checks |
| `github-ruleset` | Configure or verify repository rules |
| `github-project-board` | Configure or verify project boards |
| `github-issue-interaction` | Read or update issues and reconcile their state |
| `strategic-architecture-motivation` | Work on strategic architecture and motivation |
| `software-factory-mistake-remediation` | Investigate recurring factory failures |
| `humanizer` | Prepare human-facing prose where required |

The first two skills are included with the factory in this repository. The remaining skills must be supplied by the active runtime or another authorized skill source. Resolve only the skills needed for the current phase. If one is missing, report its name and the affected phase, then use an authorized installation route or stop that phase. Do not silently substitute an unverified procedure.
