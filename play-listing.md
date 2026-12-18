# Play Listing — Hands-on Scenarios

Guided, self-verifying scenarios for learning and exercising DFS. Each play
lists: goal, prerequisites, steps, expected observable outcome, and the test
that automates the same behavior (so you can trust the expectation).

## Play 1 — First contact: the 60-second cluster

- **Goal:** see a distributed system work end-to-end.
- **Prereq:** Python 3.10+, repo cloned or `pip install .`.
- **Steps:**
  1. `python -m dfs.demo`
  2. Watch: three files written (1, 1, 3 chunks), namespace table, SHA-256
     read-back check, cluster stats.
- **Expected:** final lines `read-back hello.txt: sha256 OK` and
  `cluster: 3 live datanodes, 3 files, 5 blocks`.
- **Why 5 blocks?** hello.txt + binary.bin are 1 chunk each; big.bin is 3 → 5
  total placements, each replicated ×2 = 10 physical chunk files across
  DataNodes.
- **Automated by:** CI "Demo cluster smoke run" step.
- **Concepts hit:** chunking, replication, layout, atomic teardown.

## Play 2 — Watch replication actually happen

- **Goal:** verify every chunk has 2 physical copies.
- **Steps:**
  1. In a Python shell, boot `NameNode(replication=2)` + 3 DataNodes (see
     [spec-start.md](spec-start.md) §4).
  2. `await client.write_file("f.bin", os.urandom(2 * 1024 * 1024 + 5))`
  3. `await client.stats()` → note `blocks`.
  4. List each DataNode's `storage_dir`: count `*.chunk` files.
- **Expected:** `blocks == 3`; each DataNode holds ~2 chunk files; no chunk
  name appears twice on the same node (placement guarantees distinct nodes
  per chunk).
- **Automated by:** `tests/test_integration.py::test_replicas_are_distinct_nodes`,
  `tests/test_datanode.py::test_chunk_stats_counts_only_chunks`.

## Play 3 — Kill a DataNode mid-life (failover)

- **Goal:** read succeeds with a server dead.
- **Steps:**
  1. Write `resilient.txt` (RF=2, 3 nodes).
  2. `await dn_i.stop()` on the node holding the chunk's first replica (check
     `get_layout("resilient.txt")["layout"][0]["replicas"][0]`).
  3. `await client.read_file("resilient.txt")` → bytes return.
- **Expected:** identical bytes; read used replica #2; and (bonus) the stopped
  node's copy was re-stored via read repair — restart the node and its
  storage dir contains the chunk again.
- **Automated by:** `test_read_survives_datanode_failure`,
  `tests/test_features_integration.py::test_read_repairs_missing_replicas`.
- **Concepts hit:** failover, read repair, liveness.

## Play 4 — Per-write replication: cheap vs. critical

- **Goal:** feel the clamp and the durability knob.
- **Steps:**
  1. 2-node cluster. `await client.write_file("critical.bin", b"keep",
     replication=3)` → layout shows **2** replicas (clamped, ADR-6).
  2. `await client.write_file("temp.bin", b"scratch", replication=1)` →
     layout shows **1** replica.
  3. `await client.file_exists("critical.bin")` → `True`.
- **Expected:** clamp is silent but documented; RF=1 write is one node's
  single file.
- **Automated by:** `tests/test_features.py::test_put_begin_ex_clamps_to_live_cluster_count`,
  `tests/test_features_integration.py::test_write_with_per_write_replication_one`.

## Play 5 — Failed writes leave no ghosts

- **Goal:** observe rollback.
- **Steps:**
  1. 3-node cluster; write `doomed.txt` normally (works).
  2. Stop **all** DataNodes; try `write_file("phantom.txt", b"x")`.
  3. Catch `DFSFileError`; then `await client.list_files()`.
- **Expected:** error names the chunk + cause; namespace contains
  `doomed.txt` but **no** `phantom.txt`.
- **Automated by:** `test_failed_put_leaves_no_phantom_file`.
- **Concepts hit:** rollback, write-path error contract ([spec-errors.md](spec-errors.md) §3).

## Play 6 — Speak the protocol by hand

- **Goal:** prove the wire format is greppable.
- **Steps:**
  1. Start NameNode: `python -c "import asyncio; from dfs.namenode import NameNode; async def m(): n=NameNode(port=7000); await n.start(); await n.serve_forever(); asyncio.run(m())"`.
  2. `printf '{"op":"stats"}\n' | nc 127.0.0.1 7000`
- **Expected:** one JSON line back:
  `{"ok":true,"files":0,"datanodes_total":0,...}`.
  Now try `{"op":"bogus"}` → connection closes (ADR-2).
- **Concepts hit:** JSON-line protocol, ok/envelope, protocol-vs-semantic errors.

## Play 7 — Liveness & expiry

- **Goal:** watch a stale node leave placement.
- **Steps:**
  1. NameNode with `heartbeat_timeout=2.0`; 2 DataNodes; write a file.
  2. Stop one DataNode's *heartbeat* path (or wait out the timeout after
     killing the process).
  3. `await client.stats()` → `datanodes_live` drops; new writes place on the
     survivor only (RF clamps to 1).
  4. Restart the DataNode → it re-registers, counts recover.
- **Automated by:** `test_stale_datanode_expires` (unit, time-shifted);
  integration harness avoids real sleeps by design.
- **Concepts hit:** heartbeats, expiry, auto-rejoin.

## Play 8 — Persistence across restart

- **Goal:** namespace survives; placement is recomputed.
- **Steps:**
  1. NameNode with `metadata_path="meta.json"`; write files; stop.
  2. Inspect `meta.json` (names, sizes, chunk ids — see
     [spec-data.md](spec-data.md) §1).
  3. Restart NameNode with the same path; `list_files()` → same entries;
     `get_layout()` → fresh replica addresses (block map is not persisted).
- **Expected:** bytes on DataNodes are still valid (names are id-based);
  reads work.
- **Concepts hit:** metadata/chunk separation, orphan semantics.

## Play 9 — Contributor onboarding path

- **Goal:** from clone to first PR-shaped change.
- **Steps:**
  1. Plays 1–3. 2. Read [plan.md](plan.md) (scope) + [decisions.md](decisions.md).
  3. `pytest -v && flake8 dfs/ tests/ --max-line-length=100`.
  4. Pick a [roadmap.md](roadmap.md) item or a spec gap; follow
     [commits.md](commits.md); propose ADR if architectural
     ([decisions.md](decisions.md) §ADR-9 shows the format).
- **Exit criteria:** CI green on your branch ([spec-ci.md](spec-ci.md)).
