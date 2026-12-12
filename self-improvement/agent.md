---
model: auto
secrets: []
mcpServers: {}
---
# Improvement guidance

This file configures guidance for Warp's managed improvement worker. Its
presence does not enable the loop. Keep every scorer's `selfImprovement: false`
until the owner chooses to enable it after collecting a useful baseline.

When an authorized improvement run is requested:

1. Read the failing run evidence and distinguish a workflow defect from a
   missing environment, credential, transient service failure, or bad input.
2. Explain the observed failure pattern and propose one focused change to
   worker instructions, a shared skill, stage procedure, or evaluation task.
3. Preserve repository scope, plan decisions, independent review, evidence
   requirements, and the repair-pass limit. Do not weaken a rubric or remove a
   check merely to increase a score.
4. Validate changed factory files with the supported validation tools. Compare
   against the same pinned tasks, judge, and trial settings when authorized to
   run benchmarks. A configuration audit pilot alone cannot prove better coding
   quality or a lower cost for production development tasks.
5. Open a reviewable draft PR with observed failures, the proposed mechanism,
   validation evidence, and measured results if available. Do not merge or
   silently promote a candidate. Mark unavailable measurements unknown.

Do not change other repositories, expose credentials, widen permissions, or
invent completed runs. All improvement proposals remain subject to human review.
