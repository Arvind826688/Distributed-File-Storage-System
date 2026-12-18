# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] — 2026-12-18

### Added
- **Per-write replication factor**: `client.write_file(name, data, replication=N)`
  overrides the cluster default per file via the new `put_begin_ex` NameNode
  operation. The requested factor is clamped to the number of live DataNodes
  (HDFS-style over-asking is allowed; zero live nodes still fails).
- **Read repair**: when a read fails over to a non-first replica, the client
  re-stores the chunk on the remaining replicas so lost copies heal
  automatically (best-effort, never fails the read).
- **`file_exists` NameNode op** with `DFSClient.file_exists()` — cheap namespace
  check without fetching a layout.
- **DataNode `chunk_stats` op** with `DFSClient.datanode_chunk_stats(address)` —
  per-node chunk count and byte totals over the wire.
- 13 new tests (unit + real-TCP integration including replica-loss repair);
  suite grew from 49 to 62 tests.
- This documentation system: [plan.md](plan.md), [roadmap.md](roadmap.md),
  [spec-*.md](spec-start.md), [security.md](security.md),
  [glossary.md](glossary.md), [decisions.md](decisions.md) and more.

### Fixed
- `dfs-demo` console script was broken: `[project.scripts]` pointed to
  `dfs.demo:main`, which did not exist. The entrypoint now works
  (`pip install .` + `dfs-demo`).

### Changed
- Version bumped to 1.1.0 in `pyproject.toml` and `dfs/__init__.py`.
- README feature table extended (per-write replication, read repair,
  `file_exists`, `chunk_stats`); protocol table updated with new ops.

### Verified
- CI run [50309244330](https://github.com/Arvind826688/Distributed-File-Storage-System/actions/runs/50309244330):
  flake8, 62 tests on Python 3.10 & 3.12, package build, live demo smoke —
  all green. Release: [v1.1.0](https://github.com/Arvind826688/Distributed-File-Storage-System/releases/tag/v1.1.0).

## [1.0.0] — 2026-12-18

### Added
- NameNode: namespace, block placement (deterministic round-robin across live
  DataNodes), DataNode registry with heartbeats and stale expiry, JSON
  persistence of the file table.
- DataNode: atomic chunk storage (temp file + `os.replace`), fetch, idempotent
  delete, `ping`, path-traversal-safe chunk naming.
- Client: chunked writes (1 MiB) with cluster-default replication, failover
  reads, best-effort chunk cleanup on delete, phantom-file rollback on failed
  puts.
- Wire protocol: newline-delimited JSON, base64 chunk payloads, 16 MiB line
  guard.
- End-to-end demo (`python -m dfs.demo`) with 3-node localhost cluster.
- Test suite: pure-function unit tests + real-TCP integration tests including
  node-failure failover (49 tests).
- CI: flake8, pytest on Python 3.10/3.12, package build check, demo smoke run.

[1.1.0]: https://github.com/Arvind826688/Distributed-File-Storage-System/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/Arvind826688/Distributed-File-Storage-System/releases/tag/v1.0.0
