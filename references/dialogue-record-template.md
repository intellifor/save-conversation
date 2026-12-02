# Non-Authoritative Dialogue Record Template

Generated deterministically by `export_dialogue.py`—models never handwrite this file. Local journal paths, session IDs, and message IDs are omitted. Sensitive spans must be redacted or omitted during semantic review before export, and all generated volumes must pass `--verify` byte-exact and whitespace validation afterward.

```markdown
# <Title>: Visible Dialogue Record

- Status: NON-AUTHORITATIVE
- Completeness: COMPLETE | PARTIAL
- Tool: <harness-slug, e.g. codex | claude-code | antigravity | cursor>
- Capture Mode: <emitted as context-staged or missing-source when not transcript-captured>
- Date: YYYY-MM-DD
- Summary Note: [<note-stem>](<note-filename>)
- Deterministic Filtering: <category: count; ... or none>
- Redactions: <total deterministic + semantic span replacements, 0 when none>
- Semantic Review: <category: count; ... or none; omissions also increment semantic-omission>

> This document preserves reviewed, filtered, and sanitized conversation turns for communication context only. It is not an authoritative source of truth and does not override project specifications.

## Dialogue

### User

<verbatim visible user prompt>

### Assistant (Commentary)

<verbatim visible progress commentary when provided by the source>

### Assistant (Final)

<verbatim visible final response>
```

Repeat level-3 headings in chronological order without empty sections. When `PARTIAL`, a `## Known Gaps` section appears above `## Dialogue` describing capture status or staging provenance without reconstructing missing text. Volumes split at message boundaries within 256 KiB with `[Previous Part]` / `[Next Part]` links, and the summary note links all volumes.
