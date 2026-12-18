"""Integration tests for the extended client features over real TCP."""

import asyncio
import os

import pytest
import pytest_asyncio

from dfs.client import DFSClient, DFSFileError
from dfs.datanode import DataNode
from dfs.namenode import NameNode


class Cluster:
    """Same harness as test_integration.py."""

    def __init__(self, num_datanodes: int = 3, replication: int = 2):
        self.num_datanodes = num_datanodes
        self.replication = replication
        self.namenode: NameNode | None = None
        self.datanodes: list = []

    async def start(self, tmpdir: str) -> None:
        self.namenode = NameNode(
            host="127.0.0.1",
            port=0,
            replication=self.replication,
            heartbeat_timeout=60.0,
        )
        await self.namenode.start()
        nn_port = self.namenode._server.sockets[0].getsockname()[1]

        for i in range(self.num_datanodes):
            dn = DataNode(
                node_id=f"dn-{i}",
                host="127.0.0.1",
                port=0,
                storage_dir=f"{tmpdir}/dn-{i}",
                namenode_port=nn_port,
                heartbeat_interval=3600.0,
            )
            await dn.start()
            self.datanodes.append(dn)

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
async def test_write_with_per_write_replication_one(cluster):
    client = cluster.client()
    await client.write_file("single.bin", b"lonely", replication=1)

    layout = cluster.namenode.get_layout("single.bin")["layout"]
    assert len(layout[0]["replicas"]) == 1

    # Data still reads back correctly.
    assert await client.read_file("single.bin") == b"lonely"


@pytest.mark.asyncio
async def test_write_with_per_write_replication_three(cluster):
    client = cluster.client()
    payload = bytes(range(256)) * 64
    await client.write_file("triple.bin", payload, replication=3)

    layout = cluster.namenode.get_layout("triple.bin")["layout"]
    assert len(layout[0]["replicas"]) == 3
    assert len(set(layout[0]["replicas"])) == 3

    assert await client.read_file("triple.bin") == payload


@pytest.mark.asyncio
async def test_file_exists_over_wire(cluster):
    client = cluster.client()
    assert await client.file_exists("ghost") is False
    await client.write_file("real.txt", b"here")
    assert await client.file_exists("real.txt") is True


@pytest.mark.asyncio
async def test_datanode_chunk_stats_over_wire(cluster):
    client = cluster.client()
    await client.write_file("stats.bin", b"x" * 100)

    address = cluster.datanode_addresses()[0]
    stats = await client.datanode_chunk_stats(address)
    assert stats["ok"] is True
    assert stats["chunks"] >= 1
    assert stats["bytes"] >= 100


@pytest.mark.asyncio
async def test_read_repairs_missing_replicas(cluster):
    """A chunk lost on its first replica is re-stored during read-back."""
    client = cluster.client()
    await client.write_file("repair.bin", b"repair-me")

    layout = cluster.namenode.get_layout("repair.bin")["layout"]
    first_replica = layout[0]["replicas"][0]

    # Remove the chunk file directly on the first-replica DataNode to
    # simulate silent corruption/loss without stopping the server.
    file_id = cluster.namenode.get_layout("repair.bin")["file_id"]
    for index, address in enumerate(cluster.datanode_addresses()):
        if address == first_replica:
            chunk_file = (
                f"{cluster.datanodes[index].storage_dir}/{file_id}.0.chunk"
            )
            os.remove(chunk_file)
            lost_node = cluster.datanodes[index]

    # Read must transparently fail over to the surviving replica...
    assert await client.read_file("repair.bin") == b"repair-me"

    # ...and the lost replica must have been repaired by the read.
    assert os.path.exists(
        f"{lost_node.storage_dir}/{file_id}.0.chunk"
    )


@pytest.mark.asyncio
async def test_failed_write_includes_replication_rollback(cluster):
    """A failed per-write put still leaves no phantom file behind."""
    client = cluster.client()
    for dn in cluster.datanodes:
        await dn.stop()

    with pytest.raises(DFSFileError):
        await client.write_file("doomed.bin", b"payload", replication=3)

    assert await client.list_files() == []
