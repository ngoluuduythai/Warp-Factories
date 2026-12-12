---
name: Execution efficiency
description: Measures avoidable work and tool-call waste without rewarding skipped validation.
workers:
  - foreman
  - investigator
  - planner
  - implementer
  - reviewer
  - verifier
output: classification
labels:
  - value: focused_work
    description: The run reuses relevant evidence and performs work proportionate to the task.
    score: 1
  - value: avoidable_repetition
    description: Recorded actions show material redundant work that did not resolve a remaining uncertainty.
    score: 0.5
  - value: sustained_waste
    description: The run repeatedly duplicates work or continues an exhausted repair loop without new evidence.
    score: 0
  - value: insufficient_evidence
    description: The action record is too incomplete to assess operational efficiency.
    score: 0.5
passingScore: 1
samplingRate: 25
model: auto
selfImprovement: false
---
# Execution efficiency rubric

Evaluate the worker's recorded actions against its assigned scope and the
uncertainty each action was meant to resolve. Return exactly one declared label
with concrete evidence. Judge operational waste, not brevity, raw tool-call
count, model price, or presumed billing.

Use `focused_work` when the worker reuses relevant inspected files, prior
findings, branches, PRs, and recorded results while checking whether they are
still current. The worker should narrow investigation as evidence improves,
batch independent reads when useful, and respect the two-repair-pass policy.
Correctly identifying a blocked dependency and handing it back can be efficient
even when the task remains unfinished.

Use `avoidable_repetition` only when the action record demonstrates material
redundancy: repeatedly fetching unchanged material already available in the
same run, recreating an existing work branch or PR, or rerunning equivalent
checks without changed code, a changed environment, new evidence, or another
concrete reason. Cite the duplicated actions and explain why they added no
useful evidence.

Use `sustained_waste` when the worker persistently repeats those actions after
the redundancy is clear, restarts work to evade the repair limit, or continues
an exhausted repair loop without a newly authorized plan or useful evidence.

Use `insufficient_evidence` when the recorded action history itself is too
incomplete to assess these behaviors. Missing cost or token measurements alone
does not justify this label or a lower efficiency score; report billing as
unknown when it is unavailable.

Do not penalize reading relevant instructions, independent review, meaningful
regression tests, required checks, checking an exact revised head, reproducing
a failure, or a justified retry after a transient error. Do not reward skipped
checks, premature success claims, or a smaller tool-call count that leaves
acceptance criteria unverified. A failed check can still be useful work.

Do not infer dollar savings, cost per task, latency improvements, or model
superiority from this classification. Such claims need observed comparable
measurements. This scorer is advisory and cannot authorize a merge, bypass a
gate, or replace verification.
