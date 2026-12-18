"""End-to-end integration tests: real servers on localhost, real TCP.

These tests spin up a NameNode + three DataNodes on ephemeral ports and
exercise the full client -> NameNode -> DataNode write/read paths.
"""

import asyncio

import pytest
import pytest_asyncio

from dfs.client import DFSClient, DFSFileError
from dfs.datanode import DataNode
from dfs.namenode import NameNode


class Cluster:
    """Small test harness wiring one NameNode and N DataNodes together."""

    def __init__(self, num_datanodes: int = 3, replication: int = 2):
        self.num_datanodes = num_datanodes
        self.replication = replication
        self.namenode: NameNode | None = None
        self.datanodes: list = []

    async def start(self, tmpdir: str) -> None:
        self.namenode = NameNode(
            host="127.0.0.1",
            port=0,  # ephemeral
            replication=self.replication,
            heartbeat_timeout=60.0,
        )
        await self.namenode.start()
        nn_port = self.namenode._server.sockets[0].getsockname()[1]

        for i in range(self.num_datanodes):
            dn = DataNode(
                node_id=f"dn-{i}",
                host="127.0.0.1",
                port=0,  # ephemeral
                storage_dir=f"{tmpdir}/dn-{i}",
                namenode_port=nn_port,
                heartbeat_interval=3600.0,  # heartbeats never fire mid-test
            )
            await dn.start()
            self.datanodes.append(dn)

        # Wait until every DataNode has registered with the NameNode.
        async def _wait_registered():
            for _ in range(100):
                if self.namenode.stats()["datanodes_live"] == self.num_datanodes:
                    return
                await asyncio.sleep(0.05)
            raise RuntimeError("datanodes failed to register in time")

        await _wait_registered()

    async def stop(self) -> None:
        for dn in self.datanodes:
            await dn.stop()
        if self.namenode is not None:
            await self.namenode.stop()

    def client(self) -> DFSClient:
        nn_port = self.namenode._server.sockets[0].getsockname()[1]
        return DFSClient(namenode_port=nn_port)

    def datanode_addresses(self) -> list:
        return [
            f"127.0.0.1:{dn._server.sockets[0].getsockname()[1]}"
            for dn in self.datanodes
        ]


@pytest_asyncio.fixture
async def cluster(tmp_path):
    c = Cluster()
    await c.start(str(tmp_path))
    yield c
    await c.stop()


@pytest.mark.asyncio
async def test_write_read_roundtrip_small_file(cluster):
    client = cluster.client()
    payload = b"hello distributed world"
    await client.write_file("hello.txt", payload)
    assert await client.read_file("hello.txt") == payload


@pytest.mark.asyncio
async def test_write_read_roundtrip_multi_chunk(cluster):
    client = cluster.client()
    payload = bytes(range(256)) * (1024 * 8 + 3)  # > 2 MiB -> 3 chunks
    await client.write_file("big.bin", payload)
    assert await client.read_file("big.bin") == payload


@pytest.mark.asyncio
async def test_write_empty_file(cluster):
    client = cluster.client()
    await client.write_file("empty.bin", b"")
    assert await client.read_file("empty.bin") == b""


@pytest.mark.asyncio
async def test_replicas_are_distinct_nodes(cluster):
    client = cluster.client()
    await client.write_file("f", b"data")
    layout = cluster.namenode.get_layout("f")["layout"]
    replicas = layout[0]["replicas"]
    assert len(replicas) == 2
    assert len(set(replicas)) == 2


@pytest.mark.asyncio
async def test_read_survives_datanode_failure(cluster):
    """Kill one DataNode mid-life; reads must still succeed via replica."""
    client = cluster.client()
    await client.write_file("resilient.txt", b"replicated payload")

    # The chunk lives on 2 nodes; stop the node holding replica 0.
    layout = cluster.namenode.get_layout("resilient.txt")["layout"]
    first_replica = layout[0]["replicas"][0]
    for index, address in enumerate(cluster.datanode_addresses()):
        if address == first_replica:
            await cluster.datanodes[index].stop()

    assert await client.read_file("resilient.txt") == b"replicated payload"


@pytest.mark.asyncio
async def test_list_and_delete_flow(cluster):
    client = cluster.client()
    await client.write_file("a", b"1")
    await client.write_file("b", b"22")

    names = [f["name"] for f in await client.list_files()]
    assert names == ["a", "b"]

    await client.delete_file("a")
    names = [f["name"] for f in await client.list_files()]
    assert names == ["b"]

    with pytest.raises(DFSFileError):
        await client.read_file("a")


@pytest.mark.asyncio
async def test_write_unknown_file_read_fails(cluster):
    client = cluster.client()
    with pytest.raises(DFSFileError):
        await client.read_file("never-written")


@pytest.mark.asyncio
async def test_failed_put_leaves_no_phantom_file(cluster):
    """If data placement fails, the namespace entry must be rolled back."""
    client = cluster.client()

    # Stop all DataNodes so chunk stores fail after put_begin succeeds.
    for dn in cluster.datanodes:
        await dn.stop()

    with pytest.raises(DFSFileError):
        await client.write_file("doomed.txt", b"payload")

    assert await client.list_files() == []


@pytest.mark.asyncio
async def test_client_rejects_non_bytes(cluster):
    client = cluster.client()
    with pytest.raises(DFSFileError):
        await client.write_file("x.txt", "not-bytes")  # type: ignore[arg-type]
