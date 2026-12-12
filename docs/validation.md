# Validation and its limits

Run these commands from the repository root with Python 3.10+ and Make:

```sh
make check
make validate
make validate-json > validation-result.json
```

`make check` verifies only the SHA-256 of the vendored validation tool. It does
not parse the factory or demonstrate that any worker can run.

`make validate` sends the resource files to Warp's public native validation
service. The service runs Warp's real parser and state-independent checks. It
requires network access to `https://app.warp.dev`; no Warp account or API key is
required. The Makefile explicitly clears inherited Warp API keys and fixes the
destination to the public service. Nothing installs Python packages or fetches
executable code at validation time.

`make validate-json` prints machine-readable validation output on stdout and
the tool-integrity check on stderr. Shell redirection preserves the command's
nonzero exit status. Do not interpret the presence of the JSON file as a pass.

## What is submitted

The pinned upstream script collects `factory.yaml`, worker/agent frontmatter
and instructions, automation definitions, runner definitions, scorers,
benchmark suites and tasks, webhooks, and skill reference files. These contents
are sent to Warp. Keep credentials in Warp's managed secrets, never in these
files. Secret *names* are configuration; secret *values* are not.

The script does not submit router files, `self-improvement/agent.md`, or skill
contents. These need review and validation when applying the definition.
Unrelated source files, documentation and local `.env` files are not selected.
The script refuses resource symlinks and bounds the request size.

## Outcomes

| Upstream script exit | Meaning | CI result |
| --- | --- | --- |
| `0` | The native parser checked the submitted tree and found no diagnostics. | Pass |
| `1` | The native parser or resource collection reported diagnostics. | Fail |
| `2` | Validation did not run, such as a timeout, inaccessible service, malformed response or missing root file. | Fail |

Make propagates failure, but normally exits with Make's own code `2` when a
recipe fails; use the script directly if a caller needs its exact `1` versus `2`
distinction. The GitHub job treats either as failure. There is no local schema
fallback and no `continue-on-error` path that turns an outage into a pass.

A parser pass does **not** prove that a runner image starts, credentials work,
an environment exists, a model is available to the team, or a benchmark/task
succeeds. Model and environment IDs, secret names, runner references, MCP
servers and provider names can require resolution when the definition is
applied. Read `deferred_resolutions` in JSON output. Resolve these resources in
Warp, then run a manual pilot before enabling automated work intake.

Native blueprint transitions and worker instructions are expressed in prose.
Parser success does not prove their runtime interpretation or that every
behavioral outcome is covered. Independent review and pilot runs cover that
separate risk.

## GitHub check

The `Native Warp validation` job runs on pull requests, pushes to `main`, and
manual dispatch. It has read-only repository permissions, a five-minute
timeout, pinned third-party action commits and no repository credentials
persisted in checkout. The job does not create factories, trigger workers,
publish changes, approve pull requests, or merge them.

Once the workflow has run, a repository admin can make `Native Warp validation`
a required check in branch rules. This repository does not claim those remote
rules are already configured. Warp's own factory-definition check, when the
repository is linked, supplies additional apply-context validation.

## Updating the upstream validator

The copy in `scripts/validate_factory_files.py` is deliberately unmodified.
Review an exact newer commit in `warpdotdev/warp-factory-examples`, compare the
script, and update its copy, SHA-256 in `scripts/check_vendor.py`, and
`THIRD_PARTY_NOTICES.md` together. Keep the upstream license notice. Check the
official documentation for changed file coverage before updating this page.

References:

- [Warp: factory definition as code](https://docs.warp.dev/factories/factory-as-code/)
- [Pinned upstream validator](https://github.com/warpdotdev/warp-factory-examples/blob/3d3bc5df1fe23192b90e1429a8bc4e91252711d4/scripts/validate_factory_files.py)
- [Warp: factory-definition pull request checks](https://docs.warp.dev/factories/factory-as-code/#pull-request-checks)
