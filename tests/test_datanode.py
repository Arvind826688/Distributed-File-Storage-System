"""Unit tests for DataNode storage logic (real temp dirs, no sockets)."""

import os

import pytest

from dfs.datanode import DataNode
from dfs.protocol import DFSRequestError, ProtocolError, decode_payload


@pytest.fixture
def node(tmp_path):
    return DataNode(node_id="dn-test", storage_dir=str(tmp_path / "store"))


def test_store_then_fetch_roundtrip(node):
    payload = b"chunk-data-0123" * 10
    node.store_chunk("fileA", 0, payload)

    response = node.fetch_chunk("fileA", 0)
    assert response["ok"] is True
    assert response["size"] == len(payload)
    assert decode_payload(response["data"]) == payload


def test_store_creates_chunk_file(node, tmp_path):
    node.store_chunk("fileA", 2, b"data")
    expected = tmp_path / "store" / "fileA.2.chunk"
    assert expected.exists()
    assert expected.read_bytes() == b"data"


def test_store_overwrites_atomically(node):
    node.store_chunk("f", 0, b"v1")
    node.store_chunk("f", 0, b"version-two-longer")
    assert node.fetch_chunk("f", 0)["size"] == len(b"version-two-longer")
    # No .tmp litter left behind.
    assert not any(name.endswith(".tmp") for name in os.listdir(node.storage_dir))


def test_store_rejects_bad_file_id(node):
    with pytest.raises(DFSRequestError):
        node.store_chunk("", 0, b"x")
    with pytest.raises(DFSRequestError):
        node.store_chunk(None, 0, b"x")


def test_store_rejects_negative_index(node):
    with pytest.raises(DFSRequestError):
        node.store_chunk("f", -1, b"x")


def test_fetch_missing_chunk_raises(node):
    with pytest.raises(DFSRequestError):
        node.fetch_chunk("ghost", 0)


def test_delete_chunk_idempotent(node):
    node.store_chunk("f", 0, b"x")

    first = node.delete_chunk("f", 0)
    assert first["existed"] is True
    assert first["ok"] is True

    second = node.delete_chunk("f", 0)
    assert second["existed"] is False
    assert second["ok"] is True  # deleting twice is still success


def test_chunk_stats_counts_only_chunks(node):
    node.store_chunk("a", 0, b"12345")
    node.store_chunk("a", 1, b"678")
    # An unrelated file must not be counted.
    with open(os.path.join(node.storage_dir, "notes.txt"), "wb") as fh:
        fh.write(b"not a chunk")

    stats = node.chunk_stats()
    assert stats["chunks"] == 2
    assert stats["bytes"] == 8


def test_dispatch_store_with_bad_base64(node):
    response = node.dispatch(
        {"op": "store_chunk", "file_id": "f", "index": 0, "data": "%%%"}
    )
    assert response["ok"] is False


def test_dispatch_ping(node):
    response = node.dispatch({"op": "ping"})
    assert response == {"ok": True, "node_id": "dn-test"}


def test_dispatch_unknown_op_raises(node):
    with pytest.raises(ProtocolError):
        node.dispatch({"op": "bogus"})
