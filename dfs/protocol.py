"""Wire protocol shared by NameNode, DataNode and Client.

Every message is a single line of JSON terminated by ``\n``.
Every request carries:  {"op": "<operation>", ...}
Every response carries: {"ok": true, ...} or {"ok": false, "error": "<msg>"}

Chunk payloads are base64-encoded strings so they travel inside the JSON
line safely.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os

CHUNK_SIZE = 1024 * 1024  # 1 MiB logical chunk size used by the client.
CHUNK_EXT = ".chunk"

# NameNode operations
OP_PUT_BEGIN = "put_begin"
OP_PUT_COMPLETE = "put_complete"
OP_GET_LAYOUT = "get_layout"
OP_LIST = "list_files"
OP_DELETE = "delete_file"
OP_STATS = "stats"
OP_FILE_EXISTS = "file_exists"

# DataNode operations
OP_STORE = "store_chunk"
OP_FETCH = "fetch_chunk"
OP_DELETE_CHUNK = "delete_chunk"
OP_PING = "ping"
OP_CHUNK_STATS = "chunk_stats"

MAX_LINE = 16 * 1024 * 1024  # 16 MiB guard against runaway lines.


class ProtocolError(Exception):
    """Raised when a peer sends a malformed or unknown message."""


class DFSRequestError(Exception):
    """Raised when a request is well-formed JSON but semantically invalid."""


def encode_message(payload: dict) -> bytes:
    """Serialize *payload* to the wire format (single JSON line)."""
    try:
        return (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ProtocolError(f"message is not JSON-serializable: {exc}") from exc


async def read_message(reader: asyncio.StreamReader) -> dict:
    """Read one JSON line from *reader* and return the decoded dict."""
    try:
        line = await reader.readline()
    except asyncio.IncompleteReadError as exc:
        raise ProtocolError("connection closed before message completed") from exc

    if not line:
        raise ProtocolError("connection closed")

    if len(line) > MAX_LINE:
        raise ProtocolError("message exceeds maximum line length")

    try:
        payload = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError(f"invalid JSON line: {exc}") from exc

    if not isinstance(payload, dict):
        raise ProtocolError("message must be a JSON object")

    return payload


def chunk_name(file_id: str, index: int) -> str:
    """Canonical on-disk / in-layout name of a chunk."""
    return f"{file_id}.{index}{CHUNK_EXT}"


def chunk_id(file_id: str, index: int) -> str:
    """Unique identifier combining file id and chunk index."""
    return f"{file_id}:{index}"


def parse_chunk_id(chunk: str) -> tuple:
    """Inverse of :func:`chunk_id`."""
    file_id, _, index = chunk.rpartition(":")
    if not file_id or not index.isdigit():
        raise DFSRequestError(f"malformed chunk id: {chunk!r}")
    return file_id, int(index)


def encode_payload(data: bytes) -> str:
    """base64-encode raw bytes for transmission inside a JSON line."""
    return base64.b64encode(data).decode("ascii")


def decode_payload(text: str) -> bytes:
    """Decode a base64 payload produced by :func:`encode_payload`."""
    if not isinstance(text, str):
        raise ProtocolError("payload must be a base64 string")
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except Exception as exc:  # binascii.Error, ValueError, UnicodeEncodeError
        raise ProtocolError(f"invalid base64 payload: {exc}") from exc


def chunk_path(storage_dir: str, name: str) -> str:
    """Safe join of storage dir and chunk name (blocks traversal)."""
    if (
        not name
        or name in (".", "..")
        or os.path.sep in name
        or "/" in name
        or "\\" in name
        or (os.path.altsep and os.path.altsep in name)
    ):
        raise ProtocolError(f"illegal chunk name: {name!r}")
    return os.path.join(storage_dir, name)
