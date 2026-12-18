# Spec — CI (spec-ci)

Continuous integration design: gates, environments, rationale, and the
definition of "green".

## 1. Pipeline (`.github/workflows/ci.yml`)

```yaml
triggers:  push → main, pull_request → main, workflow_dispatch
permissions: contents: read          # least privilege

jobs:
  test (matrix: python 3.10, 3.12, fail-fast: false)
    - checkout
    - setup-python
    - install: requirements-dev.txt + editable package
    - Lint:        flake8 dfs/ tests/ --max-line-length=100
    - Tests:       pytest -v
    - Demo smoke:  python -m dfs.demo

  package (python 3.12)
    - python -m build        (sdist + wheel buildability)
```

Current status: **green** — latest passing run
[50309244330](https://github.com/Arvind826688/Distributed-File-Storage-System/actions/runs/50309244330)
(62 tests across the matrix, ~40s runtime).

## 2. Gates and why each exists

| Gate | Catches | Local equivalent |
|---|---|---|
| flake8, max-line 100 | unused imports (F401 — bit us once, see [commits.md](commits.md)), style drift | `flake8 dfs/ tests/ --max-line-length=100` |
| pytest (3.10 **and** 3.12) | version-specific behavior (asyncio internals moved between these versions historically) | `pytest -v` |
| demo smoke | wiring regressions that unit/integration tests can mask (entrypoints, event-loop cleanup, port binding) | `python -m dfs.demo` |
| package build | broken packaging metadata, missing files in sdist | `python -m build` |

## 3. Design decisions

- **fail-fast: false** — both Python versions always report; a 3.12-only
  regression must not hide behind a 3.10 failure.
- **Editable install for tests** — mirrors how a developer runs the suite and
  exercises packaging metadata implicitly.
- **Demo in CI** — boots real servers on fixed ports inside the runner; it has
  caught real wiring bugs (e.g. the missing `main()` entrypoint would have
  failed the script smoke).
- **No deployment job** — releases are tagged manually per
  [spec-delivery.md](spec-delivery.md) §3; CI is a gate, not a publisher
  (least-moving-parts choice, [decisions.md](decisions.md) ADR-3).

## 4. Test portfolio running in CI

| Suite | Count | Style |
|---|---|---|
| `tests/test_protocol.py` | 8 | pure functions, no I/O |
| `tests/test_namenode.py` | 17 | dispatch-level, no sockets |
| `tests/test_datanode.py` | 10 | real temp dirs, no sockets |
| `tests/test_features.py` | 8 | dispatch-level feature logic |
| `tests/test_features_integration.py` | 6 | real TCP incl. repair |
| `tests/test_integration.py` | 9 | real TCP, 3-node cluster harness |
| **Total** | **62** | ~1.1 s wall on CI |

Integration tests use ephemeral ports, bounded registration waits, and a
disabled heartbeat interval mid-test (no sleeps) — the flakiness controls
recorded in [plan.md](plan.md) §7.

## 5. CI hygiene rules

1. Every push to main must be green; a red main is fixed or reverted before
   other work.
2. Intermediate failures during multi-file commits are expected (Contents-API
   commits land file-by-file); only the **final** commit's run is the gate —
   documented in [commits.md](commits.md).
3. Workflow permissions stay `contents: read`; no secrets are needed or used.
4. Runner deprecation warnings (Node 20 → 24 action runtime) are tracked but
   non-blocking.

## 6. Extending CI (proposed, not promised)

| Candidate | Value | Cost |
|---|---|---|
| `--cov` coverage gate | visibility on repair/placement paths | pytest-cov dependency |
| Windows runner job | path/`os.replace` parity assurance | slower matrix |
| Step-lint (yamllint/actionlint) | workflow typo safety | tiny |

Tracked on [roadmap.md](roadmap.md); none are requirements today.
