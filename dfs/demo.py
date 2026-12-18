"""End-to-end demo: run a 3-DataNode cluster on localhost and use it.

Starts one NameNode and three DataNodes, writes three files of different
sizes, lists the namespace, reads one back and verifies integrity, then
shuts everything down.

Usage:
    python -m dfs.demo
    dfs-demo            (console script installed with the package)
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import shutil
import tempfile

from .client import DFSClient
from .datanode import DataNode
from .namenode import NameNode

STORAGE_PARENT = os.path.join(tempfile.gettempdir(), "dfs_demo_storage")


async def run_demo() -> None:
    shutil.rmtree(STORAGE_PARENT, ignore_errors=True)
    os.makedirs(STORAGE_PARENT, exist_ok=True)

    namenode = NameNode(
        host="127.0.0.1",
        port=7000,
        replication=2,
        heartbeat_timeout=15.0,
    )
    datanodes = [
        DataNode(
            node_id=f"dn-{i}",
            port=7100 + i,
            storage_dir=os.path.join(STORAGE_PARENT, f"dn-{i}"),
        )
        for i in range(3)
    ]

    await namenode.start()
    for dn in datanodes:
        await dn.start()

    # Give DataNodes a moment to register with the NameNode.
    await asyncio.sleep(0.3)

    client = DFSClient()

    samples = {
        "hello.txt": b"Hello, distributed world!\n" * 3,
        "binary.bin": bytes(range(256)) * 4096,  # 1 MiB exactly -> 1 chunk
        "big.bin": os.urandom(2 * 1024 * 1024 + 777),  # > 2 chunks
    }

    try:
        for name, payload in samples.items():
            result = await client.write_file(name, payload)
            print(f"wrote {name}: {result['chunks']} chunk(s), committed")

        files = await client.list_files()
        print("\nnamespace:")
        for entry in files:
            print(f"  {entry['name']:<12} {entry['size']:>8} bytes, "
                  f"{entry['chunks']} chunk(s)")

        roundtrip = await client.read_file("hello.txt")
        expected = hashlib.sha256(samples["hello.txt"]).hexdigest()
        actual = hashlib.sha256(roundtrip).hexdigest()
        status = "OK" if expected == actual else "MISMATCH"
        print(f"\nread-back hello.txt: sha256 {status}")

        stats = await client.stats()
        print(f"\ncluster: {stats['datanodes_live']} live datanodes, "
              f"{stats['files']} files, {stats['blocks']} blocks")
    finally:
        for dn in datanodes:
            await dn.stop()
        await namenode.stop()
        shutil.rmtree(STORAGE_PARENT, ignore_errors=True)


def main() -> None:
    """Console-script entry point (see ``[project.scripts]`` in pyproject)."""
    asyncio.run(run_demo())


if __name__ == "__main__":
    main()
