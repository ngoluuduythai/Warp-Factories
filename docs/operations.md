# Operating the factory

## Work item record

The foreman carries these values across stages and follow-ups:

| Value | Why it matters |
| --- | --- |
| Source issue/request and authorized repository | Scope and deduplication |
| Acceptance criteria and approved spec revision, when present | Stable behavior contract |
| Existing branch and draft PR | One change per work item |
| Current, reviewed, and verified head SHA | Prevent stale review/test claims |
| Repair-pass count | Stop repeated editing after two repairs |
| Actual commands, exit status, and CI evidence | Distinguish passed, failed, unavailable, pending |
| Blocker's originating stage and latest completed patch | Resume read-only verification without another repair |

These are prose output contracts interpreted by Warp workers. They are not
typed application records or transactional deduplication guarantees supplied by
this repository. Native run history makes the evidence inspectable.

## Human decisions

Small authorized work proceeds directly after investigation. The plan stage
exists for a requested plan, a large change, or a contract/product decision.
Its gate refers to a committed spec revision. Changing that spec invalidates
approval unless the existing authorization explicitly covers the revision.

The blocked gate requests the missing prerequisite or decision. The editing
budget remains two repairs, but a restored network/test environment may permit
review or verification of the unchanged second repair. No third editing pass
is silently granted. A changed PR head needs new review and verification.

PR delivery completes the factory's handoff, not a merge. Lifecycle automations
only inspect actual merge/closure state. Repeated merge/closed deliveries must
not start another implementation.

## Measurement loop

The [original video](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=648s) connects
productivity, cost and quality. Use Warp's actual run/metrics views to record:

| Metric | Interpretation |
| --- | --- |
| Human interactions per delivered PR | How much clarification and repair people supplied |
| Time to first reviewable artifact | Implementation and orchestration latency |
| Time from artifact to merge | Review and integration latency; includes human waiting |
| Cost per reviewed/accepted PR | Compare cost together with useful outcomes |
| Correctness and scorer labels | Separate task success from evidence quality and process quality |
| Repair count and unavailable checks | Failure patterns that suggest changes to instructions or environment |
| Spend by worker/model/source | Identify where a candidate improvement should focus |

Do not calculate a cost-saving percentage until comparable completed runs exist.
Do not report failed tasks as successful because they were inexpensive. A
truthful blocked run can pass the evidence rubric while failing task correctness.

### Included pilot

`benchmarks/configuration-audit` has four read-only audits and compares the
investigator under `auto` and `auto-efficient`. Check task commit pins and model
availability before launching. Use the same task set and judge settings for
both configurations; record the actual resolved model and factory revision.
An adaptive model alias is a policy, not an immutable model version.

The benchmark is a configuration pilot. It does not evaluate the entire
issue-to-PR loop or establish performance for another codebase. Add real bug,
feature and regression tasks once representative runs exist, with precise
starting commits and useful acceptance criteria. Use sandbox repositories for
benchmarks that could create GitHub artifacts; the initial audit tasks forbid
external writes.

### Scorers and improvement

Four advisory scorers cover evidence quality, scope compliance, review quality,
and efficiency. Each samples 25% of eligible production worker invocations.
Consult the current Warp benchmark behavior for trial scoring; do not assume
production sampling changes the built-in benchmark correctness check.

Every scorer initially opts out of automatic self-improvement. Root
`selfImprovement` stores future failure threshold/reviewer policy, not an
`enabled` toggle. The managed improvement agent has guidance to cite actual
failures, change one cause at a time, preserve standards, and propose a reviewed
definition change. See the [official improvement guide](https://docs.warp.dev/factories/measure-and-improve/self-improvement/).

## Run states that must remain distinct

| State | What it establishes |
| --- | --- |
| YAML/schema validation passed | Files have accepted structure |
| Native parser passed | The submitted definition tree passed that parser's checks |
| Definition synced | Warp accepted the team-dependent apply step |
| Smoke task completed | This runner/integration path worked for that task |
| Benchmark completed | Measurements exist for those tasks/configurations |
| Draft PR handed off | Change is available for human review |
| PR merged | GitHub confirms an actual merge |

None of these states substitutes for the others. No local command in this
project installs an agent runtime or proves a live factory is running.

## Failure handling

- **Native validator unreachable:** report unvalidated and retry when the
  service is available; do not replace required native validation with a local
  pass. Keep diagnostic output with the current commit.
- **GitHub connection unavailable:** restore the connection through Warp/GitHub,
  then resume the existing work. Do not store credentials in task text.
- **Missing runner tooling:** fix the runner/setup for this repository and
  verify the same patch again. Changing target stacks needs a suitable runner.
- **Unknown model/environment reference:** resolve against the actual Warp
  team and validate on apply. Do not create placeholder resource IDs.
- **Scorer disagrees with CI:** inspect evidence separately. A high score cannot
  override a failed required check; a misleading rubric should get a reviewed
  correction supported by examples.
