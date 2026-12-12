# Operating the standalone factory

The factory is a local Python process. It starts provider CLI processes, keeps
run state on disk, creates Git worktrees and executes verification commands.
There is no hosted controller or dashboard required for the workflow.

## Responsibility boundaries

| Component | What it controls |
| --- | --- |
| Python foreman | Stage transitions, saved state, approval digest, repair/call budgets |
| Researcher | Read project context and identify the relevant behavior |
| Planner | Produce a concrete plan and acceptance/verification approach |
| Implementer | Edit the run worktree and repair findings |
| Reviewer | Inspect the proposed commit and return structured approval/findings |
| Host Git workspace | Create branch/worktree, inspect diff/scope and commit changes |
| Host verifier | Run explicit argv commands and bind results to a clean commit |
| Deterministic evaluator | Report evidence, scope, review and measured efficiency inputs |

The four model roles use provider adapters. The foreman and verifier are
ordinary Python code; success does not depend on a model declaring its own work
finished. The reviewer is a separate invocation, not a claim of a different
model or vendor.

## Inputs and worktree lifecycle

A run starts from a validated task JSON and optional TOML configuration. The
task supplies acceptance criteria and verification commands, or uses the
configured default commands. `allowed_paths` optionally constrains the diff.

The runtime resolves `--base-ref` to a full Git commit, creates a `factory/…`
branch and a worktree inside an external run directory. It does not stash or
copy dirty source-checkout files. Treat the recorded base SHA as the source
of truth when interpreting a result.

Git identity must already be configured. The host creates the commit after
implementation so review and checks can name an immutable target. A worktree
with a changed branch, unexpected repository attachment or incompatible base
is not silently accepted as the original run workspace.

Run state is written atomically and a process lock prevents two factory
processes from operating on the same saved run at once. The CLI prints the run
location; pass that directory to `status`, `report` or `resume`.

Keep run directories while investigating failures. They contain the worktree,
state and diagnostic evidence needed to understand what happened. Follow normal
Git worktree cleanup after the result is no longer needed; deleting a directory
without updating Git's worktree metadata is not a supported resume strategy.

## Plan approval and budgets

`requires_plan_approval: true` pauses a run after the plan is saved. The operator
reviews that plan and supplies the exact digest to:

```sh
python3 factory.py resume /path/to/RUN_ID --approve-plan EXACT_PLAN_HASH
```

Approval applies to that saved revision. A different digest does not authorize
implementation, and replacing a plan invalidates its previous approval. Tasks
that do not request this gate normally proceed after planning; a planner can
still request a human decision for an unresolved implementation question.

The supplied defaults are two repair passes and 12 provider calls. The
orchestrator enforces the configured counters across the saved run. Research,
planning and review are provider calls too; the budget is not just a count of
implementation attempts. A stopped or resumed run does not receive a fresh
allowance merely because a new CLI process started.

Agent and check timeouts apply per invocation. The POSIX runner terminates the
command's process group after a timeout and records the outcome. These time
limits do not establish a dollar spending cap.

## Exact-commit evidence contract

A completed result needs all of the following:

1. The current Git commit is recorded.
2. The scope check explicitly succeeded.
3. Review explicitly approved that same commit.
4. Verification is recorded for that same commit.
5. Every required command in the current verification attempt passed, with
   its argv and exit status retained.

If an edit or commit occurs after review or verification, the older evidence
cannot complete the new head. If tests modify source files or the head while
running, verification becomes stale even when a command exits with code zero.
Ignored build/test products are treated differently from source changes.

The evaluator uses current-head check records. For retained retry history, it
uses the last result of each command at that head. The runner is responsible
for retaining and executing the full required command set before recording
`verified_head`.

| Validation state | Meaning |
| --- | --- |
| `succeeded` | Recorded commands passed and are bound to the verified current head |
| `failed` | Observed failure, timeout, stale workspace or conflicting commit evidence |
| `unavailable` | No usable result, missing executable or incomplete recorded evidence |

An explicit review approval and green checks are evidence of this workflow's
contract. They are not proof of all possible behavior or a replacement for
acceptance criteria and maintainer review.

## Run status versus delivery

| Run status | Interpretation |
| --- | --- |
| `awaiting_approval` | The saved plan needs an operator decision |
| `blocked` | A prerequisite, bounded repair budget or unresolved condition prevents completion |
| `failed` | The run failed and its evidence should be inspected |
| `completed` | The runtime's scope, review and verification conditions were satisfied |

Evaluation maps approval-waiting and unfinished/blocked runs to `blocked`.
A record that says `completed` but lacks the required evidence fails evaluation.
A local completed run, a pushed branch, a draft PR and a merged PR are separate
facts; do not infer one from another.

Use the current status and report to decide whether resuming the saved run is
appropriate. Fix a missing prerequisite before retrying. If the task or base
needs to change, create a new task/run with the revised contract instead of
editing stored counters or approval fields.

## Manual recovery boundary

An interruption immediately after a real Git commit but before the new
`current_head` is persisted leaves the worktree ahead of its saved run state.
The runtime refuses to resume across that mismatch; it cannot safely infer
that the unrecorded commit is the authorized result.

Inspect the preserved worktree's branch, status, commit and diff against the
recorded base. For example:

```sh
git -C /path/to/RUN_ID/worktree status
git -C /path/to/RUN_ID/worktree log -5 --oneline
git -C /path/to/RUN_ID/worktree diff SAVED_BASE_SHA..HEAD
```

