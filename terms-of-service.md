# Terms of Service

**Effective date:** 2026-12-18 · **Project:** Distributed-File-Storage-System
("DFS") · **Maintainer:** Arvind826688 (UnnatSystems)

These terms govern use of the DFS **source code, releases, and repository
services** (issues, discussions, CI artifacts). By cloning, installing, or
contributing to the project, you agree to them. The license governing the
code itself is the MIT License ([LICENSE](LICENSE)) — these terms add
repository-usage expectations, they do not narrow the license.

## 1. License grant

The software is provided under **MIT** — free to use, copy, modify, merge,
publish, distribute, sublicense, and sell, subject to the license's copyright
and permission notice. In plain terms: educational and commercial use both
fine; keep the notice.

## 2. What this software is (and is not)

DFS is an **educational implementation of a replicated file system**. As
documented in [security.md](security.md) and the README's limitations, it has
**no authentication, no encryption, and no integrity checksums**, and it is
not intended for production, personal, regulated, or mission-critical data.
You are responsible for choosing appropriate data to store and appropriate
networks to run it on.

## 3. Acceptable use

When using the repository services (issues, PRs, actions) you agree:

- No harassment, hate, or abusive conduct toward contributors
  ([GitHub Community Guidelines](https://docs.github.com/en/site-policy/github-terms/github-community-guidelines)
  apply as baseline).
- No spam, advertising, or off-topic flooding of issues.
- No uploading malicious payloads (e.g. crash-inducing dumps disguised as bug
  reports), doxxing, or illegal content.
- CI resources: don't submit PRs designed to burn runner minutes (crypto
  mining, fuzz-as-DoS).

The maintainer may remove content or block access to repository features for
violations.

## 4. Contributions

- Contributions are welcome within the documented scope
  ([plan.md](plan.md) §2) — read [roadmap.md](roadmap.md) first.
- You grant the project the right to use your contribution under the MIT
  license (the standard license-back that comes with PRs).
- You confirm you have the right to submit what you submit.
- Commit conventions: [commits.md](commits.md).
- Architecture-level proposals go through an ADR entry in
  [decisions.md](decisions.md) before implementation.

## 5. Warranty and liability

Per the MIT license text: the software is provided **"AS IS", WITHOUT
WARRANTY OF ANY KIND**, and the authors are **not liable for any claim,
damages, or other liability** arising from its use. Concretely: data loss in
an unauthenticated, non-checksummed educational filesystem is a foreseeable
outcome of using it against its documented limits — see the durability
analysis in [security.md](security.md) §5 and the operator checklist there.

## 6. Availability

The repository and its CI are provided on a best-effort, zero-SLA basis
(personal project). Releases are immutable; support happens via issues when
the maintainer has bandwidth.

## 7. Third-party services

GitHub (hosting, Actions, Releases) operates under
[GitHub's Terms](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service).
Nothing in this project calls any other third-party service — there are no
analytics, telemetry, or external APIs ([privacy-policy.md](privacy-policy.md)).

## 8. Changes to these terms

Changes land as commits to this file with a new effective date and a
[changelog.md](changelog.md) note. Continued use of repository services after
a change constitutes acceptance; already-downloaded code stays under the
license (and these terms as of your download).

## 9. Contact

Open an issue at
https://github.com/Arvind826688/Distributed-File-Storage-System/issues.
