# Spec — Visual (spec-visual)

Presentation standards for everything the project renders to a human:
console output, documentation diagrams, log lines, and badges. These rules
keep CI logs greppable and docs consistent.

## 1. Console output (demo & servers)

| Rule | Rationale |
|---|---|
| Plain ASCII, no ANSI color | portable across terminals & CI logs |
| Lowercase labels in demo (`wrote`, `namespace:`, `cluster:`) | grep-stable smoke assertions |
| Aligned columns for tables (`{:<12}` name, `{:>8}` size) | scannable without tables support |
| No timestamps in demo output | CI matches exact lines |
| Servers log JSON-lines; session events human-phrased | both machine & operator needs |
| `\\n` line endings via `print` | consistent cross-platform |

### Canonical demo output (CI asserts substrings)
```
wrote hello.txt: 1 chunk(s), committed
wrote binary.bin: 1 chunk(s), committed
wrote big.bin: 3 chunk(s), committed

namespace:
  hello.txt          78 bytes, 1 chunk(s)
  binary.bin    1048576 bytes, 1 chunk(s)
  big.bin       2097433 bytes, 3 chunk(s)

read-back hello.txt: sha256 OK

cluster: 3 live datanodes, 3 files, 5 blocks
```

### Server console lines
```
chat server listening on port ...          ← (chat project); DFS:
client connected (3 online)
client disconnected (2 online)
```
plus JSON-lines like:
```json
{"timestamp": "2026-12-18 13:05:54,001", "level": "INFO", "module": "dfs.namenode", "message": "Successfully read the input file."}
```

## 2. Mermaid diagrams (documentation)

- **Flowcharts** for architecture (client/NameNode/DataNode with port labels
  in node text), **sequence diagrams** for write/read flows
  ([spec-data.md](spec-data.md) §5).
- Style: short node ids (`C`, `N`, `D1`), labels with protocol role, dotted
  arrows for registration/heartbeat, solid for data paths.
- Every diagram must render on GitHub (no exotic plugins/themes).

## 3. File-tree blocks

Documented trees use plain `text` fenced blocks with `├──/└──` — as in
[README.md](README.md) §Architecture — matching the actual repository
(file names verified against the tree before each docs release).

## 4. Error strings

Pattern `<what failed>: <cause>` (lowercase start, no trailing period), e.g.
`need 2 live datanodes, have 1`. Substrings are asserted by tests, so wording
is interface — changes require a test update ([spec-errors.md](spec-errors.md)).

## 5. Documentation voice & style

- Present tense, direct ("The client splits..."); project name in bold on
  first use per doc.
- Tables over prose for matrices (features, ops, config).
- Every spec file cross-links related specs (see the index table in
  [README.md](README.md)).
- Statuses are exactly one of: **Implemented**, **Planned**, **Proposed**,
  **Out of scope** — consistent with [plan.md](plan.md) and
  [decisions.md](decisions.md).

## 6. Badges (README header)

| Badge | Source |
|---|---|
| CI workflow | GitHub Actions badge (branch=main) |
| Release version | static shield updated per release |
| Python versions | static 3.10 \| 3.12 (matches CI matrix) |
| License | MIT shield |

## 7. Naming & casing conventions

- Code identifiers: PEP8 (snake_case); class names CamelCase.
- Docs: kebab-case file names (`spec-engine.md`), lowercase titles inside
  tables, Title Case only in headings.
- Ops on the wire: snake_case strings (`put_begin_ex`, `chunk_stats`) — never
  renamed, only added ([spec-delivery.md](spec-delivery.md) §2).
