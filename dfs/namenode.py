"""NameNode: the metadata leader of the distributed file system.

Responsibilities:
    - Own the namespace: file name -> ordered chunk list.
    - Own the block placement policy: which DataNode replicas hold a chunk.
    - Track live DataNodes via periodic heartbeats and expire stale ones.

The NameNode never stores file data; it only stores metadata (in memory,
persisted as JSON on disk so it survives restarts).
"""

from __future__ import annotations

import asyncio
import json
import os
import time
import uuid

from .protocol import (
    MAX_LINE,
    OP_DELETE,
    OP_FILE_EXISTS,
    OP_GET_LAYOUT,
    OP_LIST,
    OP_PUT_BEGIN,
    OP_PUT_COMPLETE,
    OP_STATS,
    DFSRequestError,
    ProtocolError,
    encode_message,
    read_message,
)


class DataNodeInfo:
    """Registration record for one DataNode server."""

    def __init__(self, node_id: str, host: str, port: int, capacity: int = 0):
        self.node_id = node_id
        self.host = host
        self.port = port
        self.capacity = capacity
        self.last_heartbeat = time.time()

    def to_dict(self) -> dict:
        return {
            "node_id": self.node_id,
            "host": self.host,
            "port": self.port,
            "capacity": self.capacity,
            "last_heartbeat": self.last_heartbeat,
        }

    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"

    def is_live(self, heartbeat_timeout: float, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return (now - self.last_heartbeat) <= heartbeat_timeout


class NameNode:
    """Metadata leader. See module docstring for responsibilities."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 7000,
        replication: int = 2,
        heartbeat_timeout: float = 15.0,
        metadata_path: str | None = None,
    ):
        if replication < 1:
            raise ValueError("replication must be >= 1")

        self.host = host
        self.port = port
        self.replication = replication
        self.heartbeat_timeout = heartbeat_timeout
        self.metadata_path = metadata_path

        # file name -> {"chunks": [chunk_id, ...], "size": int}
        self._files: dict = {}
        # chunk_id -> [DataNodeInfo, ...] replicas
        self._block_map: dict = {}
        # node_id -> DataNodeInfo
        self._datanodes: dict = {}
        self._server: asyncio.AbstractServer | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        self._load_metadata()
        self._server = await asyncio.start_server(
            self._handle_client, self.host, self.port, limit=MAX_LINE
        )

    async def serve_forever(self) -> None:
        async with self._server:
            await self._server.serve_forever()

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        self._save_metadata()

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, *exc) -> None:
        await self.stop()

    # ------------------------------------------------------------------
    # Metadata persistence
    # ------------------------------------------------------------------

    def _load_metadata(self) -> None:
        if self.metadata_path is None or not os.path.exists(self.metadata_path):
            return
        try:
            with open(self.metadata_path, "r", encoding="utf-8") as fh:
                snapshot = json.load(fh)
            self._files = snapshot.get("files", {})
        except (OSError, json.JSONDecodeError, TypeError):
            # A corrupt metadata file must not prevent startup; the
            # DataNodes still hold their chunks but the namespace starts
            # empty, which is the safe failure mode.
            self._files = {}

    def _save_metadata(self) -> None:
        if self.metadata_path is None:
            return
        snapshot = {"files": self._files}
        tmp = self.metadata_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(snapshot, fh)
            os.replace(tmp, self.metadata_path)
        except OSError:
            pass  # metadata flush is best-effort on shutdown

    # ------------------------------------------------------------------
    # DataNode registry
    # ------------------------------------------------------------------

    def register_datanode(
        self, node_id: str, host: str, port: int, capacity: int = 0
    ) -> dict:
        node = self._datanodes.get(node_id)
        if node is None:
            node = DataNodeInfo(node_id, host, port, capacity)
            self._datanodes[node_id] = node
        else:
            node.host, node.port, node.capacity = host, port, capacity
            node.last_heartbeat = time.time()
        return {"ok": True, "node_id": node.node_id, "address": node.address}

    def heartbeat(self, node_id: str) -> dict:
        node = self._datanodes.get(node_id)
        if node is None:
            raise DFSRequestError(f"unknown datanode: {node_id}")
        node.last_heartbeat = time.time()
        return {"ok": True}

    def live_datanodes(self) -> list:
        """Return live DataNodes sorted by node id (deterministic order)."""
        live = [
            n
            for n in self._datanodes.values()
            if n.is_live(self.heartbeat_timeout)
        ]
        return sorted(live, key=lambda n: n.node_id)

    # ------------------------------------------------------------------
    # Namespace operations
    # ------------------------------------------------------------------

    def put_begin(self, filename: str, size: int, chunk_count: int) -> dict:
        """Allocate a file id and choose replica nodes for every chunk."""
        if not filename or not isinstance(filename, str):
            raise DFSRequestError("filename must be a non-empty string")
        if size < 0 or chunk_count < 1:
            raise DFSRequestError("size must be >= 0 and chunk_count >= 1")

        live = self.live_datanodes()
        if len(live) < self.replication:
            raise DFSRequestError(
                f"need {self.replication} live datanodes, have {len(live)}"
            )

        file_id = uuid.uuid4().hex[:16]
        layout = self._place_chunks(chunk_count, live)

        chunk_ids = []
        layout_records = []
        for chunk, nodes in layout:
            cid = f"{file_id}:{chunk}"
            self._block_map[cid] = nodes
            chunk_ids.append(cid)
            layout_records.append(
                {
                    "chunk_index": chunk,
                    "chunk_id": cid,
                    "replicas": [n.address for n in nodes],
                }
            )

        self._files[filename] = {
            "file_id": file_id,
            "size": size,
            "chunks": chunk_ids,
        }

        return {"ok": True, "file_id": file_id, "layout": layout_records}

    def put_begin_ex(
        self, filename: str, size: int, chunk_count: int, replication: int = 0
    ) -> dict:
        """Like :meth:`put_begin` but with an optional per-write replication.

        ``replication`` of 0 (the default) means "use the NameNode default".
        The requested factor is clamped to the number of live DataNodes so a
        small cluster never fails only because the requested factor is high.
        """
        if not isinstance(replication, int) or replication < 0:
            raise DFSRequestError("replication must be a non-negative integer")

        live = self.live_datanodes()
        effective = self.replication if replication == 0 else replication
        effective = max(1, min(effective, max(len(live), 1)))

        if not filename or not isinstance(filename, str):
            raise DFSRequestError("filename must be a non-empty string")
        if size < 0 or chunk_count < 1:
            raise DFSRequestError("size must be >= 0 and chunk_count >= 1")
        if len(live) < effective:
            raise DFSRequestError(
                f"need {effective} live datanodes, have {len(live)}"
            )

        file_id = uuid.uuid4().hex[:16]
        layout = self._place_chunks_with_factor(chunk_count, live, effective)

        chunk_ids = []
        layout_records = []
        for chunk, nodes in layout:
            cid = f"{file_id}:{chunk}"
            self._block_map[cid] = nodes
            chunk_ids.append(cid)
            layout_records.append(
                {
                    "chunk_index": chunk,
                    "chunk_id": cid,
                    "replicas": [n.address for n in nodes],
                }
            )

        self._files[filename] = {
            "file_id": file_id,
            "size": size,
            "chunks": chunk_ids,
        }

        return {"ok": True, "file_id": file_id, "layout": layout_records}

    def _place_chunks(self, chunk_count: int, live: list) -> list:
        """Round-robin placement with deterministic ordering.

        For chunk *i* the replica set starts at position ``i % len(live)``
        and wraps, spreading load evenly while keeping every chunk on
        ``replication`` distinct nodes.
        """
        return self._place_chunks_with_factor(chunk_count, live, self.replication)

    def _place_chunks_with_factor(
        self, chunk_count: int, live: list, replication: int
    ) -> list:
        """Round-robin placement with an explicit replication factor."""
        layout = []
        for index in range(chunk_count):
            nodes = []
            for offset in range(min(replication, len(live))):
                nodes.append(live[(index + offset) % len(live)])
            layout.append((index, nodes))
        return layout

    def put_complete(self, filename: str) -> dict:
        entry = self._files.get(filename)
        if entry is None:
            raise DFSRequestError(f"unknown file: {filename}")
        entry["committed"] = True
        self._save_metadata()
        return {"ok": True, "file": filename, "chunks": len(entry["chunks"])}

    def get_layout(self, filename: str) -> dict:
        entry = self._files.get(filename)
        if entry is None:
            raise DFSRequestError(f"unknown file: {filename}")

        layout = []
        for index, chunk in enumerate(entry["chunks"]):
            replicas = self._block_map.get(chunk, [])
            layout.append(
                {
                    "chunk_index": index,
                    "chunk_id": chunk,
                    "replicas": [n.address for n in replicas],
                }
            )
        return {
            "ok": True,
            "file": filename,
            "file_id": entry["file_id"],
            "size": entry["size"],
            "layout": layout,
        }

    def list_files(self) -> dict:
        files = [
            {
                "name": name,
                "size": entry["size"],
                "chunks": len(entry["chunks"]),
            }
            for name, entry in sorted(self._files.items())
        ]
        return {"ok": True, "files": files}

    def file_exists(self, filename: str) -> dict:
        """Return whether *filename* is present in the namespace."""
        entry = self._files.get(filename)
        if entry is None:
            return {"ok": True, "file": filename, "exists": False}
        return {
            "ok": True,
            "file": filename,
            "exists": True,
            "size": entry["size"],
            "chunks": len(entry["chunks"]),
        }

    def delete_file(self, filename: str) -> dict:
        entry = self._files.pop(filename, None)
        if entry is None:
            raise DFSRequestError(f"unknown file: {filename}")

        removed = []
        for chunk in entry["chunks"]:
            nodes = self._block_map.pop(chunk, [])
            for node in nodes:
                removed.append((node, chunk))

        self._save_metadata()
        return {
            "ok": True,
            "file": filename,
            "orphan_chunks": [
                {"node": n.address, "chunk_id": c} for n, c in removed
            ],
        }

    def stats(self) -> dict:
        live = self.live_datanodes()
        return {
            "ok": True,
            "files": len(self._files),
            "datanodes_total": len(self._datanodes),
            "datanodes_live": len(live),
            "blocks": len(self._block_map),
            "replication": self.replication,
        }

    # ------------------------------------------------------------------
    # Request dispatch
    # ------------------------------------------------------------------

    def dispatch(self, request: dict) -> dict:
        """Execute a decoded request dict and return the response dict."""
        op = request.get("op")
        try:
            if op == OP_PUT_BEGIN:
                return self.put_begin(
                    request.get("filename"), request.get("size", 0),
                    request.get("chunk_count", 1),
                )
            if op == "put_begin_ex":
                return self.put_begin_ex(
                    request.get("filename"), request.get("size", 0),
                    request.get("chunk_count", 1),
                    request.get("replication", 0),
                )
            if op == OP_PUT_COMPLETE:
                return self.put_complete(request.get("filename"))
            if op == OP_GET_LAYOUT:
                return self.get_layout(request.get("filename"))
            if op == OP_LIST:
                return self.list_files()
            if op == OP_FILE_EXISTS:
                return self.file_exists(request.get("filename"))
            if op == OP_DELETE:
                return self.delete_file(request.get("filename"))
            if op == OP_STATS:
                return self.stats()
            if op == "register_datanode":
                return self.register_datanode(
                    request.get("node_id"), request.get("host", "127.0.0.1"),
                    request.get("port", 0), request.get("capacity", 0),
                )
            if op == "heartbeat":
                return self.heartbeat(request.get("node_id"))
            raise ProtocolError(f"unknown namenode op: {op!r}")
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
