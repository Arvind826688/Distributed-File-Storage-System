"""Client library for the distributed file system.

The client talks to the NameNode for metadata and to DataNodes for data.
A write splits the file into chunks and stores ``replication`` copies of
each chunk; a read fetches chunk 0..n-1 from the first live replica.
"""

from __future__ import annotations

import asyncio
import os

from .protocol import (
    CHUNK_SIZE,
    OP_DELETE,
    OP_GET_LAYOUT,
    OP_LIST,
    OP_PUT_BEGIN,
    OP_PUT_COMPLETE,
    OP_STATS,
    ProtocolError,
    decode_payload,
    encode_message,
    encode_payload,
    read_message,
)


class DFSClient:
    """Thin async client for the DFS cluster."""

    def __init__(self, namenode_host: str = "127.0.0.1", namenode_port: int = 7000):
        self.namenode_host = namenode_host
        self.namenode_port = namenode_port
        self.chunk_size = CHUNK_SIZE

    # ------------------------------------------------------------------
    # Low-level RPC
    # ------------------------------------------------------------------

    async def _rpc(self, host: str, port: int, request: dict) -> dict:
        """Send one request, read one response. Connection is per-call."""
        try:
            reader, writer = await asyncio.open_connection(host, port)
        except OSError as exc:
            raise ProtocolError(f"cannot connect to {host}:{port}: {exc}") from exc

        try:
            writer.write(encode_message(request))
            await writer.drain()
            response = await read_message(reader)
        except (ConnectionError, OSError) as exc:
            raise ProtocolError(f"connection to {host}:{port} failed: {exc}") from exc
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionResetError, OSError):
                pass

        if not response.get("ok"):
            raise DFSFileError(response.get("error", "unknown error"))
        return response

    async def _namenode_rpc(self, request: dict) -> dict:
        return await self._rpc(self.namenode_host, self.namenode_port, request)

    # ------------------------------------------------------------------
    # Write path
    # ------------------------------------------------------------------

    async def write_file(self, filename: str, data: bytes) -> dict:
        """Split *data* into chunks, replicate across DataNodes, commit."""
        if not filename:
            raise DFSFileError("filename must be non-empty")
        if not isinstance(data, (bytes, bytearray)):
            raise DFSFileError("data must be bytes")

        data = bytes(data)
        chunk_count = max(1, (len(data) + self.chunk_size - 1) // self.chunk_size)

        alloc = await self._namenode_rpc(
            {
                "op": OP_PUT_BEGIN,
                "filename": filename,
                "size": len(data),
                "chunk_count": chunk_count,
            }
        )

        try:
            for entry in alloc["layout"]:
                payload = encode_payload(self._chunk_slice(data, entry["chunk_index"]))
                stored = 0
                last_error = None
                for address in entry["replicas"]:
                    host, port = self._parse_address(address)
                    try:
                        await self._rpc(
                            host,
                            port,
                            {
                                "op": "store_chunk",
                                "file_id": alloc["file_id"],
                                "index": entry["chunk_index"],
                                "data": payload,
                            },
                        )
                        stored += 1
                    except (ProtocolError, DFSFileError) as exc:
                        last_error = exc
                if stored == 0:
                    raise DFSFileError(
                        f"failed to store chunk {entry['chunk_index']}: {last_error}"
                    )
        except Exception:
            # Best-effort abort: drop the half-written namespace entry so
            # a failed put does not leave a phantom file behind.
            await self._namenode_rpc({"op": "delete_file", "filename": filename})
            raise

        return await self._namenode_rpc({"op": "put_complete", "filename": filename})

    @staticmethod
    def _chunk_slice(data: bytes, index: int) -> bytes:
        start = index * CHUNK_SIZE
        end = start + CHUNK_SIZE
        return data[start:end]

    @staticmethod
    def _parse_address(address: str) -> tuple:
        host, _, port = address.rpartition(":")
        if not host or not port.isdigit():
            raise DFSFileError(f"malformed datanode address: {address!r}")
        return host, int(port)

    # ------------------------------------------------------------------
    # Read path
    # ------------------------------------------------------------------

    async def read_file(self, filename: str) -> bytes:
        """Fetch every chunk of *filename* from the first live replica."""
        meta = await self._namenode_rpc({"op": OP_GET_LAYOUT, "filename": filename})

        parts = []
        for entry in meta["layout"]:
            data = None
            last_error = None
            for address in entry["replicas"]:
                host, port = self._parse_address(address)
                try:
                    response = await self._rpc(
                        host,
                        port,
                        {
                            "op": "fetch_chunk",
                            "file_id": meta["file_id"],
                            "index": entry["chunk_index"],
                        },
                    )
                    data = decode_payload(response["data"])
                    break
                except (ProtocolError, DFSFileError) as exc:
                    last_error = exc
            if data is None:
                raise DFSFileError(
                    f"all replicas failed for chunk {entry['chunk_index']}: {last_error}"
                )
            parts.append(data)

        return b"".join(parts)

    # ------------------------------------------------------------------
    # Metadata helpers
    # ------------------------------------------------------------------

    async def list_files(self) -> list:
        response = await self._namenode_rpc({"op": OP_LIST})
        return response["files"]

    async def delete_file(self, filename: str) -> dict:
        response = await self._namenode_rpc({"op": OP_DELETE, "filename": filename})
        # Best-effort cleanup of the chunks on their replicas.
        for orphan in response.get("orphan_chunks", []):
            host, port = self._parse_address(orphan["node"])
            file_id, index = orphan["chunk_id"].rpartition(":")[0], int(
                orphan["chunk_id"].rpartition(":")[2]
            )
            try:
                await self._rpc(
                    host, port, {"op": "delete_chunk", "file_id": file_id, "index": index}
                )
            except (ProtocolError, DFSFileError):
                pass  # chunks may already be gone; deletion is idempotent
        return response

    async def stats(self) -> dict:
        return await self._namenode_rpc({"op": OP_STATS})


class DFSFileError(Exception):
    """Raised when a client operation fails at the semantic level."""
