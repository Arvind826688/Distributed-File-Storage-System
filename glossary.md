# Glossary

Terms as used in this project. Where a term differs from production-HDFS
usage, the difference is stated.

## Architecture & components

**NameNode** — the single metadata leader: owns the namespace, chooses
replica placement, tracks DataNode liveness, persists the file table as JSON.
Never stores file data. (HDFS NameNode additionally manages fsimage/edits
log replication; DFS persists one JSON snapshot — [spec-data.md](spec-data.md).)

**DataNode** — a chunk storage server: stores chunk files atomically on local
disk, registers with the NameNode, sends heartbeats, serves store/fetch/delete
ops. ("Datanode" in HDFS.)

**DFSClient** — the library class coordinating writes/reads: splits files,
follows layouts, fails over, repairs. Not a separate process.

**Session** — one client connection handled on one detached thread per
DataNode/NameNode accept.

## Data & layout

**File** — a namespace entry: `{file_id, size, chunks[], committed?}` keyed by
filename.

**File id** — 16-hex-char uuid4 prefix identifying a write transaction;
prepended to every chunk name/id.

**Chunk** — a 1 MiB (default) slice of a file; the unit of placement,
replication, and repair. An empty file still has one (zero-byte) chunk.

**Chunk id** — `"{file_id}:{index}"` on the wire; `"{file_id}.{index}.chunk"`
on disk.

**Layout** — the ordered list mapping chunk index → replica addresses,
returned by `put_begin*`/`get_layout`.

**Replica** — one stored copy of a chunk on a DataNode.

**Replication factor** — copies per chunk. Two forms: cluster default
(`NameNode(replication)`) and per-write override (`put_begin_ex`) clamped to
the live cluster size.

**Orphan chunk** — chunk bytes on a DataNode no longer referenced by the
namespace (after delete, failed write, or namespace reset). Harmless garbage;
no GC by design.

## Operations (wire protocol)

**`put_begin` / `put_begin_ex`** — allocate file id + layout; `_ex` takes the
per-write replication factor (v1.1.0).

**`put_complete`** — commit; persists metadata snapshot.

**`get_layout`** — fetch placement for reads.

**`file_exists`** — namespace presence check (v1.1.0).

**`store_chunk` / `fetch_chunk` / `delete_chunk`** — DataNode data ops
(delete is idempotent).

**`chunk_stats`** — per-DataNode chunk count + byte totals (v1.1.0).

**`register_datanode` / `heartbeat`** — liveness protocol; heartbeat timeout
expires stale nodes from placement.

## Behaviors

**Failover read** — trying replicas in layout order until one answers.

**Read repair** — when a read used a non-first replica, re-storing the chunk
on all replicas in the layout so lost copies heal ([spec-engine.md](spec-engine.md) §4.2).

**Rollback** — failed writes delete their namespace entry (no phantom files).

**Round-robin placement** — chunk *i*'s first replica is `live[i % N]` —
spreads load deterministically.

**Stale node** — DataNode whose last heartbeat exceeds
`heartbeat_timeout`; excluded from placement but auto-rejoins.

## Protocol & infrastructure

**JSON-line protocol** — one JSON object per `\n`-terminated line; base64
payloads inside; `{"ok": bool, ...}` envelope.

**MAX_LINE** — 16 MiB reader guard aligned with the asyncio stream limit.

**Metadata snapshot** — the persisted `{"files": ...}` JSON written at
commit/delete/shutdown via temp+rename.

**Committed** — flag set by `put_complete`; failed writes never commit.

**dispatch()** — pure dict→dict request handler; enables socket-free unit
testing.

## Process terms

**ADR** — architecture decision record ([decisions.md](decisions.md)).

**Keep a Changelog** — changelog format used in [changelog.md](changelog.md).

**SemVer** — versioning policy ([spec-delivery.md](spec-delivery.md) §2).

**RF** — shorthand for replication factor.
