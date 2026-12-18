# Privacy Policy

**Effective date:** 2026-12-18 · **Project:** Distributed-File-Storage-System
("DFS") · **Operator/maintainer:** Arvind826688 (UnnatSystems)

## 1. Scope of this policy

This policy describes data handling for the DFS **software project** — its
source code, demo, test suite, and CI pipeline — and tells you what the
software itself does (and notably does not do) with data. It applies to the
repository at
https://github.com/Arvind826688/Distributed-File-Storage-System and releases
published from it.

## 2. The short version

DFS is a local, self-hosted system. **Running it sends nothing to anyone.**
There are no telemetry, analytics, crash reporting, phone-home, auto-update,
or account mechanisms anywhere in the code. All network traffic is between
the components you started (client ↔ NameNode ↔ DataNodes) on addresses you
configured.

## 3. Data the software processes (all local, all yours)

| Data | Where it lives | Who can see it |
|---|---|---|
| Files you store (chunks) | DataNode `storage_dir`s you configured | anyone with filesystem or port access on that machine — see [security.md](security.md) |
| Namespace metadata (names, sizes, chunk ids) | NameNode memory + `metadata_path` JSON snapshot | same as above |
| Logs | stdout of the processes you run | whoever reads your console/log files |

The software stores **no user accounts, no credentials, no personal data
fields**, and has no concept of identities beyond node ids and filenames you
choose. Log lines may contain filenames you stored — that is the only place
"content-adjacent" data can appear outside chunk storage.

**Practical implication:** whatever you put through DFS is governed by *your*
storage choices, not by this project. Don't use an unauthenticated,
unencrypted educational filesystem for personal or regulated data — the
[security.md](security.md) stance explains why (no auth/TLS by design).

## 4. Data the project's infrastructure processes (GitHub)

When you interact with the **repository** (clone, issue, PR, release
download), GitHub processes data under
[GitHub's Privacy Statement](https://docs.github.com/en/site-policy/privacy-policies/github-privacy-statement)
— not under this policy. The maintainers see what GitHub shows any
maintainer: issue/PR text, usernames, commit metadata.

Contributions: commit authorship (name/email you configure in git) is
embedded in commits you push. Only commit work you associate with
identifiers you're comfortable publishing.

## 5. CI pipeline

GitHub Actions runners check out the public repository and install public
packages (pytest, flake8). The workflow declares `permissions: contents:
read`, uses **no secrets**, and runs no third-party telemetry actions. Test
runs generate throwaway chunks in temp directories on the runner; nothing
persistent is retained by the project.

## 6. Your data & GDPR-style rights

Because the software is self-hosted and the project processes no personal
data on individuals' behalf, there is no controller relationship with end
users of the software — you are the controller and processor of anything you
store ([research-log.md](research-log.md) records the GDPR-for-OSS analysis:
obligations attach to processing activities, and this project performs none
on users' behalf). For personal data in the **repository context** (e.g. you
want your contributor email removed from a commit), open an issue and the
maintainer will assist with GitHub's supported processes.

## 7. Children's data

The project is a general-audience developer tool and does not knowingly
collect any personal data from anyone, including children.

## 8. Changes

Material changes to this policy (e.g. if telemetry ever were proposed — it
is currently out of scope per [plan.md](plan.md) §2) will be committed to
this file with a new effective date and a note in
[changelog.md](changelog.md).

## 9. Contact

Open an issue at
https://github.com/Arvind826688/Distributed-File-Storage-System/issues.
