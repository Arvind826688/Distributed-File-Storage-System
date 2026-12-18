# DFS — Project Plan

**Distributed-File-Storage-System** — a compact, readable distributed file
storage system built on Python's `asyncio`: a mini-HDFS you can actually run on
your laptop.

> Status: **Implemented & verified** — 62 tests green on Python 3.10/3.12,
> released as v1.1.0. This document records the original scope, the plan that
> produced it, and the requirements the implementation satisfies. See
> [roadmap.md](roadmap.md) for future work and [decisions.md](decisions.md)
> for the reasoning behind each architectural choice.

---

## 1. Objectives

1. **Demonstrate the real HDFS architecture** — a metadata leader (NameNode),
   dumb-but-reliable storage servers (DataNodes), and a coordinating client —
   in code small enough to read end-to-end in an afternoon.
2. **Guarantee the three guarantees that define a replicated file system**:
   - *Replicated writes*: every chunk of every file is stored on multiple
     DataNodes (cluster default or per-write factor).
   - *Failover reads*: a read succeeds as long as one replica of each chunk is
     reachable.
   - *Self-healing reads*: reading through a failure re-stores the lost replica
     (read repair).
3. **Be operationally honest** — document what is and is not implemented
   (persistence model, no auth, no re-replication daemon) so the system is
   never mistaken for production HDFS.

## 2. Scope

### In scope
- NameNode: namespace, block placement, DataNode registry, heartbeats,
  JSON persistence of the file table.
- DataNode: atomic chunk store/fetch/delete on local disk, `chunk_stats`,
  `ping`.
- Client: chunked writes with replication, failover reads, read repair,
  namespace helpers (`list_files`, `file_exists`, `delete_file`, `stats`).
- Wire protocol: newline-delimited JSON with base64 chunk payloads.
- End-to-end demo (`python -m dfs.demo` / `dfs-demo`).
- Tests: unit (pure logic) + integration (real TCP, real failure injection).

### Out of scope (explicitly)
- Authentication, authorization, or encryption (educational, localhost system).
- Erasure coding, rack awareness, quorum consensus (ZooKeeper-style).
- A background re-replication daemon (reads repair lazily instead).
- Multi-NameNode high availability, snapshots, quotas, federation.

## 3. Functional requirements (as implemented)

| # | Requirement | Status | Verified by |
|---|---|---|---|
| FR-1 | Write a file split into 1 MiB chunks | Implemented | `tests/test_integration.py::test_write_read_roundtrip_multi_chunk` |
| FR-2 | Each chunk stored on `replication` distinct live DataNodes | Implemented | `test_replicas_are_distinct_nodes`, `tests/test_features.py` |
| FR-3 | Per-write replication override, clamped to live cluster size | Implemented | `test_put_begin_ex_*` |
| FR-4 | Read reassembles chunks from the first reachable replica | Implemented | `test_read_survives_datanode_failure` |
| FR-5 | Read repair re-stores chunks found on non-first replicas | Implemented | `tests/test_features_integration.py::test_read_repairs_missing_replicas` |
| FR-6 | Namespace listing, existence check, deletion | Implemented | `test_list_and_delete_flow`, `test_file_exists_over_wire` |
| FR-7 | Stale DataNodes expire from placement after heartbeat timeout | Implemented | `test_stale_datanode_expires` |
| FR-8 | Metadata persists across NameNode restart (JSON snapshot) | Implemented | `dfs/namenode.py::_save_metadata` |
| FR-9 | Failed writes roll back, leaving no phantom files | Implemented | `test_failed_put_leaves_no_phantom_file` |
| FR-10 | Demo runs a live 3-node cluster locally | Implemented | CI "Demo cluster smoke run" step |

## 4. Non-functional requirements

| # | Requirement | Approach |
|---|---|---|
| NFR-1 | Readable: the whole system fits in ~800 lines | Four focused modules, heavy docstrings |
| NFR-2 | Testable without sockets where possible | Pure `dispatch()` methods; cluster harness only in integration tests |
| NFR-3 | Deterministic behavior | Sorted/round-robin placement, deterministic tie-breaks, fixed seeds in tests |
| NFR-4 | Bounded resources | 1 MiB chunks, 16 MiB line guard, atomic temp-file+rename writes |
| NFR-5 | CI-verified | flake8 + pytest (3.10/3.12) + package build + demo smoke on every push |

## 5. Architecture at a glance

```mermaid
flowchart LR
    C[DFSClient] -->|metadata RPC| N[NameNode :7000]
    C -->|store / fetch chunks| D1[DataNode dn-0]
    C -->|store / fetch chunks| D2[DataNode dn-1]
    C -->|store / fetch chunks| D3[DataNode dn-2]
    D1 -.->|register + heartbeat| N
    D2 -.->|register + heartbeat| N
    D3 -.->|register + heartbeat| N
```

Details: [spec-engine.md](spec-engine.md) (engine), [spec-backend.md](spec-backend.md)
(ops & API surfaces), [spec-data.md](spec-data.md) (data model).

## 6. Milestones

| Milestone | Status |
|---|---|
| M1 — Protocol + chunk naming + traversal-safe storage | Done (v1.0.0) |
| M2 — NameNode namespace, placement, heartbeats, persistence | Done (v1.0.0) |
| M3 — Client write/read pipelines with replication + failover | Done (v1.0.0) |
| M4 — CI: lint, tests on 3.10/3.12, packaging, demo smoke | Done (v1.0.0) |
| M5 — `dfs-demo` console-script entrypoint fix | Done (v1.1.0) |
| M6 — Per-write replication (`put_begin_ex`) | Done (v1.1.0) |
| M7 — Read repair | Done (v1.1.0) |
| M8 — `file_exists` + DataNode `chunk_stats` ops | Done (v1.1.0) |
| M9 — Re-replication of lost replicas in the background | Planned — see [roadmap.md](roadmap.md) |

## 7. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Reader misunderstands scope as production-ready | "Design notes & limitations" in README; out-of-scope list here; [security.md](security.md) threat model |
| Flaky integration tests on slow CI | Self-registering cluster harness with bounded wait loops; heartbeat interval effectively disabled mid-test |
| Metadata corruption on crash | Best-effort atomic write (temp + `os.replace`); corrupt file falls back to empty namespace (safe failure mode) |
