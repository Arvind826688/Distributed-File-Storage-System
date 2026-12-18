# Commits — Convention & History

How commits are written in this repository, plus the verified history of the
project's development (useful context for [changelog.md](changelog.md) and
[decisions.md](decisions.md)).

## 1. Convention

Conventional Commits-style: `type: imperative summary` (lowercase, no period,
≤72 chars). Body optional; used when context isn't obvious from the summary.

| Type | Use |
|---|---|
| `feat` | new user-visible capability (op, client method, feature) |
| `fix` | behavior corrected |
| `test` | tests only |
| `ci` | workflow/pipeline changes |
| `docs` | documentation (this documentation system uses `docs:`) |
| `chore` | metadata, packaging, housekeeping |
| `refactor` | no behavior change |

## 2. Remote-first workflow note

All commits land via the GitHub Contents API (file-by-file), which means:
each file push creates its own commit, and CI triggers per commit. Therefore:
- **CI gates on the final commit of a batch** — intermediate red runs during a
  multi-file push are expected and ignored;
- commit messages describe the *batch*, and the final commit of the batch
  carries the complete description;
- when a CI failure is diagnosed, the fix commit references the diagnosis
  (see examples below).

## 3. Verified history (v1.0.0 → v1.1.0)

Extracted from the repository's CI runs and release record; each entry tied
to its CI evidence where a run exists.

### v1.0.0 — initial implementation (2026-12-18)
Feature commits building the NameNode/DataNode/client/protocol, test suite,
CI, and demo; several intermediate CI failures were diagnosed and fixed in
sequence (visible in run history), ending green:
- "fix: wire datanode registration dispatch, block-map keying, dispatch…" — CI **failure** (intermediate)
- "fix: advertise real bound port on ephemeral DataNodes; align dispatch…" — CI **failure** (intermediate)
- "fix: raise asyncio stream limit to protocol MAX_LINE" — CI **success**
- "docs: add CI status badge (workflow verified green)" — CI **success** (run 50303700266)

### v1.1.0 — features + entrypoint fix (2026-12-18)
| Commit | Message | CI |
|---|---|---|
| `d023418` | fix: add main() entrypoint so the dfs-demo console script works | superseded by later runs |
| `86ec219`→`aff790d` | feat: per-write replication, read repair, file_exists, datanode chunk_stats op (multi-file batch) | intermediate failures expected |
| `ab3a8c2` | fix: remove unused OP_PUT_BEGIN import (flake8 F401) | failure — lint gate caught it |
| `e175697` | fix: put_begin_ex must use _place_chunks_with_factor | failure — caught by new tests |
| `7941ce4` | test: assert clamp-to-live-cluster semantics for put_begin_ex | **success — release gate** (run 50309244330) |

Release: [v1.1.0](https://github.com/Arvind826688/Distributed-File-Storage-System/releases/tag/v1.1.0)
published from the green gate with notes derived from [changelog.md](changelog.md).

## 4. Lessons encoded in the convention

1. **Lint is a gate, not a suggestion** — the F401 unused import shipped
   through a feature batch because lint ran only in CI; since then, local
   flake8 before push is standard practice ([spec-ci.md](spec-ci.md) §2).
2. **New features need their tests to assert real semantics** — the clamp
   ADR-6 was *discovered* by writing the test first with the wrong
   expectation; the corrected test is the record of the decision.
3. **One logical change per batch, complete description on the final commit**
   — makes the Contents-API history auditable despite per-file commits.
4. **Diagnosis → fix commit** — CI-failure commits stay in history (no
   rewriting); the fix references what was learned. History is a teaching
   asset in an educational repo.

## 5. Documentation commits (this restoration)

Docs are added as `docs:` commits (22-file system). Documentation-only
changes must not touch `dfs/` or `tests/` — CI remains the guard: the same
62-test suite runs after every docs push and must stay green
([spec-ci.md](spec-ci.md)).
