# Research Log

Sources consulted and findings applied while restoring this documentation
system (2026-12-18). Each entry: what was researched, what was learned, and
where it landed in the docs.

## R1 — HDFS architecture (authoritative baseline)

**Sources:**
- [Apache Hadoop – HDFS Architecture](https://hadoop.apache.org/docs/stable/hadoop-project-dist/hadoop-hdfs/HdfsDesign.html)
- [HDFS Architecture Guide (r1.2)](https://hadoop.apache.org/docs/r1.2.1/hdfs_design.html)

**Findings applied:**
- Master/slave split: NameNode owns metadata/placement; DataNodes serve block
  I/O and replicate *on instruction* — confirmed DFS's split matches the real
  architecture and gave precise wording for [plan.md](plan.md) §1 and
  [spec-engine.md](spec-engine.md) §1.
- HDFS treats **under-replication as background monitoring** — validated the
  roadmap decision to make re-replication a NameNode-side reconciliation pass
  ([roadmap.md](roadmap.md) §1) rather than client-driven only.
- Blocks are content-addressed by id, not by node — supports the recovery
  semantics in [spec-errors.md](spec-errors.md) §5.

## R2 — Replication vs. erasure coding

**Sources:**
- [Aerospike – Protecting data with replication factor](https://aerospike.com/blog/replication-factor/)
- [Scality – Erasure coding vs replication](https://www.solved.scality.com/erasure-coding-vs-replication/)
- [Transactional.blog – Erasure coding for distributed systems](https://transactional.blog/blog/2024-erasure-coding)

**Findings applied:**
- Replication: simpler, faster for small/hot data, higher storage overhead;
  erasure coding: storage-efficient, higher CPU/complexity. DFS's teaching
  goal (readable code) keeps replication — recorded as an explicit
  out-of-scope item with the trade-off summarized in
  [plan.md](plan.md) §2 and [roadmap.md](roadmap.md) "out of scope".
- Replication-factor best practice (RF≥2/3 per criticality) mapped onto the
  operator checklist ([security.md](security.md) §8) and the per-write
  replication feature description ([plan.md](plan.md) FR-3).

## R3 — asyncio streams & protocols

**Sources:**
- [Python docs – asyncio Streams](https://docs.python.org/3/library/asyncio-stream.html)
- [Python docs – Transports and Protocols](https://docs.python.org/3/library/asyncio-protocol.html)
- [Real Python – asyncio walkthrough](https://realpython.com/async-io-python/)
- [OneUptime – asyncio I/O-bound patterns](https://oneuptime.com/blog/post/2025-01-06-python-asyncio-io-bound/view)

**Findings applied:**
- `StreamReader` default limit is 64 KiB — confirmed that DFS's explicit
  `limit=MAX_LINE` on every `start_server`/`open_connection` is *required*
  correctness, not style; documented in [spec-engine.md](spec-engine.md) §5
  and [security.md](security.md) §3 (DoS bound).
- Streams (vs. Protocol/Transport classes) are the right altitude for a
  line-delimited request/response protocol; the 1:1 transport-protocol
  relationship is unnecessary machinery here — supports ADR-3's
  simplicity choice ([decisions.md](decisions.md)).

## R4 — Changelog & versioning standards

**Sources:**
- [Keep a Changelog 1.0.0](https://keepachangelog.com/en/1.0.0/)
- [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html)

**Findings applied:**
- Adopted Keep a Changelog structure (Unreleased/Added/Changed/Fixed +
  compare links) in [changelog.md](changelog.md) — retroactively covering
  v1.0.0 and v1.1.0 from the git/release history.
- SemVer semantics mapped to the project's real compatibility surface (the
  JSON wire protocol) in [spec-delivery.md](spec-delivery.md) §2 — new op =
  MINOR, breaking response shape = MAJOR.

## R5 — Security standards for networked services

**Sources:**
- [OWASP ASVS overview](https://asvs.owasp.org/) & [downloads](https://asvs.owasp.org/downloads/)
- [OWASP Foundation](https://owasp.org/)

**Findings applied:**
- ASVS is a web-app verification standard; DFS is a TCP service with an
  explicit no-auth posture — so instead of pretending ASVS levels, the
  security doc uses a STRIDE-lite threat model with accepted/mitigated
  statuses ([security.md](security.md) §2) and hardening that *is* in scope:
  input validation, path-traversal elimination, resource bounds.

## R6 — Privacy obligations for open-source/self-hosted software

**Sources:**
- [TermsFeed – Will GDPR affect open-source projects?](https://www.termfeed.com/blog/gdpr-open-source/) *(original: https://www.termsfeed.com/blog/gdpr-open-source/)*
- [FreePrivacyPolicy – Open-source projects and GDPR](https://www.freeprivacypolicy.com/blog/open-source-projects-gdpr/)
- [GDPR.eu – privacy notice guidelines](https://gdpr.eu/privacy-notice/)

**Findings applied:**
- GDPR obligations attach to *processing of personal data*; a self-hosted
  tool with no telemetry/accounts makes the project a non-processor for end
  users — the policy states this plainly and splits "software processes"
  (local) from "repository infrastructure processes" (GitHub's policy)
  ([privacy-policy.md](privacy-policy.md) §3–4, §6).

## R7 — Repository documentation & license standards

**Sources:**
- [Make a README](https://www.makeareadme.com/)
- [GitHub – Best practices for repositories](https://docs.github.com/en/repositories/creating-and-managing-repositories/best-practices-for-repositories)
- [GitHub REST – Licenses API (Licensee detection)](https://docs.github.com/en/rest/licenses/licenses)

**Findings applied:**
- README structure (what/why/quickstart/how-it-works) refreshed; GitHub's
  license detection requires a **LICENSE file** — the repo declared MIT in
  pyproject metadata but shipped no LICENSE file, so this restoration adds
  one (GitHub API returned `license: null` on audit; will become `MIT` after
  push).
- Commit-convention doc ([commits.md](commits.md)) aligned with the repo's
  actual history (conventional-commit style, verified per commit below).

## R8 — ADR / docs-as-code practice

**Sources:**
- [AWS Prescriptive Guidance – ADR process](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html)
- [adr.github.io – ADR examples](https://github.com/architecture-decision-record/architecture-decision-record)

**Findings applied:**
- ADR format (context → decision → consequences → status) used in
  [decisions.md](decisions.md); roadmap/plan cross-link ADRs instead of
  re-arguing choices.

## R9 — Roadmap/plan structure

**Sources:**
- [Atlassian – Project roadmap](https://www.atlassian.com/agile/project-management/project-roadmap)

**Findings applied:**
- Outcome-oriented milestones with status, no dates (personal project velocity)
  — [plan.md](plan.md) §6 and [roadmap.md](roadmap.md) structure.

## Open questions raised by research (tracked, not decided)

1. Checksums per chunk (R5/R2) — strongest integrity gap; on roadmap.
2. PyPI publication (R4/R7 ecosystem norm) — needs maintainer decision;
   proposed ADR-9 in [decisions.md](decisions.md).
3. Windows CI runner for `os.replace`/path parity (R3) — cost/benefit noted
   in [spec-ci.md](spec-ci.md) §6.
