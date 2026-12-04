# Layer 1 Zero-Config Redaction Decision: Visible Dialogue Record

- Status: NON-AUTHORITATIVE
- Completeness: COMPLETE
- Tool: claude-code
- Date: 2026-12-03
- Summary Note: [2026-12-03-layer1-zero-config-redaction](2026-12-03-layer1-zero-config-redaction.md)
- Deterministic Filtering: embedded-control-lines: 1
- Redactions: 3
- Semantic Review: none

> This document preserves reviewed, filtered, and sanitized conversation turns for communication context only. It is not an authoritative source of truth and does not override project specifications.

## Dialogue

### User

Briefly state in one sentence which files you are inspecting first, then read scripts/prepare_dialogue.py and scripts/export_dialogue.py to evaluate a design question: should we add a custom regex config flag to Layer 1 (for example loading org rules from [REDACTED: local-path] to catch internal ticket IDs like ENG-4821 alongside secrets such as api_key=[REDACTED: credential], or keep Layer 1 strictly zero-config and handle context-dependent identifiers in Layer 2 prepared_sha256-bound span review? Keep your analysis in English and under 200 words.

### Assistant (Commentary)

I'm inspecting `scripts/prepare_dialogue.py` (the Layer 1 scrubbing) and `scripts/export_dialogue.py` (the Layer 2 span review and `--verify`) first.

### Assistant (Final)

**Recommendation: keep Layer 1 zero-config. Handle ticket IDs like `ENG-4821` in Layer 2 span review.**

- **The secret in your example is already caught.** `_SECRET_ASSIGNMENT_RE` (`scripts/prepare_dialogue.py:95`) matches `api_key=[REDACTED: credential], and `_redact` (line 180) turns the value into `[REDACTED: credential]`. A custom flag would add nothing for secrets.
- **A config file you load from outside the repo breaks reproducibility.** Layer 1 output would then depend on a file under the home directory. The same journal would produce different results on different machines. `--verify` and `prepared_sha256` can only check bytes against a review that was bound to them; they can't show which external rules were used.
- **User-supplied regexes are risky in Layer 1.** A bad pattern can hang the scrubber (catastrophic backtracking) or over-match and silently corrupt text. Neither fits the fail-closed design.
- **Layer 2 already has the right tool.** Each `redact` decision has spans and a category, the review is bound to the digest, and overlapping spans are rejected (`export_dialogue.py:184-233`). Whether `ENG-4821` is sensitive depends on context, which is exactly what this review is for.

If you want org rules anyway, use a narrow version: add an optional deny-pattern list to the repo's `.save-conversation.json`, which already gets a regular-file check (`export_dialogue.py:89`). Keep it additive only, and record the config's hash in the prepared artifact.

This is a code-reading analysis only; I changed no files and ran no tests.

### User

Agreed - let us keep Layer 1 deterministic scrubbing fixed and zero-config so prepared_sha256 digests stay reproducible across machines, and handle org-specific identifiers like ENG-4821 in Layer 2 semantic span review. Defer custom regex configs unless multi-repo teams hit repeated friction. In English, list the two verification invariants we must preserve if we revisit this later.

### Assistant (Commentary)

The two verification invariants to keep if we revisit this:

1. **Reproducible Layer 1 digest.** Layer 1 output must depend only on the journal bytes, the repo root, and the scrubber code. If a config is ever added, its hash must be recorded in the prepared artifact. That keeps `prepared_sha256` stable across machines.
2. **Fail-closed Layer 2 binding.** `export_dialogue.py` must reject any review whose `prepared_sha256` doesn't match the digest or whose spans are invalid or overlapping. `--verify` must stay a read-only byte-level check.

Now saving the conversation. I'll follow the repo's `SKILL.md`.
