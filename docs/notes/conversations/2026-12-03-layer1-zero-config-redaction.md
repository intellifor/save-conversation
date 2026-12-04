# Layer 1 Zero-Config Redaction Decision

- Status: NON-AUTHORITATIVE
- Date: 2026-12-03
- Source: Sanitized distillation of reviewed `claude-code` visible turns; raw transcripts are excluded from Git
- Dialogue Record: [2026-12-03-layer1-zero-config-redaction-dialogue.md](2026-12-03-layer1-zero-config-redaction-dialogue.md)
- Authoritative Document: TBD (suggested: an ADR or a "Sanitization layers" section in `references/dialogue-capture-policy.md`)

> This note preserves exploratory context and does not alter project scope, stage status, architectural decisions, or authoritative specifications.

## Context

The question was whether Layer 1 deterministic scrubbing (`scripts/prepare_dialogue.py`) should accept a custom regex config flag, for example org rules loaded from a file in the user's home directory, to catch internal ticket IDs such as `ENG-4821`. The alternative was to keep Layer 1 zero-config and handle context-dependent identifiers in the Layer 2 `prepared_sha256`-bound span review (`scripts/export_dialogue.py`).

## Confirmed Decisions

- Keep Layer 1 deterministic scrubbing fixed and zero-config so `prepared_sha256` digests stay reproducible across machines.
- Handle org-specific identifiers such as `ENG-4821` in Layer 2 semantic span review (for example as `private-identifier` spans).
- Defer custom regex configs unless multi-repo teams hit repeated friction.
- If this is revisited, preserve two verification invariants:
  1. Reproducible Layer 1 digest: Layer 1 output depends only on the journal bytes, the repo root, and the scrubber code. Any future config must have its hash recorded in the prepared artifact.
  2. Fail-closed Layer 2 binding: `export_dialogue.py` rejects reviews with a mismatched `prepared_sha256` or invalid or overlapping spans, and `--verify` stays a read-only byte-level check.

## Candidate Options & Rationale

- Zero-config Layer 1 plus Layer 2 span review (chosen): credential assignments such as `api_key=...` are already caught by `_SECRET_ASSIGNMENT_RE`. Whether a ticket ID is sensitive depends on context, which is what the digest-bound review handles.
- Narrow fallback if ever needed: an optional, additive-only deny-pattern list in the repository's `.save-conversation.json` (already loaded with a regular-file check), with the config hash recorded in the prepared artifact.

## Rejected or Deferred Options

- Deferred: a Layer 1 custom regex flag loading a config from outside the repository. It would make Layer 1 output machine-dependent in ways `--verify` cannot detect, and user-supplied regexes risk catastrophic backtracking or silent over-matching, which conflicts with the fail-closed design.

## Open Questions

- What counts as "repeated friction" from multi-repo teams that would justify revisiting the deferral? Owner: maintainers.
- Observed during this export: Layer 1 credential redaction consumed a closing backtick after `api_key=...` inside inline code, because the value pattern does not stop at backticks. This is cosmetic over-redaction; whether to add a backtick stop is undecided.

## Follow-Up Actions

- [ ] Decide whether to record this decision in an authoritative document (ADR or `references/dialogue-capture-policy.md`).
- [ ] Optionally evaluate adding a backtick to the Layer 1 credential value stop characters, with a regression test.
