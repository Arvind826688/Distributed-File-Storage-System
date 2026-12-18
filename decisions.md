# Decisions (Architecture Decision Records)

Log of significant architectural decisions, newest last. Format per
[ADR practice](https://github.com/architecture-decision-record/architecture-decision-record):
context → decision → consequences → status. Code-level trivia does not belong
here; if a choice still constrains future work, it does.

---

## ADR-1: JSON-line protocol instead of binary framing

- **Status:** Accepted (v1.0.0)
- **Context:** Chunks must travel over TCP between client, NameNode, and
  DataNodes. Options: length-prefixed binary frames, protobuf-style schemas,
  or newline-delimited JSON with base64 payloads.
- **Decision:** Newline-delimited JSON; base64 for chunk bytes; a 16 MiB
  `MAX_LINE` guard; `{"ok": bool, ...}` envelope for every response.
- **Consequences:** (+) Any language can speak the protocol with two stdlib
  pieces (json, base64); sessions are debuggable with `nc`/netcat; zero
  schema tooling. (−) ~33% size overhead on chunk bytes; per-message parse
  cost; no schema evolution guarantees beyond discipline. The overhead is
  irrelevant at 1 MiB-chunk educational scale; debuggability is a project
  goal ([plan.md](plan.md) §1).
- **Related:** [spec-data.md](spec-data.md) §2–3, [spec-backend.md](spec-backend.md) §2–3.

## ADR-2: Protocol faults close the connection; semantic errors are data

- **Status:** Accepted (v1.0.0)
- **Context:** A peer that sends garbage (unknown op, undecodable line) cannot
  be usefully answered, but a valid request for a missing file can.
- **Decision:** `ProtocolError` escapes dispatch → the server closes the
  connection. `DFSRequestError` → `{"ok": false, "error": "..."}` and the
  connection stays up. Unit-tested (`test_dispatch_unknown_op_raises`).
- **Consequences:** (+) Clear two-tier contract; clients can keep a session
  for retries of *valid* requests. (−) A typo'd op kills the session instead
  of erroring politely — acceptable because real clients use the library.
- **Related:** [spec-errors.md](spec-errors.md) §1–2.

## ADR-3: Standard library only; constructor configuration; simplicity over scale

- **Status:** Accepted (v1.0.0)
- **Context:** Alternatives considered: config files/env vars, connection
  pooling, Protocol/Transport classes, dependency-injected loggers.
- **Decision:** Zero runtime dependencies. All configuration via constructor
  parameters. One connection per RPC. Streams over raw Protocol classes.
- **Consequences:** (+) `pip install` with nothing to compromise or pin;
  every line serves the teaching goal; the whole engine reads in an
  afternoon. (−) No centralized config (fine at this size); per-RPC connect
  cost (fine: metadata RPCs are tiny, chunk RPCs are bulk); a future
  productionization would re-open each of these — that's expected and
  documented, not accidental.
- **Related:** [plan.md](plan.md) §2, [spec-backend.md](spec-backend.md) §5.

## ADR-4: Write consistency = "at least one replica"; availability over durability

- **Status:** Accepted (v1.0.0, reaffirmed v1.1.0 with per-write factors)
- **Context:** Requiring all-replicas-acked writes would make a single slow
  DataNode fail every write; requiring quorum consensus machinery (Raft-style)
  is far out of scope.
- **Decision:** `write_file` succeeds when ≥1 replica of every chunk is
  stored; partial replication is healed lazily by read repair; failed writes
  roll back the namespace entry entirely.
- **Consequences:** (+) Writes succeed on degraded clusters; the demo and
  tests keep working through failures. (−) A chunk can momentarily exist on
  fewer than `replication` nodes — durable-but-under-replicated; the
  background re-replication planner ([roadmap.md](roadmap.md) §1) closes the
  at-rest gap.
- **Related:** [spec-engine.md](spec-engine.md) §4.1, [spec-errors.md](spec-errors.md) §5.

## ADR-5: Corrupt metadata → empty namespace (safe failure mode)

- **Status:** Accepted (v1.0.0)
- **Context:** A half-written JSON snapshot at startup could either crash the
  NameNode or be discarded.
- **Decision:** Log a warning and start with an empty namespace. DataNodes
  keep their chunks; those become orphans.
- **Consequences:** (+) The cluster always starts; operator action (re-put
  files) is simple and safe; no partial-trust state machine. (−) Namespace
  loss on corruption is silent beyond a log line — acceptable because the
  snapshot is write-atomically replaced, so corruption should require manual
  interference in the first place.
- **Related:** [spec-data.md](spec-data.md) §4.

## ADR-6: Per-write replication clamps to the live cluster (HDFS-style)

- **Status:** Accepted (v1.1.0)
- **Context:** `put_begin_ex(replication=N)` on a 1-node cluster: fail, or
  degrade?
- **Decision:** Clamp `effective = max(1, min(N, len(live)))`. Over-asking
  degrades to cluster size; zero live nodes remains a hard error; negative /
  non-int is rejected.
- **Consequences:** (+) Demos and small test clusters never spuriously fail;
  matches HDFS behavior where the block manager satisfies replication
  eventually. (−) A caller asking for RF=3 on RF-1 hardware gets RF=1
  durability *silently* — mitigated by documenting the clamp in
  [spec-engine.md](spec-engine.md) §2.2 and asserting it in
  `test_put_begin_ex_clamps_to_live_cluster_count` (the original test
  expected failure-on-shortfall and was corrected to assert the clamp —
  see [changelog.md](changelog.md)).
- **Related:** [plan.md](plan.md) FR-3.

## ADR-7: Read repair writes to all replicas, is best-effort, and never fails the read

- **Status:** Accepted (v1.1.0)
- **Context:** When a read used replica #2, which copies should be refreshed?
- **Decision:** Re-`store_chunk` to every replica in the layout (idempotent
  writes make this safe), swallow individual failures, never propagate repair
  errors to the reader.
- **Consequences:** (+) Simple, self-healing, no bookkeeping of which copy was
  stale. (−) Extra writes when only one copy was lost; a permanently dead
  replica keeps consuming repair attempts per read — bounded by read
  frequency; the re-replication planner will replace per-read repair as the
  primary mechanism ([roadmap.md](roadmap.md)).
- **Related:** [spec-engine.md](spec-engine.md) §4.2, [spec-data.md](spec-data.md) §5.

## ADR-8: No checksums in v1 (revisit on roadmap)

- **Status:** Accepted (v1.0.0) — revisit planned
- **Context:** HDFS verifies block integrity with checksums. DFS stores raw
  bytes with no verification.
- **Decision:** Defer checksums. The v1 scope prioritized the
  placement/replication/failover story; a checksum field is additive to the
  wire format but touches store/fetch/repair paths and the tests that assert
  them.
- **Consequences:** (+) Smaller v1, faster delivery. (−) Silent disk rot is
  undetectable; explicitly listed in [security.md](security.md) §5 and the
  README limitations. Roadmap candidate with design sketch in
  [roadmap.md](roadmap.md) and research basis in [research-log.md](research-log.md) (R5).

## ADR-9: PyPI publication (PROPOSED — awaiting maintainer decision)

- **Status:** Proposed (2026-12-18, documentation restoration)
- **Context:** The package metadata is PyPI-ready (`dfs-distributed-file-storage`,
  zero deps, console script). Distribution currently = GitHub only
  ([spec-delivery.md](spec-delivery.md) §4).
- **Proposal:** Publish sdist+wheel to PyPI on each tagged release (GitHub
  Actions release job or manual `twine`).
- **Consequences:** (+) `pip install dfs-distributed-file-storage` for
  learners; discoverability. (−) Name squatting responsibility; release
  process gains an external step; requires a PyPI account/token decision.
- **Decision needed from:** repo owner. No action taken in this docs pass.