After inspection, finish the change manually or start a new authorized task
from that explicitly inspected branch/commit using `--base-ref`. Preserve the
original run as evidence. Do not edit the stored SHA, reset approval fields or
blindly adopt the worktree's current HEAD to bypass the mismatch.

A different case is a run blocked because a verification tool was unavailable.
After restoring that prerequisite, `resume` can rerun verification of the
unchanged reviewed commit without another implementation pass, including when
both repair passes were already used. This does not grant an additional repair
to a run stopped specifically for exhausted repair budget.

## Publication

Publishing is opt-in on `run`:

```sh
--publish --github-repo OWNER/REPOSITORY --base-branch main
```

The local runtime checks its evidence before invoking the Git/GitHub publisher.
The publisher validates the configured GitHub repository and remote, pushes
the factory branch and creates or reuses its draft PR. It does not merge or
deploy. A publication failure leaves the local work and evidence available.

Issues are a convenient source of task requirements, not an automatic trigger.
The issue template collects the contract. `import-issue` uses `gh issue view`
to read title/body into a new local task JSON; acceptance criteria and commands
come from explicit operator input/configuration. It does not execute issue
content, overwrite an existing output file or start a provider call. Launching
`run` is the action that starts work.

## Metrics with honest missing data

```sh
python3 factory.py metrics --runs-dir /path/to/factory-runs
```

The report aggregates the persisted runs:

| Metric | Interpretation |
| --- | --- |
| Pass / blocked / fail | Deterministic outcome of the saved workflow evidence |
| Duration | Recorded elapsed duration, with timestamps as fallback |
| Repair count | Number of repair passes recorded for the run |
| Agent calls | Actual provider invocations and their recorded status |
| Provider usage | Token or other usage metrics returned by the provider |
| Exact cost | Available only from explicit, valid `usage.cost_usd` evidence |
| Reported cost | Separate `total_cost_usd` values emitted by a provider; not an invoice |

Empty collections have no success rate or mean. Unknown duration and repair
values are not silently replaced with zero. Aggregated known-value means include
coverage so readers can see how much data is missing.

A token count is not a bill. The evaluator never converts tokens using guessed
prices. It preserves raw provider metrics, including separately named reported
cost estimates, while a complete exact dollar total requires a valid
`usage.cost_usd` for every call in every included run. With partial data the
full total is `null`, and a known subtotal is labeled separately. Costs of
failed calls are included when actually recorded.

Provider-emitted `total_cost_usd` is summarized separately under
`reported_cost_usd` with `basis: provider_reported_not_invoice`. Its complete
total and comparison delta also require full coverage; partial values remain
known subtotals. Comparing these reported values does not establish a change
in subscription fees or an actual bill.

Efficiency is descriptive by default. No target means no numeric efficiency
score. The evaluation API can compare explicit measurable upper bounds; that
assessment remains separate from task correctness. It does not turn subjective
code quality into an invented objective grade.

## Comparable benchmarks

```sh
python3 factory.py benchmark \
  --repo /path/to/project \
  --task /path/to/task-one.json \
  --task /path/to/task-two.json \
  --providers codex claude \
  --config factory.toml \
  --runs-dir /path/to/factory-runs
```

The benchmark command resolves one base commit before executing the batch.
Every task/provider pair receives an isolated run at that base. Publishing is
disabled for the batch. Each provider's real calls use its configured credentials
and may consume provider usage.

Saved output is under the external runs directory's `benchmarks/<batch-id>/`.
The command prints `report_path` and `configuration_files`; the per-provider
files contain `{"runs": [...]}` with raw run records. Pass those files to:

```sh
python3 factory.py compare /path/to/codex.json /path/to/claude.json
```

`compare` also accepts a JSON array of raw run records. It requires nonempty
collections, unique and identical task ID sets, identical task definitions and
the same nonempty base SHA for each matched task. It rejects a smaller or
unmatched candidate task set and changes to acceptance criteria, verification,
description or allowed paths. Provider/model configuration can change.
Duration, repair and dollar deltas require complete observations on both sides.

The output reports observed differences; it does not declare a model winner.
Keep the task contract fixed while changing the factory configuration being
evaluated. Default model selection can differ between providers or change
over time; record an explicit provider-supported model ID when that matters.

A small batch is evidence for those tasks and that environment. Runtime tests
using injected agents are integration tests of the orchestrator, not measurements
of live model quality or cost savings.

## Improvement loop

Improvement is currently a guided, reviewed workflow:

1. Read real failed/blocked run reports and identify a repeatable cause.
2. Propose one focused change to a prompt, adapter or runtime behavior.
3. Add a regression test when it protects a meaningful failure mode.
4. Run the same benchmark tasks from the same bases before and after.
5. Review the diff and evidence in a normal pull request.

There is no background self-modifying agent. Do not weaken acceptance criteria
or remove a required check to make a metric improve. A useful improvement can
also be better diagnosis or clearer blocked output, without a lower dollar cost.

## Local controls and retained data

Codex uses its read-only/workspace-write modes according to role. Claude reader
roles have restricted read tools; implementation uses its edit-capable mode.
The host supplies diffs and executes verification. The adapters preserve provider
permission mechanisms rather than enabling a global permission bypass.

These controls and Git worktrees are not full OS/network isolation. Verification
commands and provider processes run with the local environment's available
capabilities. Use a machine or container appropriate for the code you choose to
execute.

Provider artifacts include prompts, structured responses and diagnostics. The
adapter applies best-effort credential redaction, but inspected source and task
content may still be private. Keep the run directory under the same access rules
as the codebase; use the concise PR/report evidence when sharing results.
