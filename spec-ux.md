# Spec — UX (spec-ux)

User experience for the human touchpoints of the DFS: the CLI demo, the
client library ergonomics, and error communication as users actually see them.
This is a library/CLI project — "UX" here means developer experience and
console interaction, not web UI.

## 1. Audiences

| Audience | Touchpoint | Need |
|---|---|---|
| Learner | `python -m dfs.demo` | See a distributed system work, immediately, with readable output |
| Python developer | `DFSClient` | Predictable, minimal API; errors that say what happened |
| Operator/tinkerer | processes + console | Know what is running, what died, what to do |

## 2. Demo UX (`dfs/demo.py`)

### Flow
1. Boot NameNode + 3 DataNodes on fixed localhost ports (7000/7100-7102).
2. Write three files of different shapes (small text, exactly 1 MiB, >2 MiB —
   exercising 1-chunk and multi-chunk paths).
3. Print the namespace as an aligned table.
4. Read one file back and print a SHA-256 verification line.
5. Print cluster stats. Always tear down cleanly (finally block).

### Output contract (stable, asserted in CI smoke)
```
wrote hello.txt: 1 chunk(s), committed
...
namespace:
  hello.txt          78 bytes, 1 chunk(s)
  ...
read-back hello.txt: sha256 OK
cluster: 3 live datanodes, 3 files, 5 blocks
```

Rules: lowercase section labels, aligned columns, no timestamps in demo
output (the CI grep-friendly form), no ANSI color codes (portability, CI logs).
Visual conventions: [spec-visual.md](spec-visual.md).

### Failure UX
- If the demo cannot bind a port (leftover process), it fails with the
  underlying OSError traceback — explicit beats magic retries for a demo.

## 3. Client library ergonomics

### Principles
- **Errors are specific exceptions**: `DFSFileError` for semantic failures
  (message includes the operation and cause), `ProtocolError` for transport/
  framing. Callers can catch one type per layer.
- **No silent partial success**: `write_file` either commits or raises — and
  rolls back the namespace so the failure leaves no phantom file.
- **Bytes in, bytes out**: `read_file` returns exactly the bytes written;
  callers verify with their own hashes (the demo shows the pattern).
- **Defaults that just work**: localhost ports, replication=2; a two-liner
  writes and reads a file.

### Method semantics quick table
| Call | On failure | Side effects preserved |
|---|---|---|
| `write_file` | raises `DFSFileError` | namespace entry removed (rollback) |
| `read_file` | raises on all-replicas-lost | repaired replicas stay repaired |
| `delete_file` | raises if unknown | replicas cleaned best-effort |
| `file_exists` | never raises (returns bool) | — |

## 4. Console UX of the servers

- NameNode/DataNode log JSON-lines (module, level, message) — machine-greppable;
  session connect/disconnect lines are human-phrased with online counts.
- Startup lines name the bind address immediately so the operator can confirm
  ports before starting the next process.
- Exceptions in sessions are logged, never crash the server process — one bad
  client cannot take down the cluster (see [spec-errors.md](spec-errors.md)).

## 5. Error message style

Pattern: `<what failed>: <specific cause>` — e.g.
`need 2 live datanodes, have 1`, `chunk not found: f:0`,
`invalid base64 payload: ...`. No error codes, no i18n (see
[spec-i18n.md](spec-i18n.md)); the message strings are part of the interface
and covered by tests that assert substrings.

## 6. Accessibility & portability

- Console output: plain ASCII, no color dependency, readable on dark/light
  terminals and in CI logs.
- Demo works identically on Windows/Linux/macOS (path handling goes through
  `os.path`/`os.replace` abstractions).
- No interactive prompts anywhere in the library (script-friendly); the only
  interactivity is running the demo.

## 7. UX anti-goals

- No REPL/shell for the cluster (out of scope; [plan.md](plan.md) §2).
- No progress bars/spinners (write paths are chunk-synchronous; async progress
  display would add coupling for no learner value).
- No config-file UX — constructor args documented in [spec-backend.md](spec-backend.md) §5.
