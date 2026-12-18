# Spec — Data (spec-data)

Data model, on-disk formats, persistence semantics, and integrity guarantees
of the DFS.

## 1. Namespace model

In-memory dictionary on the NameNode, persisted as JSON:

```python
# filename -> entry
{
    "hello.txt": {
        "file_id": "e3b0c44298fc1c14",       # uuid4().hex[:16]
        "size": 78,                            # bytes as reported at put_begin
        "chunks": ["e3b0c44298fc1c14:0", ...], # ordered chunk ids
        # "committed": true                    # set by put_complete
    }
}
```

- **Keyed by filename** (client-visible). Overwrite-by-same-name is not a
  special path: `put_begin` simply creates a new entry under that name.
- **`committed` flag** is written by `put_complete`; reads do not check it
  (a failed write deletes its entry instead — rollback, see
  [spec-errors.md](spec-errors.md)).

## 2. Chunk identity & naming

| Concept | Value | Where |
|---|---|---|
| Chunk id | `"{file_id}:{index}"` e.g. `e3b0c44298fc1c14:0` | wire, block map |
| Chunk file name | `"{file_id}.{index}.chunk"` e.g. `e3b0c44298fc1c14.0.chunk` | DataNode disk |
| Block map | `chunk_id -> [DataNodeInfo, ...]` replicas in placement order | NameNode memory |

`chunk_path()` (in `dfs/protocol.py`) is the security boundary for on-disk
names: it rejects empty names, `.`, `..`, any path separators — blocking
traversal. See [security.md](security.md) §Filesystem.

## 3. Chunk payload

- **Logical size**: 1 MiB (`CHUNK_SIZE`); the last chunk of a file is whatever
  remains. An empty file is a single zero-byte chunk (`max(1, ceil(n/size))`).
- **On the wire**: base64 string inside the JSON line — binary-safe in a
  line-delimited text protocol.
- **On disk**: raw bytes, written to `name.chunk.tmp` then atomically
  renamed to `name.chunk` (`os.replace` is atomic on POSIX and Windows).

## 4. Persistence semantics

### What is persisted
Only the **namespace** (`{"files": {name: entry}}`), never chunk data
(DataNodes are the source of truth for bytes) and never the block map
(recomputed from live DataNodes; replicas are re-placed on restart).

### When it is persisted
| Event | Persistence action |
|---|---|
| `put_complete` | snapshot written |
| `delete_file` | snapshot written |
| NameNode `stop()` | snapshot written (best-effort) |

### How
Write-to-temp + `os.replace` under `metadata_path` — a crash mid-write cannot
corrupt the previous snapshot.

### Failure mode
A corrupt/unreadable metadata file logs a warning and **starts with an empty
namespace**. This is deliberate (see [decisions.md](decisions.md) ADR-5):
DataNodes still hold bytes; pretending the namespace is empty is safe,
whereas refusing to start helps no one in this educational setting.

### Consequence (documented limitation)
Chunks written by a previous incarnation become unreachable *orphans* after a
namespace reset — disk garbage, not a correctness hazard. DataNodes hold no
interpretation of their files; cleanup is manual. Re-replication/planner work
on the [roadmap](roadmap.md) does not change this.

## 5. Data flow diagrams

### Write (happy path)
```mermaid
sequenceDiagram
    participant C as Client
    participant N as NameNode
    participant D as DataNodes (RF nodes)
    C->>N: put_begin_ex(filename, size, chunks, replication)
    N-->>C: file_id + layout [chunk -> replicas]
    loop each chunk
        C->>D: store_chunk(file_id, index, data)
        D-->>C: ok
    end
    C->>N: put_complete(filename)
    N-->>C: ok (snapshot persisted)
```

### Read (failover + repair)
```mermaid
sequenceDiagram
    participant C as Client
    participant N as NameNode
    participant D1 as First replica
    participant D2 as Second replica
    C->>N: get_layout(filename)
    N-->>C: file_id + layout
    C->>D1: fetch_chunk (times out / refused)
    C->>D2: fetch_chunk
    D2-->>C: chunk bytes
    C->>D1: store_chunk (read repair, best-effort)
    C->>C: join chunks -> return bytes
```

## 6. Integrity & limits

| Concern | Guarantee |
|---|---|
| Chunk atomicity | temp + rename; no partial chunk is ever visible |
| No tmp litter | `.tmp` files always renamed or removed (unit-tested) |
| Wire overrun | 16 MiB `MAX_LINE` guard on all readers; `asyncio` stream `limit=MAX_LINE` |
| Payload validity | base64 decode validated (`validate=True`) server-side |
| Directory listing | `chunk_stats` counts only `*.chunk` files |

Checksums are **not** part of the protocol (see [roadmap.md](roadmap.md)
candidate and [decisions.md](decisions.md) ADR-8 for the trade-off).

## 7. Retention & deletion

`delete_file` removes the namespace entry immediately and hands the client the
orphan list; the client then sends `delete_chunk` to each replica
(idempotent — deleting a missing chunk succeeds). Chunks on dead DataNodes are
cleaned when the node returns and a future delete/repair touches them, or
manually. There is no garbage collector by design (scope, see [plan.md](plan.md) §2).
