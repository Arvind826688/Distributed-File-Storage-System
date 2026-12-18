"""Unit tests for dfs.protocol helpers (pure functions, no I/O)."""

import pytest

from dfs.protocol import (
    DFSRequestError,
    ProtocolError,
    chunk_id,
    chunk_name,
    chunk_path,
    decode_payload,
    encode_message,
    encode_payload,
    parse_chunk_id,
)


def test_roundtrip_message_encoding():
    payload = {"op": "x", "n": 5}
    encoded = encode_message(payload)
    assert encoded.endswith(b"\n")
    import json

    assert json.loads(encoded.decode("utf-8")) == payload


def test_encode_message_rejects_unserializable():
    with pytest.raises(ProtocolError):
        encode_message({"bad": object()})


def test_chunk_name_and_id():
    assert chunk_name("abc", 3) == "abc.3.chunk"
    assert chunk_id("abc", 3) == "abc:3"
    assert parse_chunk_id("abc:3") == ("abc", 3)
    assert parse_chunk_id("a:b:12") == ("a:b", 12)


def test_parse_chunk_id_rejects_garbage():
    with pytest.raises(DFSRequestError):
        parse_chunk_id("no-colon")
    with pytest.raises(DFSRequestError):
        parse_chunk_id("x:notanumber")


def test_payload_roundtrip_binary_safe():
    blob = bytes(range(256)) * 3
    assert decode_payload(encode_payload(blob)) == blob


def test_decode_payload_rejects_non_string():
    with pytest.raises(ProtocolError):
        decode_payload(123)


def test_decode_payload_rejects_bad_base64():
    with pytest.raises(ProtocolError):
        decode_payload("!!!not-base64!!!")


def test_chunk_path_blocks_traversal():
    with pytest.raises(ProtocolError):
        chunk_path("/data", "..")
    with pytest.raises(ProtocolError):
        chunk_path("/data", "sub/dir.chunk")


def test_chunk_path_joins_safely():
    assert chunk_path("/data", "abc.0.chunk").endswith("abc.0.chunk")
