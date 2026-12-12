# Benchmark baselines

The `configuration-audit` suite pins every task to scaffold commit
[`c7e749f93479694f5f22cd955f05847b19b83153`](https://github.com/ngoluuduythai/Warp-Factories/commit/c7e749f93479694f5f22cd955f05847b19b83153).
The branch `benchmark/configuration-audit-v1` keeps this starting snapshot
reachable independently of later changes to the production definition.

The baseline is a real published commit, not a branch name or placeholder.
Do not move or delete the baseline branch while these task pins depend on it.
To revise the benchmark dataset, publish a new baseline commit, update the task
pins in a reviewed change, and label measurements as a new dataset revision.

The snapshot contains the complete initial factory. The task pin fields were
necessarily added in the subsequent commit: the source snapshot's own task
files therefore have no starting refs. When auditing that snapshot, report what
it actually contains; the launched suite provides the immutable checkout pins.

The four tasks are read-only and measure configuration investigation. They do
not measure end-to-end implementation. No benchmark has been run merely by
committing these definitions. Model aliases and resource availability still
resolve in the Warp team at launch/apply time.
