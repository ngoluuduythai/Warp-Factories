## Problem

Describe the concrete problem and link the source task or issue.

## Change and resulting behavior

Explain how the change satisfies the acceptance criteria.

## Verification and review

| Evidence | Result |
| --- | --- |
| Current commit SHA | |
| Reviewed commit SHA and verdict | |
| Verified commit SHA | |
| Task verification commands and exit status | |
| Scope check and changed paths | |

Record actual commands and outcomes. Failed, timed-out, stale and unavailable
checks are distinct from passing. Review and verification must refer to the
current commit after the final repair.

For changes to this factory, run `make test` (or
`PYTHONPATH=src python3 -m unittest discover -s tests -v`) and check
`python3 factory.py --help`. Injected-agent tests verify the runtime; state
separately whether a live authenticated provider run was performed.

## Run details

If factory-produced, include the task/run ID, provider and explicit model when
known, repair count, and agent-call count. Report dollar cost only when supported
by recorded usage; mark missing costs unknown. Link concise evidence rather than
copying private prompts or full logs.

## Remaining decisions or limitations

State any unresolved finding, missing prerequisite or maintainer decision.
