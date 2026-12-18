"""DataNode: chunk storage server of the distributed file system.

Each DataNode owns a local directory ("storage dir") where chunks are kept
as individual files. It registers with the NameNode, sends periodic
heartbeats, and serves three data operations:

    store_chunk   -> write (or overwrite) a chunk
    fetch_chunk   -> read a chunk back
    delete_chunk  -> remove a chunk
    ping          -> health check
"""

from __future__ import annotations

import asyncio
import os

from .protocol import (
    MAX_LINE,
    OP_DELETE_CHUNK,
    OP_CHUNK_STATS,
    OP_FETCH,
    OP_PING,
    OP_STORE,
    DFSRequestError,
    ProtocolError,
    chunk_id,
    chunk_name,
    chunk_path,
    decode_payload,
    encode_message,
    encode_payload,
    read_message,
)


class DataNode:
    """Storage server holding chunks for the cluster."""

    def __init__(
        self,
        node_id: str,
        host: str = "127.0.0.1",
        port: int = 7100,
        storage_dir: str = "data",
        namenode_host: str = "127.0.0.1",
        namenode_port: int = 7000,
        heartbeat_interval: float = 5.0,
    ):
        self.node_id = node_id
        self.host = host
        self.port = port
        self.storage_dir = storage_dir
        self.namenode_host = namenode_host
        self.namenode_port = namenode_port
        self.heartbeat_interval = heartbeat_interval

        self._server: asyncio.AbstractServer | None = None
        self._heartbeat_task: asyncio.Task | None = None
        self._registered = asyncio.Event()

        os.makedirs(self.storage_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        self._server = await asyncio.start_server(
            self._handle_client, self.host, self.port, limit=MAX_LINE
        )
        # Resolve the actual bound address so ephemeral ports (port=0) are
        # advertised correctly when registering with the NameNode.
        sock_host, sock_port = self._server.sockets[0].getsockname()[:2]
        self.port = sock_port
        if self.host in ("0.0.0.0", "::", ""):
            self.host = "127.0.0.1"
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

    async def serve_forever(self) -> None:
        async with self._server:
            await self._server.serve_forever()

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        if self._heartbeat_task is not None:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
            self._heartbeat_task = None

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, *exc) -> None:
        await self.stop()

    # ------------------------------------------------------------------
    # Registration + heartbeats
    # ------------------------------------------------------------------

    async def register(self) -> bool:
        """Register with the NameNode. Returns True on success."""
        try:
            reader, writer = await asyncio.open_connection(
                self.namenode_host, self.namenode_port, limit=MAX_LINE
            )
        except OSError:
            return False

        try:
            writer.write(
                encode_message(
                    {
                        "op": "register_datanode",
                        "node_id": self.node_id,
                        "host": self.host,
                        "port": self.port,
                    }
                )
            )
            await writer.drain()
            response = await read_message(reader)
            return bool(response.get("ok"))
        except (ProtocolError, ConnectionError, OSError):
            return False
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionResetError, OSError):
                pass

    async def _heartbeat_loop(self) -> None:
        """Register once, then send heartbeats forever."""
        while not self._registered.is_set():
            if await self.register():
                self._registered.set()
            else:
                await asyncio.sleep(1.0)

        while True:
            await asyncio.sleep(self.heartbeat_interval)
            await self._send_heartbeat()

    async def _send_heartbeat(self) -> None:
        try:
            reader, writer = await asyncio.open_connection(
                self.namenode_host, self.namenode_port, limit=MAX_LINE
            )
        except OSError:
            self._registered.clear()
            return

        try:
            writer.write(encode_message({"op": "heartbeat", "node_id": self.node_id}))
            await writer.drain()
            response = await read_message(reader)
            if not response.get("ok"):
                self._registered.clear()
        except (ProtocolError, ConnectionError, OSError):
            self._registered.clear()
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionResetError, OSError):
                pass

    # ------------------------------------------------------------------
    # Storage operations (pure, synchronous; unit-testable)
    # ------------------------------------------------------------------

    def store_chunk(self, file_id: str, index: int, data: bytes) -> dict:
        if not isinstance(file_id, str) or not file_id:
            raise DFSRequestError("file_id must be a non-empty string")
        if index < 0:
            raise DFSRequestError("chunk index must be >= 0")

        name = chunk_name(file_id, index)
        path = chunk_path(self.storage_dir, name)
        tmp = path + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)  # atomic on POSIX and Windows

        return {
            "ok": True,
            "chunk_id": chunk_id(file_id, index),
            "size": len(data),
        }

    def fetch_chunk(self, file_id: str, index: int) -> dict:
        path = chunk_path(self.storage_dir, chunk_name(file_id, index))
        if not os.path.exists(path):
            raise DFSRequestError(f"chunk not found: {file_id}:{index}")

        with open(path, "rb") as fh:
            data = fh.read()

        return {
            "ok": True,
            "chunk_id": chunk_id(file_id, index),
            "data": encode_payload(data),
            "size": len(data),
        }

    def delete_chunk(self, file_id: str, index: int) -> dict:
        path = chunk_path(self.storage_dir, chunk_name(file_id, index))
        if not os.path.exists(path):
            # Deleting a missing chunk is idempotent success.
            return {"ok": True, "chunk_id": chunk_id(file_id, index), "existed": False}

        os.remove(path)
        return {"ok": True, "chunk_id": chunk_id(file_id, index), "existed": True}

    def chunk_stats(self) -> dict:
        count = 0
        total = 0
        for entry in os.listdir(self.storage_dir):
            if entry.endswith(".chunk"):
                count += 1
                total += os.path.getsize(os.path.join(self.storage_dir, entry))
        return {"ok": True, "chunks": count, "bytes": total}

    # ------------------------------------------------------------------
    # Request dispatch
    # ------------------------------------------------------------------

    def dispatch(self, request: dict) -> dict:
        op = request.get("op")
        try:
            if op == OP_STORE:
                try:
                    data = decode_payload(request.get("data"))
                except ProtocolError as exc:
                    raise DFSRequestError(str(exc))
                return self.store_chunk(
                    request.get("file_id"), request.get("index", -1), data
                )
            if op == OP_FETCH:
                return self.fetch_chunk(request.get("file_id"), request.get("index", -1))
            if op == OP_DELETE_CHUNK:
                return self.delete_chunk(request.get("file_id"), request.get("index", -1))
            if op == OP_PING:
                return {"ok": True, "node_id": self.node_id}
            if op == OP_CHUNK_STATS:
                return self.chunk_stats()
            if op is None:
                raise ProtocolError("missing op")
            raise ProtocolError(f"unknown datanode op: {op!r}")
        except DFSRequestError as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------
    # Networking
    # ------------------------------------------------------------------

    async def _handle_client(self, reader, writer) -> None:
        try:
            while True:
                try:
                    request = await read_message(reader)
                except ProtocolError:
                    break
                response = self.dispatch(request)
                writer.write(encode_message(response))
                await writer.drain()
        except (ConnectionResetError, BrokenPipeError, OSError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionResetError, OSError):
                pass
