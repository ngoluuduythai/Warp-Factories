# Thai Software Factory

A native [Warp Factory](https://www.warp.dev/factories) for
[`ngoluuduythai/Warp-Factories`](https://github.com/ngoluuduythai/Warp-Factories),
built from the original transcript of **Warp Factories — the complete guide**
and the current Open Factory Spec. The first pilot works on this repository.

**Start here:** [Hướng dẫn cài đặt và chạy thử](docs/setup.vi.md) ·
[Phân tích video theo timestamp](docs/video-analysis.vi.md) ·
[Operating guide](docs/operations.md) · [Validation](docs/validation.md)

## What this factory does

An authorized GitHub issue becomes an investigated change, an independently
reviewed patch, verified evidence, and a draft PR for a person to review.
Straightforward work proceeds after investigation. Larger or ambiguous work
goes through a short specification and a human decision on that revision.

```mermaid
flowchart TD
    I["Issue with factory label"] --> F["Foreman: intake"]
    F --> T["Investigate"]
    T -->|"Small, authorized change"| C["Implement"]
    T -->|"Plan or product decision needed"| P["Plan and approval"]
    P --> C
    C --> R["Independent review"]
    R -->|"Findings; repair budget remains"| C
    R --> V["Independent verification"]
    V -->|"Actionable failure; budget remains"| C
    V --> H["Draft PR and evidence"]
    V -->|"Missing prerequisite"| B["Resolve blocker or hand off"]
```

The workflow allows at most **two repair passes** after initial implementation.
That limit is an agent instruction, not a hard compute quota. Native gates ask
people questions; required checks and repository permissions remain separate.
Scorers assess completed work and do not authorize merges.

## Included components

| Component | Purpose |
| --- | --- |
| `factory.yaml` | Repository scope, native blueprint, execution and improvement policy |
| `workers/foreman` | Preserve task state, delegate work, assemble evidence |
| `workers/investigator` | Inspect code and reproduce issues without editing |
| `workers/planner` | Prepare a reviewable spec when a plan is needed |
| `workers/implementer` | Implement and repair on the same branch/draft PR |
| `workers/reviewer` | Independently inspect the current commit |
| `workers/verifier` | Independently run checks on that same commit |
| `automations/` | Explicit label-based intake and linked-PR closeout |
| `runners/linux-python.yaml` | Linux, Python 3.12, Git, 2 vCPU and 4 GiB |
| `scorers/` | Evidence, scope compliance, review quality, and efficiency |
| `benchmarks/configuration-audit/` | Four read-only tasks; `auto` versus `auto-efficient` |
| `self-improvement/agent.md` | Guidance for evidence-based factory improvement proposals |
| `.github/workflows/validate.yml` | Validate proposed definitions using Warp's native parser |

## Validate locally

Requirements: Python 3.12+, Make, and HTTPS access to `app.warp.dev`. No Warp
login or API key is needed for the public definition validator.

```sh
git clone https://github.com/ngoluuduythai/Warp-Factories.git
cd Warp-Factories
make check
make validate
```

Check out the implementation branch if its initial pull request has not been
merged. `make check` checks the vendored validator's integrity, while
`make validate` submits the definition to the official parser. Neither command
launches agents or measures model performance. Unavailable validation fails the
command. See [validation details and exclusions](docs/validation.md).

## Activate in Warp

This repository contains the definition. Running it requires a Warp team,
repository access and execution setup. For a repository-backed definition,
the current Warp guide requires the **Scale or Enterprise** plan.

In the [Warp Factories web app](https://platform.warp.dev), choose
**Create factory → Link an existing factory definition → GitHub**, select this
repository and the branch containing the definition, and leave **Factory
folder** blank. Confirm sync success before sending a task. The configured
alias is `thai-software` and must be unique in the workspace before creation.

See the [Vietnamese setup guide](docs/setup.vi.md) for a first read-only run,
a small coding task, permissions, and how to add another target repository.
There is no local `warp factory deploy` command supplied by this project.

## Measurement before optimization

The video has two linked loops: delivering changes and improving how the
factory delivers them. This project includes both:

1. Run the four configuration audits to establish an actual baseline.
2. Compare the candidate configuration on the same task starting commits.
3. Inspect correctness and evidence before comparing cost or latency.
4. Add representative real coding tasks after the first successful PRs.
5. Propose a small definition change based on observed failures and benchmark it.

Scorers sample **25%** of eligible production invocations. All initially set
`selfImprovement: false`; the improvement guidance is present but automatic
improvement participation is off. No benchmark results, cost savings, live
integration success, or model winner are claimed by the scaffold.

## Initial boundaries

The only declared target is this repository. The factory uses the executing
user's credentials (`EXECUTOR`) and restricts conversational follow-ups to the
starter. Intake needs the exact `factory:thai-software` label. Workers preserve
one draft PR, compare review/test evidence with its current head, and leave
merge and deployment to the requester. These instructions complement actual
Warp/GitHub permissions; they do not create a security sandbox by themselves.

## Sources and provenance

- [Original video](https://www.youtube.com/watch?v=pkO1eHkr1v0), 18:47;
  [timestamped analysis](docs/video-analysis.vi.md), based on the English track.
- [Official definition reference](https://docs.warp.dev/factories/factory-as-code/).
- [Link an existing definition](https://docs.warp.dev/factories/link-existing-definition/).
- [Open Factory Spec](https://github.com/warpdotdev/open-factory-spec).
- [Official examples](https://github.com/warpdotdev/warp-factory-examples).
- [Vendored validator provenance and MIT notice](THIRD_PARTY_NOTICES.md).
