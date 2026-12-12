# Thai Software Factory

A **standalone Python CLI** that turns a task into a Git branch with implementation,
review and test evidence. It runs on your machine, calls **Codex CLI or Claude
Code**, and stores a durable record of each run. It uses only Python's standard
library at runtime.

The workflow is inspired by [Warp Factories — the complete guide](https://www.youtube.com/watch?v=pkO1eHkr1v0).
**Warp is the source of the workflow idea, not the execution platform.** There
are no Warp APIs, native factory definitions, hosted services or paid Warp
plans involved.

**Start here:** [Hướng dẫn tiếng Việt](docs/setup.vi.md) ·
[Operations](docs/operations.md) · [Video analysis with timestamps](docs/video-analysis.vi.md)

## How it works

The foreman, state machine, budgets, commits, verification and evaluation run
in Python. Four model roles handle **research, planning, implementation and
review**. Review and verification must refer to the exact same commit as the
final result.

```mermaid
flowchart TD
    T["Task JSON"] --> F["Python foreman"]
    F --> P["Research and plan"]
    P --> G{"Plan approval requested?"}
    G -->|"Yes"| A["Pause with plan digest"]
    A -->|"Approve that digest"| I["Implement in Git worktree"]
    G -->|"No"| I
    I --> C["Host commits changes"]
    C --> V["Review and checks at that commit"]
    V -->|"Pass"| H["Local result or optional draft PR"]
    V -->|"Repair budget remains"| I
    V -->|"Blocked or budget exhausted"| B["Persist evidence and stop"]
```

Each run uses a separate branch and worktree outside the source checkout.
The starting point is a committed Git revision; uncommitted edits in the
source checkout are preserved and are not copied into the run.

Defaults are enforced by the runtime: **two repair passes**, **12 agent calls**,
**900 seconds per agent call**, and **300 seconds per verification command**.
The limits are configurable in [factory.toml](factory.toml). A changed commit
invalidates earlier review and verification evidence.

## Requirements

- Python **3.11+**, Git, and **macOS or Linux**.
- An installed and authenticated **Codex CLI** or **Claude Code**.
- The target project's normal toolchain and dependencies.
- Git author/committer identity configured for local commits.
- GitHub CLI (`gh`) and suitable repository access only when using `--publish`.

The Python package has no runtime dependencies. Provider CLIs are separate
programs and use their own authentication and billing arrangements. The Claude
adapter uses the documented headless flags for **Claude Code 2.1.259+**.

## Quick start

While [PR #1](https://github.com/ngoluuduythai/Warp-Factories/pull/1) is open,
clone its implementation branch; `main` contains only the initial bootstrap.
After that PR is merged, the default branch can be used instead.

```sh
git clone --branch factory/native-blueprint https://github.com/ngoluuduythai/Warp-Factories.git
cd Warp-Factories
python3 factory.py --help
python3 factory.py doctor --provider codex
make test
```

`doctor` inspects local prerequisites; it does not prove that authentication,
model access or a paid provider call will succeed. `make test` uses deterministic
injected agents and temporary real Git repositories, without a paid model call.
Without Make, use:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

### Try the included coding task

Create a new disposable Git repository with a real whitespace regression:

```sh
python3 scripts/create_demo.py ../factory-demo
python3 factory.py run \
  --repo ../factory-demo \
  --task examples/tasks/normalize-whitespace.json \
  --config factory.toml \
  --runs-dir ../factory-runs \
  --provider codex
```

The setup script creates local files and a fixture commit without contacting a
provider. The `run` command makes real model calls through the authenticated
provider CLI. The seeded project has one intentionally failing regression test;
the factory must fix the code, obtain review and pass its checks. Choose a fresh
demo directory; the setup script refuses to overwrite an existing one.

### Define a task for your own project

Save this as `task.json` outside the target checkout. This example adds a small
utility to an existing Python project; adjust its paths and verification command
to that project's actual layout.

```json
{
  "id": "normalize-display-name",
  "title": "Normalize whitespace in display names",
  "description": "Add normalize_display_name(value: str) -> str in name_utils.py and focused unittest coverage in tests/test_name_utils.py.",
  "acceptance_criteria": [
    "Remove leading and trailing whitespace.",
    "Collapse consecutive spaces, tabs and newlines into one space.",
    "Return an empty string for empty or whitespace-only input.",
    "Preserve the letter case and non-whitespace characters.",
    "Add tests covering these behaviors using Python's standard library."
  ],
  "verification": [
    ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"]
  ],
  "allowed_paths": ["name_utils.py", "tests/test_name_utils.py"],
  "requires_plan_approval": false
}
```

### Run it

From the factory checkout:

```sh
python3 factory.py run \
  --repo /absolute/path/to/your-python-project \
  --task /absolute/path/to/task.json \
  --config factory.toml \
  --runs-dir /absolute/path/to/factory-runs \
  --provider codex
```

Use `--provider claude` to select Claude Code. Add `--model MODEL_ID` only when
you want to choose a model supported by that CLI. The run directory must be
outside the source repository. Commands return JSON, including the run location
and result; use that location for subsequent commands.

```sh
python3 factory.py status /absolute/path/to/factory-runs/RUN_ID
python3 factory.py report /absolute/path/to/factory-runs/RUN_ID
```

For work requiring a plan decision, set `requires_plan_approval` to `true`.
The run saves its plan and pauses with its digest. After reviewing that plan:

```sh
python3 factory.py resume /absolute/path/to/factory-runs/RUN_ID \
  --approve-plan EXACT_PLAN_HASH
```

Approval is tied to the saved plan revision. It does not silently approve a
replacement plan. Tasks with `requires_plan_approval: false` normally proceed;
the planner can still request a human decision when it identifies an unresolved
question that prevents implementation.

## Configuration

```toml
[agents]
provider = "codex"  # or "claude"
# model = "a-model-supported-by-your-cli"
# executable = "/absolute/path/to/codex"

[workflow]
max_repairs = 2
max_agent_calls = 12
agent_timeout_seconds = 900
check_timeout_seconds = 300

[verification]
commands = [["python3", "-m", "unittest", "discover", "-s", "tests", "-v"]]
```

A task's `verification` commands take precedence over configuration defaults.
They are arrays of arguments executed in the run worktree, without shell-string
interpolation. Configure the real test/build commands for the target project.
The supplied configuration covers this repository; another codebase may need a
different command, toolchain or environment.

## Optional draft PR

Local runs do not publish by default. To request publishing after successful
review and verification, add these flags to `run`:

```sh
--publish --github-repo OWNER/REPOSITORY --base-branch main
```

The publisher checks the target GitHub repository, pushes the factory branch
and creates or reuses a draft PR. Merge and deployment remain separate actions.
The GitHub issue template helps collect a task. `import-issue` can read an issue
into a local task file with explicitly supplied acceptance criteria and checks;
it does not run agents. Creating an issue does not launch a background workflow.

## Measure the actual runs

```sh
python3 factory.py metrics --runs-dir /absolute/path/to/factory-runs

python3 factory.py benchmark \
  --repo /absolute/path/to/your-python-project \
  --task /absolute/path/to/task-one.json \
  --task /absolute/path/to/task-two.json \
  --providers codex claude \
  --config factory.toml \
  --runs-dir /absolute/path/to/factory-runs

python3 factory.py compare /path/to/codex.json /path/to/claude.json
```

`benchmark` runs the selected providers on the same task set from one pinned
base commit and does not publish PRs. Its JSON output identifies the saved
report and per-provider files to pass to `compare`. These are real provider
calls and may incur usage charges through the selected CLIs.

Evaluation reports **pass, blocked and fail**, command evidence, scope, review,
latency, repair count and recorded provider usage. Efficiency is descriptive
unless a measurable target exists. A missing dollar cost stays unknown; token
counts are not converted into a guessed price. Provider-reported estimates,
when available, appear separately as `reported_cost_usd` with the label
`provider_reported_not_invoice`. They do not become exact `usage.cost_usd` or
claimed invoice savings.

Comparisons reject missing or duplicate task IDs, unequal task sets, changed
task contracts and different starting commits. Acceptance criteria and
verification commands must stay the same; provider/model configuration may change. The report describes the supplied runs; it does not declare a
universal best model. See [operations](docs/operations.md) for the measurement
contract and the manual improvement loop.

## Project layout

| Path | Responsibility |
| --- | --- |
| `factory.py` | Run directly from this checkout |
| `factory.toml` | Provider, budgets, timeouts and default checks |
| `src/software_factory/` | Orchestration, persisted state, Git workspaces, adapters and evaluation |
| `src/software_factory/prompts/` | Researcher, planner, implementer and reviewer instructions |
| `tests/` | Runtime tests with injected agents and temporary Git repositories |
| `scripts/create_demo.py`, `examples/tasks/` | Reproducible local coding demo and its task contract |
| `.github/workflows/test.yml` | CI test matrix for Python 3.11, 3.12 and 3.13 |
| `docs/` | Setup, operation and source analysis |

An editable package install is optional:

```sh
python3 -m pip install -e .
software-factory --help
```

The runtime and adapters have automated tests. Codex command flags were checked
against local CLI help; Claude flags were checked against its official
[CLI reference](https://code.claude.com/docs/en/cli-reference) and
[headless guide](https://code.claude.com/docs/en/headless).
An authenticated end-to-end run with a live model has not been verified as part
of this implementation. Git worktrees separate changes; CLI tool restrictions
and timeouts are not complete operating-system or network isolation.
