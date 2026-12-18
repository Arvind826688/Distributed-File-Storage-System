# Spec — Getting Started (spec-start)

Everything a new user or contributor needs to go from zero to a working
3-node cluster, then to contributing.

## 1. Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| Python | 3.10 – 3.12 | CI-verified floor and ceiling; `asyncio` timeout/`TaskGroup`-era features not required, so 3.9 likely works but is untested |
| pip | any recent | for installing the package + dev tools |
| OS | any | pure standard library at runtime; Windows/Linux/macOS all fine (CI verifies Ubuntu) |
| Disk | trivial | chunks are written atomically to a temp dir in the demo |

No external runtime dependencies — the system runs on the standard library
alone. Dev tools (pytest, flake8) are only needed for development.

## 2. Install

### From a clone (development)
```bash
git clone https://github.com/Arvind826688/Distributed-File-Storage-System.git
cd Distributed-File-Storage-System
pip install -r requirements-dev.txt
pip install -e .
```

### As a package
```bash
pip install .            # installs the `dfs` package and `dfs-demo` script
```

## 3. First run — the demo (60 seconds)

```bash
python -m dfs.demo
```

This boots a real NameNode + 3 DataNodes on localhost, writes three files
(small, exactly 1 MiB, >2 MiB), lists the namespace, reads one back with a
SHA-256 integrity check, prints cluster stats, and tears everything down.

Expected output ends with:

```
read-back hello.txt: sha256 OK
cluster: 3 live datanodes, 3 files, 5 blocks
```

If you installed the package, `dfs-demo` is equivalent.

## 4. First program — write and read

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
    await client.write_file("hello.txt", b"Hello, DFS!", replication=1)

    print(await client.read_file("hello.txt"))   # b"Hello, DFS!"
    print(await client.list_files())             # [{'name': ..., ...}]

    await dn.stop()
    await nn.stop()

asyncio.run(main())
```

Notes for first-timers:
- Start the NameNode **before** DataNodes: DataNodes retry registration
  every second until the NameNode answers, so order is forgiving either way.
- `replication` may not exceed the number of DataNodes that ever register;
  `put_begin_ex` clamps (see [spec-engine.md](spec-engine.md) §Placement).
- One `DFSClient` is cheap and stateless; create one per task or share one.

## 5. Run the tests

```bash
pytest -v            # 62 tests: unit + real-TCP integration
flake8 dfs/ tests/ --max-line-length=100   # lint (CI gate)
```

The integration suite spins up real servers on ephemeral ports, injects
failures (stops DataNodes mid-test), and asserts failover/repair behavior.
See [spec-ci.md](spec-ci.md) for the CI pipeline that runs the same gates.

## 6. Contribution quick-path

1. Read [plan.md](plan.md) §2 (scope) — contributions stay in scope.
2. Check [roadmap.md](roadmap.md) for the current planned items.
3. Follow [commits.md](commits.md) for commit messages.
4. Any architecture-level choice should get an entry proposed in
   [decisions.md](decisions.md).
5. Run the full CI set locally (tests + lint) before pushing.

## 7. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `need N live datanodes, have M` on write | Fewer live DataNodes than the requested replication factor | Start more DataNodes, or lower `replication` for the write |
| `cannot connect to 127.0.0.1:7000` | NameNode not started (or different port) | Start NameNode first; match `DFSClient(namenode_port=...)` |
| DataNode never registers | Wrong `namenode_port`; firewall on localhost is rare | Verify NameNode address; check the DataNode's retry log line |
| `chunk not found` on read but layout lists it | Replica lost while all others are down | Data loss by design at RF=1; use `replication>=2` — see [security.md](security.md) durability section |
| Port already in use on restart | Previous process still holding the socket (test runs) | OS frees it shortly; pick another port |

## 8. Where to go next

- [spec-engine.md](spec-engine.md) — how placement, replication, repair work
- [spec-data.md](spec-data.md) — what is persisted and where
- [glossary.md](glossary.md) — NameNode, chunk, replica, read repair…
- [play-listing.md](play-listing.md) — guided hands-on scenarios
