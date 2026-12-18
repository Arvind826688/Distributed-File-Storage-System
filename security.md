# Security (security.md)

Security posture, threat model, and the boundaries users must respect. Written
for the project's declared nature: an **educational, trust-the-network**
file system. Read this before exposing anything beyond localhost.

## 1. Security stance (plain statement)

DFS implements **no authentication, authorization, or encryption**. Any
process that can reach a NameNode port can read/write/delete the namespace;
any process that can reach a DataNode port can store/fetch/delete any chunk by
id. This is a deliberate scope decision ([plan.md](plan.md) §2,
[decisions.md](decisions.md) ADR-3) — the project teaches replication and
failover, not access control. HDFS itself layers permissions/Kerberos/TLS *on
top of* the block architecture this project mirrors; those layers are exactly
what remain out of scope.

## 2. Threat model (STRIDE-lite)

| Threat | Vector | Status | Mitigation / boundary |
|---|---|---|---|
| Spoofing | anyone can `register_datanode` as any id; any client can claim any username-like filename | **Accepted** (out of scope) | run on localhost/trusted LAN only |
| Tampering | chunk bytes modified on a DataNode disk | **Accepted** | no checksums yet (see §5); replicas not compared |
| Repudiation | no audit log of who did what | **Accepted** | console logs are operational, not forensic |
| Information disclosure | chunk contents readable by anyone with port access; no TLS — traffic is plaintext JSON | **Accepted** | localhost/LAN trust boundary; do not store secrets (see [privacy-policy.md](privacy-policy.md)) |
| Denial of service | 16 MiB line guard; 1 MiB chunks; asyncio stream limit aligned | **Partially mitigated** | a slow/bad client can still hold a session thread; acceptable at educational scale |
| Elevation of privilege | not applicable (no roles) | n/a | — |

## 3. Filesystem attack surface (the real hardening done)

The DataNode writes attacker-influenced names to disk. Controls implemented
and unit-tested:

1. `chunk_path()` rejects: empty, `.`/`..`, any `/`, `\`, or altsep —
   **path traversal is structurally impossible** through chunk names
   (`tests/test_protocol.py::test_chunk_path_blocks_traversal`).
2. Chunk file names are constructed server-side from `file_id` (16-hex) +
   integer index — clients never pass raw paths.
3. Writes are temp-file + `os.replace` — no partial-file or symlink-rename
   window beyond the platform's atomic rename semantics.
4. `store_chunk` validates `file_id` (non-empty string) and `index` (≥0) —
   `tests/test_datanode.py`.

Input decoding is strict: base64 with `validate=True` (no whitespace slop),
JSON line length capped at `MAX_LINE` before decode, and the asyncio
`StreamReader` limit matches — oversized lines die at the transport layer.

## 4. DataNode registry risks (documented, accepted)

- A re-registration with an existing `node_id` overwrites host/port — an
  attacker can redirect a logical node. Acceptable: the registry *is* the
  trust root in this design.
- Heartbeat spoofing keeps a dead node "live" → placement chooses it →
  replica writes fail → client fails the chunk over. Degraded, not corrupted.

## 5. Integrity — current & planned

- Current: atomic writes; failover reads; read repair restores lost replicas.
- Not current: **no checksums** — silent bit-rot on disk would be served
  without detection. Adding a per-chunk SHA-256 (computed at `store_chunk`,
  verified at `fetch_chunk`, stored in the layout metadata) is a
  researched candidate on the [roadmap](roadmap.md) — it stays within the
  wire format's additive-change policy ([spec-delivery.md](spec-delivery.md) §2).
- References: HDFS uses ContentAddressableStorage-style checksums per block
  ([HDFS design](https://hadoop.apache.org/docs/stable/hadoop-project-dist/hadoop-hdfs/HdfsDesign.html));
  replication vs. erasure trade-offs in [research-log.md](research-log.md).

## 6. Dependency security

Runtime dependencies: **zero** (standard library only) — the strongest supply-chain
position available. Dev dependencies (pytest, flake8) are pinned with `>=`
floors only; Dependabot-style bumps are welcome but reviewed. No secrets are
needed by CI (`permissions: contents: read`, no tokens in workflow).

## 7. Reporting

This is a personal educational project — there is no security bounty or SLA.
If you find a vulnerability, open a GitHub issue describing it
(https://github.com/Arvind826688/Distributed-File-Storage-System/issues) or,
for anything you'd rather not post publicly, note that in the issue and the
maintainer will reach out. Given the no-auth posture above, "anyone on the
network can do everything" is a known property, not a disclosure-worthy bug.

## 8. Operator hardening checklist (if you run it beyond localhost)

1. Bind on a trusted network segment only; never port-forward to the internet.
2. Treat DataNode `storage_dir` as sensitive as its contents.
3. Use per-write replication ≥ 2 so single-node compromise/death is survivable.
4. Snapshot `metadata_path` + storage dirs together for consistent backups
   ([spec-backend.md](spec-backend.md) §8).
5. Watch for the roadmap integrity work (checksums) before trusting it with
   irreplaceable data.
