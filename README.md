# README — Distributed File Storage System

[![CI](https://github.com/Arvind826688/Distributed-File-Storage-System/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Arvind826688/Distributed-File-Storage-System/actions/workflows/ci.yml)
![Release](https://img.shields.io/badge/release-v1.1.0-blue)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

A compact, readable distributed file storage system built on Python's `asyncio`
— a mini-HDFS you can actually run on your laptop. One **NameNode** manages the
namespace and block placement; any number of **DataNodes** store replicated
chunks; the **client** splits, replicates, reassembles, and heals around
failures.

> **Status: Available** — implemented and continuously verified by the CI
> pipeline (unit tests, integration tests over real TCP, lint, packaging,
> and a live 3-node demo run on every push).

## How it works

```mermaid
flowchart LR
    C[DFSClient] -->|metadata RPC| N[NameNode :7000]
    C -->|store / fetch chunks| D1[DataNode dn-0 :7100]
    C -->|store / fetch chunks| D2[DataNode dn-1 :7101]
    C -->|store / fetch chunks| D3[DataNode dn-2 :7102]
    D1 -.->|register + heartbeat| N
    D2 -.->|register + heartbeat| N
    D3 -.->|register + heartbeat| N
```

- **Write path** — client asks the NameNode for a file id and a chunk→replica
  layout (round-robin across live DataNodes), then streams each chunk to every
  replica. A failed put rolls back the namespace entry.
- **Read path** — client gets the layout, then fetches each chunk from the
  first reachable replica, transparently failing over when a DataNode is down.
- **Read repair** — reads that had to use a non-first replica re-store the
  chunk on the remaining replicas, so lost copies heal automatically.
- **Per-write replication** — override the cluster default per file
  (`replication=N`), clamped to the live cluster size.
- **Heartbeats** — every DataNode registers and heartbeats to the NameNode;
  stale nodes are expired from placement decisions.

## Features

| Feature | Status |
|---|---|
| Chunked writes with configurable replication factor | Available |
| Per-write replication factor override | Available |
| Read with automatic replica failover | Available |
| Read repair of lost replicas | Available |
| NameNode namespace persistence across restarts | Available |
| DataNode liveness via registration + heartbeats | Available |
| `file_exists` check and per-DataNode chunk stats | Available |
| Atomic chunk writes (temp file + rename) | Available |
| Path-traversal-safe chunk naming | Available |
| End-to-end demo: 3-node cluster on localhost | Available |

Full capability matrix: [plan.md](plan.md) · future work:
[roadmap.md](roadmap.md).

## Quickstart

Requires Python 3.10+.

```bash
# run a live 3-datanode cluster demo on localhost (or: dfs-demo)
python -m dfs.demo
```

Output:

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

Programmatic use:

```python
import asyncio
from dfs.client import DFSClient
from dfs.datanode import DataNode
from dfs.namenode import NameNode

async def main():
    nn = NameNode(port=7000, replication=2)
    await nn.start()
    dn = DataNode(node_id="dn-0", port=7100, namenode_port=7000)
    await dn.start()

    client = DFSClient()

    # default (cluster) replication ...
    await client.write_file("hello.txt", b"Hello, DFS!")
    # ... or a per-write replication factor
    await client.write_file("critical.bin", b"keep this safe", replication=3)

    assert await client.file_exists("hello.txt")
    data = await client.read_file("hello.txt")
    print(data)  # b"Hello, DFS!"

    await dn.stop()
    await nn.stop()

asyncio.run(main())
```

## Protocol

Single-line JSON over TCP (`\n`-delimited). Chunk payloads travel base64-encoded
inside the JSON. Requests are `{"op": ..., ...}`; responses are
`{"ok": true, ...}` or `{"ok": false, "error": "..."}`.

| Endpoint | Operations |
|---|---|
| NameNode | `put_begin`, `put_begin_ex`, `put_complete`, `get_layout`, `list_files`, `file_exists`, `delete_file`, `stats`, `register_datanode`, `heartbeat` |
| DataNode | `store_chunk`, `fetch_chunk`, `delete_chunk`, `chunk_stats`, `ping` |

Details: [spec-backend.md](spec-backend.md).

## Architecture

```text
dfs/
├── protocol.py   # wire format, chunk naming, base64 payload helpers
├── namenode.py   # metadata leader: namespace, placement, heartbeats
├── datanode.py   # chunk server: atomic local storage + liveness
├── client.py     # write/read pipelines with replication + failover + repair
└── demo.py       # end-to-end 3-node localhost demo
tests/
├── test_protocol.py    # pure-function unit tests
├── test_namenode.py    # namespace + placement logic
├── test_datanode.py    # storage semantics (atomicity, idempotency)
├── test_features.py    # per-write replication + file_exists
├── test_features_integration.py  # repair + wire-level feature tests
└── test_integration.py # full TCP roundtrips incl. node-failure failover
```

## Development

```bash
pip install -r requirements-dev.txt
pip install -e .
pytest -v          # unit + integration tests
python -m dfs.demo # live cluster demo
```

CI runs the full suite on Python 3.10 and 3.12, plus lint and a package build
check, on every push and pull request. CI details:
[spec-ci.md](spec-ci.md).

## Design notes & limitations

- The NameNode holds all metadata in memory with JSON persistence at
  commit/shutdown time — this is a learning project, not a production HDFS.
- Chunk size is fixed at 1 MiB (see `dfs/protocol.py`).
- Erasure coding, rack awareness, and background re-replication on node loss
  are not implemented; reads fail over and repair lazily. Re-replication is
  the top roadmap item — [roadmap.md](roadmap.md).
- Security posture (no auth/TLS by design): [security.md](security.md).

## Project documentation

| Document | Purpose |
|---|---|
| [plan.md](plan.md) | Objectives, scope, requirements, milestones |
| [roadmap.md](roadmap.md) | Future work, in scope |
| [changelog.md](changelog.md) | Version history (Keep a Changelog) |
| [spec-engine.md](spec-engine.md) | Engine internals: engine, algorithms, concurrency |
| [spec-backend.md](spec-backend.md) | Services, ops, APIs, integrations |
| [spec-data.md](spec-data.md) | Data model & persistence |
| [spec-ux.md](spec-ux.md) | CLI/demo user experience |
| [spec-delivery.md](spec-delivery.md) | Packaging, deployment, release process |
| [spec-ci.md](spec-ci.md) | CI/CD design |
| [spec-errors.md](spec-errors.md) | Error model & failure handling |
| [spec-i18n.md](spec-i18n.md) | Localization posture |
| [spec-visual.md](spec-visual.md) | Output & presentation style |
| [spec-start.md](spec-start.md) | Getting-started guide |
| [security.md](security.md) | Threat model & security posture |
| [privacy-policy.md](privacy-policy.md) | Data handling & privacy |
| [terms-of-service.md](terms-of-service.md) | Usage terms |
| [research-log.md](research-log.md) | Research sources & findings |
| [glossary.md](glossary.md) | Terminology |
| [decisions.md](decisions.md) | Architecture decision records |
| [commits.md](commits.md) | Commit conventions |
| [play-listing.md](play-listing.md) | Hands-on scenarios |

## License

MIT — see [LICENSE](LICENSE).
