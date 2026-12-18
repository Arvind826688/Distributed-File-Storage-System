# Spec — i18n (spec-i18n)

Internationalization & localization posture. Kept explicit and short because
the honest answer for this project is "English-only by design" — with the
ground rules that keep that choice cheap to revisit.

## 1. Current state

- **UI language**: English only. The human-facing surfaces are the demo
  console output, server log lines, and exception messages.
- **Source encoding**: UTF-8 everywhere (file reads/writes specify
  `encoding="utf-8"`; the wire protocol is UTF-8 JSON).
- **Locale-sensitivity**: none — no date/number formatting is emitted by the
  library (demo prints integer byte counts; no locale module usage).
- **Timezones**: the wire protocol carries no timestamps; `updatedAt` fields
  are epoch milliseconds where present (namespace persistence), which are
  locale-free by definition.

## 2. Why English-only is in scope

[plan.md](plan.md) §1 defines the audience as learners reading the source;
the project optimizes for a single readable string per error rather than a
translation layer. Adding i18n would touch every assertion-covered message
([spec-errors.md](spec-errors.md) §6) for no learner value today — a textbook
scope-preserving exclusion ([decisions.md](decisions.md) ADR-3 style).

## 3. What is already i18n-safe (kept that way)

| Property | Guarantee |
|---|---|
| Wire protocol | JSON strings are UTF-8; **filenames and content bytes are arbitrary** — the system never interprets text beyond ASCII chunk naming it generates itself |
| Chunk names on disk | `[file_id].[index].chunk` — locale-independent |
| Sorting | `sorted()` on names = codepoint order; deterministic in every locale |
| Base64 payloads | ASCII subset |
| Log lines | ASCII templates with `%s`-style interpolation; user data (filenames) passes through unmodified |

Deliberate constraint worth naming: `validate_path_safely` (security helper)
rejects paths outside `[a-zA-Z0-9_\-./]` — that is a **project-scoped rule for
its own paths**, not a general-purpose filename validator, and it keeps the
persistence format locale-independent. Documented in [security.md](security.md).

## 4. Rules for contributors

1. Do not add user-facing strings built by concatenation (breaks future
   extraction); prefer whole-literal templates with interpolation.
2. Do not call locale-dependent formatting (`str(time)`, `format` with
   locale) in library code.
3. Any new op's error strings follow [spec-visual.md](spec-visual.md) §4 and
   are asserted in tests — English only.
4. UTF-8 must be passed explicitly to every `open()` (existing rule; keeps
   Windows default-codepage bugs out).

## 5. Revisit trigger

If any of these happen, open an ADR in [decisions.md](decisions.md) first:
- a graphical UI or web dashboard is added (out of scope today, [plan.md](plan.md) §2);
- the demo grows interactive prompts;
- a downstream project embeds DFS in a localized product.

Estimated future shape (if ever needed): gettext with `dfs/locale/`, message
IDs = current English strings, tests switch to asserting message IDs. That is
a MINOR release per [spec-delivery.md](spec-delivery.md) §2.
