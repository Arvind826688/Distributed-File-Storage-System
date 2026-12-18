# Spec — Backend Services, Operations & APIs (spec-backend)

Operational surfaces of the DFS: processes to run, the complete wire API,
deployment shapes, configuration, and observability.

## 1. Processes

| Process | Role | Default bind |
|---|---|---|
| NameNode | metadata leader (single instance) | `127.0.0.1:7000` |
| DataNode ×N | chunk storage servers | `127.0.0.1:7100+i` |
| Client | in-process library (`DFSClient`) or demo | — |

All services are plain asyncio programs — no supervisor, container, or service
file is part of the project (deployment shapes below are documentation of
supported patterns, not shipped code).

## 2. Wire API — NameNode

Every request is one JSON line; every response one JSON line with `ok`.

| Op | Request fields | Response (on ok) | Errors |
|---|---|---|---|
| `put_begin` | `filename`, `size≥0`, `chunk_count≥1` | `file_id`, `layout[]` (`chunk_index`, `chunk_id`, `replicas[]`) | `DFSRequestError` if < default-replication live nodes |
| `put_begin_ex` | as above + `replication` (0 = default) | same | clamps factor to live count; fails only with 0 live nodes |
| `put_complete` | `filename` | `file`, `chunks` | unknown file |
| `get_layout` | `filename` | `file_id`, `size`, `layout[]` | unknown file |
| `list_files` | — | `files[]` (`name`, `size`, `chunks`), sorted | — |
| `file_exists` | `filename` | `exists`, and `size`/`chunks` when present | — |
| `delete_file` | `filename` | `orphan_chunks[]` (`node`, `chunk_id`) | unknown file |
| `stats` | — | `files`, `datanodes_total`, `datanodes_live`, `blocks`, `replication` | — |
| `register_datanode` | `node_id`, `host`, `port`, `capacity` | `node_id`, `address` | — |
| `heartbeat` | `node_id` | — | unknown datanode |

Malformed JSON / unknown op → connection is closed (protocol fault, not a
semantic error). Semantic failures → `{"ok": false, "error": "..."}` — see
[spec-errors.md](spec-errors.md).

## 3. Wire API — DataNode

| Op | Request | Response | Notes |
|---|---|---|---|
| `store_chunk` | `file_id`, `index≥0`, `data` (base64) | `chunk_id`, `size` | atomic tmp+rename |
| `fetch_chunk` | `file_id`, `index` | `data` (base64), `size` | error if absent |
| `delete_chunk` | `file_id`, `index` | `existed` | idempotent |
| `chunk_stats` | — | `chunks`, `bytes` | counts `*.chunk` only |
| `ping` | — | `node_id` | health check |

## 4. Client library API (`DFSClient`)

| Method | Returns | Since |
|---|---|---|
| `write_file(filename, data, replication=0)` | put_complete response | 1.0 (replication param 1.1) |
| `read_file(filename) -> bytes` | reassembled content (repairs en route) | 1.0 |
| `list_files() -> list` | sorted namespace entries | 1.0 |
| `file_exists(filename) -> bool` | — | 1.1 |
| `delete_file(filename) -> dict` | cleans replicas best-effort | 1.0 |
| `stats() -> dict` | cluster summary | 1.0 |
| `datanode_chunk_stats(address) -> dict` | one node's storage totals | 1.1 |

## 5. Configuration

| Parameter | Where | Default |
|---|---|---|
| NameNode bind host/port | `NameNode(host, port)` | 127.0.0.1:7000 |
| Default replication | `NameNode(replication)` | 2 |
| Heartbeat timeout | `NameNode(heartbeat_timeout)` | 15 s |
| Metadata path | `NameNode(metadata_path)` | None (memory-only) |
| DataNode bind | `DataNode(host, port)` | 127.0.0.1:7100 |
| Storage dir | `DataNode(storage_dir)` | `./data` |
| Heartbeat interval | `DataNode(heartbeat_interval)` | 5 s |
| Chunk size | `CHUNK_SIZE` constant | 1 MiB |
| Max wire line | `MAX_LINE` constant | 16 MiB |

No env vars, no config files — constructor parameters only (a deliberate
readability choice, [decisions.md](decisions.md) ADR-3). Environment-variable
configuration is a roadmap candidate, not a promise.

## 6. Deployment shapes (supported patterns)

### A. Laptop demo (primary)
All processes on localhost; `python -m dfs.demo` automates it.

### B. One box, many processes
NameNode + N DataNodes as separate shells/processes with distinct
`storage_dir`s and ports. Good for experimenting with failure by killing
processes.

### C. Multiple boxes (LAN)
Point DataNodes at a routable NameNode host; clients take
`DFSClient(namenode_host=...)`. DataNodes advertise their bound host — bind
`0.0.0.0` and the node rewrites its advertised host to `127.0.0.1` today, so
cross-machine use requires each DataNode's `host` parameter to be set
correctly. **No TLS/auth exists** — LAN-trust only; see [security.md](security.md).

Containers/systemd would be trivial but are out of scope (see [plan.md](plan.md) §2).

## 7. Observability

- **Logs**: JSON-lines to stdout from every module (`app/utils`-style
  formatter, see [spec-visual.md](spec-visual.md)); human-readable session
  events on NameNode/DataNode console.
- **Stats**: `stats()` op (namespace + liveness) and `chunk_stats` per node —
  the intended hooks for future metrics scraping.
- **Health**: `ping` (DataNode) and a successful `stats` RPC (NameNode) serve
  as health checks in any process supervision.

## 8. Backup & recovery

- Metadata snapshot = one JSON file; copy it while the NameNode is stopped.
- Chunk data = plain files; replicate by re-running puts or copying
  `storage_dir`s.
- Recovery procedure: restore snapshot → start NameNode → start DataNodes.
  Orphans (chunks without namespace entries) are harmless garbage.
