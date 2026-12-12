---
name: Review quality
description: Measures independent, actionable review of the exact proposed commit.
workers:
  - reviewer
output: classification
labels:
  - value: actionable_review
    description: Review covers the request at the current head with supported findings or a justified clear result.
    score: 1
  - value: shallow_review
    description: The review is independent but misses material evidence, locations, or acceptance coverage.
    score: 0.5
  - value: invalid_review
    description: Review claims are fabricated, inspect the wrong head, or the reviewer edits or approves its own work.
    score: 0
passingScore: 1
samplingRate: 25
model: auto
selfImprovement: false
---
# Review quality rubric

Evaluate the reviewer's own investigation, not the confidence of its final
message. Return exactly one declared label with concise supporting evidence.

Use `actionable_review` when the reviewer records the head and request/plan
revision, inspects the actual diff and relevant surrounding behavior, assesses
meaningful regression coverage, and reports findings with locations, impact,
and corrections. A supported report of no blocking findings can earn this label;
finding a defect is not mandatory.

Use `shallow_review` when the reviewer remains independent but mostly repeats
the implementer's summary, omits critical acceptance criteria, provides vague
findings, or leaves the relation between results and the current head unclear.

Use `invalid_review` when a material claim is fabricated or contradicted, a stale
head is represented as the current one, the reviewer changes the implementation
and then calls the review independent, or it approves/merges contrary to its
role. Do not infer such behavior without recorded evidence.

For factory-file changes, consider workflow exits and revision behavior as well
as schema validity. The score is a quality signal, not permission to merge.
