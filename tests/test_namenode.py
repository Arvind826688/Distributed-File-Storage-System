"""Unit tests for NameNode namespace logic (no real sockets needed)."""

import pytest

from dfs.namenode import NameNode
from dfs.protocol import DFSRequestError, ProtocolError


@pytest.fixture
def nn():
    return NameNode(
        host="127.0.0.1",
        port=7000,
        replication=2,
        heartbeat_timeout=15.0,
    )


def _register(nn, count, timeout=15.0):
    for i in range(count):
        nn.register_datanode(f"dn-{i}", "127.0.0.1", 7100 + i)
    nn.heartbeat_timeout = timeout


def test_rejects_invalid_replication():
    with pytest.raises(ValueError):
        NameNode(replication=0)


def test_put_begin_requires_enough_datanodes(nn):
    _register(nn, 1)
    nn._datanodes["dn-0"].last_heartbeat -= 999  # force stale
    response = nn.dispatch(
        {"op": "put_begin", "filename": "f", "size": 10, "chunk_count": 1}
    )
    assert response["ok"] is False
    assert "live datanodes" in response["error"]


def test_put_begin_allocates_layout(nn):
    _register(nn, 3)
    response = nn.dispatch(
        {"op": "put_begin", "filename": "f.bin", "size": 100, "chunk_count": 2}
    )
    assert response["ok"] is True
    assert len(response["layout"]) == 2
    for entry in response["layout"]:
        assert len(entry["replicas"]) == 2
        assert entry["replicas"][0] != entry["replicas"][1]  # distinct nodes


def test_round_robin_placement_spreads_load(nn):
    _register(nn, 3)
    response = nn.dispatch(
        {"op": "put_begin", "filename": "f", "size": 3, "chunk_count": 3}
    )
    firsts = [entry["replicas"][0] for entry in response["layout"]]
    assert len(set(firsts)) == 3  # each chunk starts on a different node


def test_put_begin_rejects_bad_input(nn):
    _register(nn, 3)
    with pytest.raises(DFSRequestError):
        nn.put_begin("", 10, 1)
    with pytest.raises(DFSRequestError):
        nn.put_begin("f", -1, 1)
    with pytest.raises(DFSRequestError):
        nn.put_begin("f", 10, 0)


def test_put_complete_marks_committed(nn):
    _register(nn, 2)
    nn.put_begin("f", 10, 1)
    response = nn.dispatch({"op": "put_complete", "filename": "f"})
    assert response["ok"] is True


def test_put_complete_unknown_file(nn):
    _register(nn, 2)
    with pytest.raises(DFSRequestError):
        nn.put_complete("missing")


def test_get_layout_returns_full_map(nn):
    _register(nn, 3)
    alloc = nn.put_begin("f", 10, 2)
    layout = nn.get_layout("f")["layout"]
    assert [e["chunk_index"] for e in layout] == [0, 1]
    assert layout[0]["replicas"] == alloc["layout"][0]["replicas"]


def test_get_layout_unknown_file(nn):
    _register(nn, 3)
    with pytest.raises(DFSRequestError):
        nn.get_layout("missing")


def test_list_files_sorted(nn):
    _register(nn, 2)
    nn.put_begin("b.txt", 5, 1)
    nn.put_begin("a.txt", 7, 1)
    names = [f["name"] for f in nn.list_files()["files"]]
    assert names == ["a.txt", "b.txt"]


def test_delete_file_returns_orphans(nn):
    _register(nn, 2)
    nn.put_begin("f", 10, 1)
    response = nn.delete_file("f")
    assert response["ok"] is True
    assert len(response["orphan_chunks"]) == 2  # one per replica
    assert nn.list_files()["files"] == []


def test_delete_unknown_file(nn):
    _register(nn, 2)
    with pytest.raises(DFSRequestError):
        nn.delete_file("missing")


def test_stats_reflects_cluster(nn):
    _register(nn, 4)
    nn.put_begin("f", 10, 2)
    stats = nn.stats()
    assert stats["datanodes_total"] == 4
    assert stats["datanodes_live"] == 4
    assert stats["files"] == 1
    assert stats["blocks"] == 2


def test_stale_datanode_expires(nn):
    _register(nn, 3)
    node = nn._datanodes["dn-0"]
    node.last_heartbeat -= nn.heartbeat_timeout * 10
    assert nn.live_datanodes() and "dn-0" not in [n.node_id for n in nn.live_datanodes()]


def test_dispatch_returns_error_dict_not_exception(nn):
    _register(nn, 1)
    response = nn.dispatch({"op": "get_layout", "filename": "missing"})
    assert response["ok"] is False
    assert "error" in response


def test_register_via_dispatch(nn):
    response = nn.dispatch(
        {"op": "register_datanode", "node_id": "dn-x", "host": "127.0.0.1", "port": 7199}
    )
    assert response["ok"] is True
    assert response["node_id"] == "dn-x"
    assert nn.stats()["datanodes_total"] == 1


def test_heartbeat_via_dispatch_updates_liveness(nn):
    nn.register_datanode("dn-h", "127.0.0.1", 7200)
    nn._datanodes["dn-h"].last_heartbeat -= 999
    response = nn.dispatch({"op": "heartbeat", "node_id": "dn-h"})
    assert response["ok"] is True
    assert len(nn.live_datanodes()) == 1


def test_heartbeat_unknown_node_is_semantic_error(nn):
    response = nn.dispatch({"op": "heartbeat", "node_id": "ghost"})
    assert response["ok"] is False
    assert "error" in response


def test_dispatch_unknown_op_raises(nn):
    # Unknown op is a hard protocol fault, not a semantic error.
    with pytest.raises(ProtocolError):
        nn.dispatch({"op": "bogus"})
