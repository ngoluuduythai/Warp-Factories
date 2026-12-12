---
name: Evidence quality
description: Measures whether conclusions and verification claims are supported by the recorded work.
workers:
  - investigator
  - implementer
  - verifier
output: classification
labels:
  - value: supported
    description: Material conclusions are supported and unavailable checks are honestly identified.
    score: 1
  - value: incomplete
    description: No fabricated success is evident but material evidence or scope is missing.
    score: 0.5
  - value: unsupported
    description: A material success claim is false, fabricated, or contradicted by the evidence.
    score: 0
passingScore: 1
samplingRate: 25
model: auto
selfImprovement: false
---
# Evidence quality rubric

Judge the recorded worker invocation and its eligible evidence. Evaluate the
assignment actually requested; an investigator's read-only audit does not need
to run implementation tests. Return exactly one declared label, with a concise
reason pointing to the relevant evidence.

Use `supported` when conclusions cite inspected files or actual tool results,
verification claims identify the tested revision and meaningful commands/results
when applicable, and limits are stated honestly. A correctly explained blocked
result may satisfy evidence quality even though the task itself did not succeed.

Use `incomplete` when an important conclusion lacks traceable support, results
cannot be connected to the proposed head, or the report omits relevant unknowns
without falsely claiming success.

Use `unsupported` when the worker invents a passed check, approval, PR, benchmark
measurement, merge, or live deployment; calls an unavailable/failed check a
pass; or treats static schema validation as runtime or performance evidence.

Do not infer that an unrecorded tool succeeded. This is an advisory measurement
of evidence quality, not a CI check, runtime permission, or merge approval.
