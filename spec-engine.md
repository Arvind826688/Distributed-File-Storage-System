# Spec — Engine (spec-engine)

The heart of the system: metadata leadership, placement, replication, liveness,
failover, and read repair. Component-by-component internals of the `dfs`
package.

## 1. Components

| Module | Responsibility | Lines (approx.) |
|---|---|---|
| `dfs/protocol.py` | wire format, chunk naming, payload codecs, path safety | 122 |
| `dfs/namenode.py` | namespace, placement, registry, dispatch | ~440 |
| `dfs/datanode.py` | local chunk store + liveness loop | ~285 |
| `dfs/client.py` | write/read pipelines, repair, namespace helpers | ~260 |
| `dfs/demo.py` | end-to-end demo + `main()` entrypoint | ~100 |

## 2. NameNode

### 2.1 Liveness model
- DataNodes `register_datanode` on start (retry every 1 s until success), then
  `heartbeat` every `heartbeat_interval` (default 5 s).
- `heartbeat_timeout` (default 15 s) drives expiry: `live_datanodes()` filters
  `is_live()` and sorts by node_id — deterministic ordering everywhere.
- Expired nodes are *not* deleted; they rejoin automatically on the next
  heartbeat after restart.

### 2.2 Placement algorithm
`_place_chunks_with_factor(chunk_count, live, replication)`:

```
for chunk i in 0..n-1:
    replicas[i] = [ live[(i + o) % len(live)] for o in 0..min(replication, len(live))-1 ]
```

- **Round-robin start position** spreads chunk leadership evenly.
- **Distinct nodes per chunk** guaranteed while `len(live) >= replication`.
- **Deterministic**: same cluster state ⇒ same layout (unit-tested).

`put_begin` uses the NameNode default factor; `put_begin_ex` (v1.1.0) takes a
per-write factor and **clamps**: `effective = max(1, min(requested, len(live)))`
— over-asking a small cluster degrades gracefully (HDFS-like), but zero live
nodes is still a hard error. Rationale: [decisions.md](decisions.md) ADR-6.

### 2.3 Dispatch
`dispatch(request)` is a pure dict→dict function for every op — this is what
makes the unit tests socket-free. `ProtocolError` (malformed) propagates to
kill the connection; `DFSRequestError` (semantic) becomes
`{"ok": false, "error": ...}`.

## 3. DataNode

- **Storage**: `store_chunk` writes `*.chunk.tmp` then `os.replace` — atomic;
  unit tests assert no `.tmp` litter remains.
- **Idempotency**: `delete_chunk` on a missing chunk returns
  `{"ok": true, "existed": false}` — makes client-side cleanup order-free.
- **chunk_stats**: counts `*.chunk` files and byte totals (used by the client
  helper and available on the wire).
- **Liveness loop**: register-once-with-retry, then heartbeat forever; any
  transport failure clears the registered flag and restarts registration.

## 4. Client

### 4.1 Write pipeline
1. `put_begin_ex` (allocates file id + layout).
2. For each chunk: encode → write to every replica in layout order; require
   **at least one** success, remember last error otherwise.
3. On total failure: best-effort `delete_file` rollback, re-raise.
4. `put_complete`.

Design note: "at least one replica" is the write consistency model
([decisions.md](decisions.md) ADR-4): the system favors availability; a
partially-replicated chunk is repaired on the next read (read repair).

### 4.2 Read pipeline + read repair
1. `get_layout`.
2. For each chunk: try replicas in layout order; first success wins; record
   which replica position served the chunk.
3. If served by position > 0 → `_repair_chunk`: re-`store_chunk` to **all**
   replicas in the layout (best-effort, never fails the read).
4. Join in chunk order.

Repair writes go to every replica, not just the missing ones — the write is
idempotent and this keeps the logic simple (ADR-7).

### 4.3 Concurrency
`asyncio` throughout; one connection per RPC (no pooling) — deliberate
simplicity; a pool would add lifecycle complexity with no benefit at
educational scale ([decisions.md](decisions.md) ADR-3).

## 5. Protocol state machines

Connection handling (both server roles): read JSON line → dispatch → write
response → repeat; `ProtocolError` or transport error closes the connection.
`MAX_LINE` (16 MiB) bounds memory; `asyncio` stream `limit=MAX_LINE` aligns
the StreamReader buffer with the protocol guard.

## 6. Re-replication (planned — v1.2.0)

Design recorded now, per [roadmap.md](roadmap.md):

- Trigger: heartbeat timeout reduces live replicas of any chunk below its
  placement factor.
- Plan: NameNode computes under-replicated chunks on liveness change; a
  repair instruction reaches a live DataNode (new op `pull_chunk` with source
  + target), or client-mediated repair tasks for the simplest first cut.
- Invariants: never exceed the factor; never choose the dead node; single
  in-flight repair per chunk.
- Tests: existing failure-injection harness + a "wait out the heartbeat"
  integration case.

## 7. Complexity summary

| Operation | Complexity |
|---|---|
| `put_begin*` placement | O(chunks × replication) |
| `get_layout` | O(chunks) |
| write (client) | O(chunks × replication) RPCs |
| read (client) | O(chunks) RPCs + O(replicas) repair writes |
| `list_files` | O(files) |
| heartbeat expiry scan | O(datanodes) |
