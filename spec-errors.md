# Spec — Errors (spec-errors)

The error model: exception taxonomy, wire-level error contract, failure
handling per layer, and recovery semantics.

## 1. Exception taxonomy (library surface)

| Exception | Layer | Meaning | Raised by |
|---|---|---|---|
| `dfs.protocol.ProtocolError` | transport/framing | malformed JSON, oversized line, bad base64, illegal chunk name, connection closed mid-message | `read_message`, `decode_payload`, `chunk_path`, client `_rpc` (connect failures) |
| `dfs.protocol.DFSRequestError` | semantic (server-side) | well-formed request that violates semantics | NameNode/DataNode handlers; converted to `{"ok": false}` at dispatch |
| `dfs.client.DFSFileError` | semantic (client-side) | operation failed (server error propagated, all replicas lost, bad arguments) | client methods |

Layering rule: `ProtocolError` ⇒ the connection is untrustworthy (close it);
`DFSRequestError`/`DFSFileError` ⇒ the connection is fine, the request wasn't.

## 2. Wire error contract

Semantic errors travel as data, never as connection state:

```json
{"ok": false, "error": "need 2 live datanodes, have 1"}
```

- The `error` string is human-readable and assertion-covered in tests
  ([spec-visual.md](spec-visual.md) §4).
- Unknown op (protocol fault) raises `ProtocolError` server-side → the
  connection closes. This distinction is deliberate
  ([decisions.md](decisions.md) ADR-2): a client that speaks gibberish cannot
  be helpfully answered.

## 3. Failure handling per component

### NameNode
| Failure | Handling |
|---|---|
| Corrupt metadata file at startup | log warning, start with empty namespace (safe mode) — [spec-data.md](spec-data.md) §4 |
| Metadata write failure at shutdown | swallowed (best-effort), logged |
| `register_datanode` re-registration | updates host/port/capacity, refreshes heartbeat (idempotent) |
| Heartbeat from unknown node | `{"ok": false, "error": "unknown datanode: ..."}` |
| Client connection resets mid-request | caught at the connection layer; other clients unaffected |

### DataNode
| Failure | Handling |
|---|---|
| `fetch_chunk` for missing chunk | `DFSRequestError` → `{"ok": false, "error": "chunk not found: ..."}` |
| `store_chunk` with bad base64 | `DFSRequestError` (protocol-level decode error mapped to semantic error at dispatch) |
| `store_chunk` with negative index / empty file_id | `DFSRequestError` |
| NameNode unreachable at registration | retry every 1 s forever (`_heartbeat_loop`) |
| Heartbeat transport error | clear registered flag, resume registration retries |
| Disk write error | exception escapes session → connection closes (operator sees traceback) |

### Client
| Failure | Handling |
|---|---|
| NameNode unreachable | `ProtocolError` wrapping the OSError with host:port |
| Chunk stored on 0 replicas | `DFSFileError` naming the chunk + last error; **rollback** (`delete_file`) removes the phantom namespace entry |
| All replicas of a chunk lost | `DFSFileError` after trying every replica |
| Read hits non-first replica | succeeds + triggers read repair (not an error) |
| `delete_chunk` on gone replica | swallowed (idempotent semantics) |
| Non-bytes `data` argument | `DFSFileError` before any network I/O |

## 4. Failure-injection coverage (tests)

The integration suite creates real failures and asserts recovery:

| Scenario | Test |
|---|---|
| DataNode stopped after write | `test_read_survives_datanode_failure` |
| All DataNodes stopped before write | `test_failed_put_leaves_no_phantom_file` |
| Chunk file deleted behind the server | `test_read_repairs_missing_replicas` |
| Stale heartbeat expiry | `test_stale_datanode_expires` (unit) |
| Malformed base64 over the wire | `test_dispatch_store_with_bad_base64` |

## 5. Recovery semantics

- **Failed write** → namespace rolled back; orphan chunks (if any replica got
  bytes before failure) are unreferenced garbage, cleaned on overwrite of the
  same chunk name or manually. Documented, acceptable.
- **Lost replica** → transparent at read time (failover + repair); at REST it
  stays lost until background re-replication ships ([roadmap.md](roadmap.md)).
- **NameNode crash** → restart loads last snapshot; uncommitted writes since
  the snapshot are forgotten (consistent with the rollback model).
- **DataNode crash** → heartbeat expiry removes it from placement; restart
  rejoins and its old chunks remain valid (names are content-addressed by
  file_id+index, not by node).

## 6. Error-message change policy

Messages are part of the tested interface. Wording may change only together
with the asserting tests, in the same commit; removal of an error *condition*
is a behavior change and goes through [changelog.md](changelog.md).
