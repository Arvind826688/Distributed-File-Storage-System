# Spec — Delivery (spec-delivery)

How the project is packaged, versioned, released, and distributed.

## 1. Packaging

| Aspect | Value |
|---|---|
| Package name (PyPI-style) | `dfs-distributed-file-storage` |
| Import package | `dfs` |
| Build backend | setuptools ≥ 68 (`pyproject.toml`) |
| Runtime dependencies | **none** (standard library only) |
| Python floor | 3.10 (CI-verified) |
| Console script | `dfs-demo = dfs.demo:main` (fixed in v1.1.0) |
| License (metadata) | MIT |

`sdist` and `wheel` are both buildable; the CI `package` job verifies this on
every push (`python -m build`).

## 2. Versioning

**Semantic Versioning** (`MAJOR.MINOR.PATCH`), applied to both
`pyproject.toml` and `dfs/__init__.py.__version__` (kept in lockstep — CI
doesn't enforce this today; release checklist does,
[roadmap.md](roadmap.md)).

- MAJOR: wire-protocol break or removal of a public client method
- MINOR: new ops/methods (e.g. `put_begin_ex`, `file_exists` in 1.1.0)
- PATCH: fixes with no API change

The single-line JSON protocol is the compatibility surface: adding an op with
a new name is MINOR; changing a response shape consumed by existing clients is
MAJOR.

## 3. Release process (checklist)

1. Land changes via remote commits — all gates green on
   [CI](spec-ci.md) (lint, tests 3.10/3.12, package build, demo smoke).
2. Update [changelog.md](changelog.md) (Keep a Changelog headings) with the
   release date and compare link.
3. Bump version in `pyproject.toml` + `dfs/__init__.py` (one docs commit or
   the feature commit itself).
4. Tag & publish: `gh release create vX.Y.Z --title ... --notes-file notes.md`.
5. Verify: release page shows the tag; README badge reflects the new version;
   repo topics still accurate.

Recorded example: v1.1.0 was published with highlights, changelog compare link
v1.0.0...v1.1.0, and release notes built from [changelog.md](changelog.md).

## 4. Distribution channels

| Channel | Status | Notes |
|---|---|---|
| GitHub source + clone | Active | primary; install via `pip install .` |
| GitHub Releases | Active | notes per version |
| PyPI | Not published | viable (name is package-ready) — decision needed, see [decisions.md](decisions.md) ADR-9 (proposed) |
| Docker image | Out of scope | [plan.md](plan.md) §2 |

## 5. Environments

| Environment | How it runs | Verified by |
|---|---|---|
| Dev laptop | `pip install -e .` + pytest/demo | local + CI demo smoke |
| CI (Ubuntu) | pip install from requirements + package | every push |
| Any Python 3.10+ box | `pip install dfs-distributed-file-storage` (post-PyPI) or vendored copy | — |

No settings/secrets are needed at runtime (no env vars by design,
[spec-backend.md](spec-backend.md) §5) — deployment is "install and run".

## 6. Compatibility & deprecation policy

- Python: floor moves only in MINOR/MAJOR releases with a changelog note.
- Wire protocol: new ops are additive; old clients keep working against a
  newer NameNode for all documented v1.0/1.1 ops (verified by the integration
  suite which exercises both old and new ops in one suite).
- Deprecations (if ever needed): announce in changelog ≥1 MINOR before
  removal.

## 7. Artifacts inventory (what "delivered" means)

| Artifact | Location |
|---|---|
| Source package | repo `dfs/` |
| Tests | repo `tests/` (62) |
| Demo | `dfs/demo.py` + `dfs-demo` script |
| Docs | this 22-file documentation system |
| Releases | GitHub Releases v1.0.0, v1.1.0 |
| CI pipeline | `.github/workflows/ci.yml` ([spec-ci.md](spec-ci.md)) |

## 8. Rollback

Releases are immutable tags; a bad release is fixed by a new PATCH, not by
re-tagging. The compare links in [changelog.md](changelog.md) make every
delta auditable.
