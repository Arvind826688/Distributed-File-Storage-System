# Distributed File Storage System

[![CI](https://github.com/Arvind826688/Distributed-File-Storage-System/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Arvind826688/Distributed-File-Storage-System/actions/workflows/ci.yml)

A compact, readable distributed file storage system built on Python's `asyncio` —
a mini-HDFS you can actually run on your laptop. One **NameNode** manages the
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
- **Per-write replication** — pass `replication=N` to `write_file` to override
  the cluster default for that file (clamped to the number of live DataNodes).
- **Read repair** — when a read has to fail over to a non-first replica, the
  client re-stores the chunk on the remaining replicas so lost copies heal
  automatically on the next read.
- **Read path** — client gets the layout, then fetches each chunk from the
  first reachable replica, transparently failing over when a DataNode is down.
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

## Architecture

```text
dfs/
├── protocol.py   # wire format, chunk naming, base64 payload helpers
├── namenode.py   # metadata leader: namespace, placement, heartbeats
├── datanode.py   # chunk server: atomic local storage + liveness
├── client.py     # write/read pipelines with replication + failover
└── demo.py       # end-to-end 3-node localhost demo
tests/
├── test_protocol.py    # pure-function unit tests
├── test_namenode.py    # namespace + placement logic
├── test_datanode.py    # storage semantics (atomicity, idempotency)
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
check, on every push and pull request.

## Design notes & limitations

- The NameNode holds all metadata in memory with JSON persistence at
  commit/shutdown time — this is a learning project, not a production HDFS.
- Chunk size is fixed at 1 MiB (see `dfs/protocol.py`).
- Erasure coding, rack awareness, and re-replication on node loss are not
  implemented; reads fail over, but deleted replicas are not yet rebuilt.
