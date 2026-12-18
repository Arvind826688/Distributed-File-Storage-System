# Roadmap

Future work for **Distributed-File-Storage-System**, strictly within the
project's original scope (a compact, readable, educational mini-HDFS). Nothing
here adds an unrelated feature; every item closes a gap the README already
declares or hardens what exists.

Legend: 🔎 researched · 🧪 test strategy known · 📄 spec exists

## Next (v1.2.0) — closing the self-healing gap

### 1. Background re-replication on DataNode loss 🔎🧪📄
The README notes reads repair lazily, but lost replicas are not rebuilt while
the file is idle. Planned (in [spec-engine.md](spec-engine.md) §Re-replication):
a NameNode-side reconciliation pass — on heartbeat timeout, for every chunk
whose live-replica count dropped below its factor, direct a live DataNode to
pull the chunk from a surviving replica.
- Requires: new NameNode→DataNode *pull* op or client-mediated repair tasks.
- Tested with the existing failure-injection harness (kill node, wait out
  heartbeat timeout, assert replica counts recover).
- Reference: [HDFS block replication](https://hadoop.apache.org/docs/stable/hadoop-project-dist/hadoop-hdfs/HdfsDesign.html)
  treats under-replication as a background monitoring problem.

### 2. Configurable chunk size 🔎🧪
`CHUNK_SIZE` is a protocol constant today. Expose it as a NameNode/client
constructor parameter with the 1 MiB default unchanged. Protocol note: chunk
size affects only the client's slicing and nothing in the wire format, so this
is backward compatible. Add a round-trip test at 64 KiB and 4 MiB.

### 3. Metadata journaling improvement 🔎🧪
Currently the file table is persisted at commit/shutdown. Add best-effort
journaling on `put_begin` too (already safe: failed writes roll back), so a
killed NameNode loses at most uncommitted entries. Keep the JSON format from
[spec-data.md](spec-data.md) to stay readable.

## Later (v1.3.0) — operational hardening

### 4. Structured stats & metrics endpoint 🧪📄
Extend `stats()` with bytes stored, per-node chunk counts (DataNode
`chunk_stats` already exists), and replication-under-count. Keep the JSON-line
style defined in [spec-visual.md](spec-visual.md).

### 5. Graceful cluster shutdown 🧪
NameNode broadcast "shutdown" op so DataNodes can flush and exit cleanly
instead of being killed. Small protocol addition, documented in
[spec-backend.md](spec-backend.md).

### 6. Documentation site (docs-as-code) 📄
Publish these markdown docs (GitHub Pages / mkdocs-material). All content
already exists in-repo; this is packaging only.

## Explicitly out of scope

The following remain **out of scope** per [plan.md](plan.md) §2, and should not
be added without revising the plan first:
- Authentication / TLS / multi-user authorization (educational, localhost
  system — see [security.md](security.md))
- Erasure coding (replication is the project's teaching vehicle —
  trade-offs documented in [research-log.md](research-log.md))
- Rack awareness, NameNode HA, snapshots, quotas, federation
- A web UI

## Release checklist (every version)

1. All CI gates green (lint, tests 3.10/3.12, package build, demo smoke)
2. [changelog.md](changelog.md) updated (Keep a Changelog format)
3. Version bumped in `pyproject.toml` **and** `dfs/__init__.py`
4. GitHub release published with notes; topics refreshed
5. [commits.md](commits.md) convention respected
