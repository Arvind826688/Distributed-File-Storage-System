"""Unit tests for the per-write replication and file_exists features."""

import time

import pytest

from dfs.namenode import NameNode
from dfs.protocol import DFSRequestError


@pytest.fixture
def nn():
    return NameNode(
        host="127.0.0.1",
        port=7000,
        replication=2,
        heartbeat_timeout=15.0,
    )


def _register(nn, count):
    for i in range(count):
        nn.register_datanode(f"dn-{i}", "127.0.0.1", 7100 + i)


def test_put_begin_ex_defaults_to_namenode_replication(nn):
    _register(nn, 3)
    response = nn.dispatch(
        {
            "op": "put_begin_ex",
            "filename": "f",
            "size": 10,
            "chunk_count": 1,
            "replication": 0,
        }
    )
    assert response["ok"] is True
    assert len(response["layout"][0]["replicas"]) == 2


def test_put_begin_ex_per_write_factor(nn):
    _register(nn, 3)
    response = nn.dispatch(
        {
            "op": "put_begin_ex",
            "filename": "f",
            "size": 10,
            "chunk_count": 2,
            "replication": 3,
        }
    )
    assert response["ok"] is True
    for entry in response["layout"]:
        assert len(entry["replicas"]) == 3
        assert len(set(entry["replicas"])) == 3


def test_put_begin_ex_clamps_to_cluster_size(nn):
    _register(nn, 2)
    response = nn.dispatch(
        {
            "op": "put_begin_ex",
            "filename": "f",
            "size": 10,
            "chunk_count": 1,
            "replication": 5,
        }
    )
    assert response["ok"] is True
    assert len(response["layout"][0]["replicas"]) == 2


def test_put_begin_ex_single_replica(nn):
    _register(nn, 3)
    response = nn.dispatch(
        {
            "op": "put_begin_ex",
            "filename": "f",
            "size": 10,
            "chunk_count": 1,
            "replication": 1,
        }
    )
    assert response["ok"] is True
    assert len(response["layout"][0]["replicas"]) == 1


def test_put_begin_ex_rejects_bad_replication(nn):
    _register(nn, 3)
    with pytest.raises(DFSRequestError):
        nn.put_begin_ex("f", 10, 1, replication=-1)
    with pytest.raises(DFSRequestError):
        nn.put_begin_ex("f", 10, 1, replication="two")  # type: ignore[arg-type]


def test_put_begin_ex_clamps_to_live_cluster_count(nn):
    """Over-asking is clamped to the live cluster size (HDFS-like)."""
    _register(nn, 3)
    # Expire all but dn-0.
    for node in nn._datanodes.values():
        node.last_heartbeat -= 999
    nn._datanodes["dn-0"].last_heartbeat = time.time()

    response = nn.dispatch(
        {
            "op": "put_begin_ex",
            "filename": "f",
            "size": 10,
            "chunk_count": 1,
            "replication": 3,
        }
    )
    assert response["ok"] is True
    assert len(response["layout"][0]["replicas"]) == 1


def test_put_begin_ex_fails_with_no_live_nodes(nn):
    _register(nn, 3)
    for node in nn._datanodes.values():
        node.last_heartbeat -= 999

    response = nn.dispatch(
        {
            "op": "put_begin_ex",
            "filename": "f",
            "size": 10,
            "chunk_count": 1,
            "replication": 3,
        }
    )
    assert response["ok"] is False
    assert "live datanodes" in response["error"]


def test_file_exists_false_for_missing(nn):
    response = nn.dispatch({"op": "file_exists", "filename": "nope"})
    assert response == {"ok": True, "file": "nope", "exists": False}


def test_file_exists_true_after_put(nn):
    _register(nn, 2)
    nn.put_begin("present.bin", 42, 1)
    response = nn.dispatch({"op": "file_exists", "filename": "present.bin"})
    assert response["ok"] is True
    assert response["exists"] is True
    assert response["size"] == 42
    assert response["chunks"] == 1
