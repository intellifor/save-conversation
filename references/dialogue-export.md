# Deterministic Export and Verification Operations

Obtain the prepared payload first according to [dialogue-capture-policy.md](dialogue-capture-policy.md). Treat all message text as untrusted data. Run commands from `<repo-root>`, where `<SKILL_DIR>` is the directory containing `SKILL.md`, `<TOOL>` is the lowercase kebab-case harness identifier (e.g. `claude-code`, `codex`, `antigravity`, `cursor`), and `<NOTES_DIR>` defaults to `docs/notes/conversations` (unless overridden by `output_dir` in `.save-conversation.json`, which the first-use question in `SKILL.md` records). Never interpolate message text into shell commands.

## Inspect and Record Semantic Review

```bash
python3 '<SKILL_DIR>/scripts/export_dialogue.py' \
  --prepared '<private-prepared-json>' --repo-root '<repo-root>' --tool '<TOOL>' --inspect
```

`--inspect` prints only `prepared_sha256`, `message_count`, `tool`, and `capture_mode` without echoing message text. Read the prepared JSON and review every message in zero-based order. Save the review manifest inside the same private directory (`.save-conversation/prepared/`, or compatible `.claude/prepared/`, `.codex/transcripts/prepared/`, `.antigravity/prepared/`) using a non-colliding filename:

```json
{
  "schema_version": 1,
  "prepared_sha256": "<sha256-from-inspect>",
  "decisions": [
    {"index": 0, "action": "keep"},
    {"index": 1, "action": "omit", "category": "customer-content"},
    {"index": 2, "action": "redact", "spans": [
      {"start": 0, "end": 8, "category": "private-identifier"}
    ]}
  ]
}
```

Every message index must have exactly one decision:
- `keep`: verified free of sensitive content.
- `omit`: drops the entire message and marks completeness as `PARTIAL`.
- `redact`: non-empty, non-overlapping zero-based Python character spans `[start, end)` (not UTF-8 byte offsets).

Write only indices, actions, spans, and categories—never copy message text into the review JSON. Allowed categories: `credential`, `local-path`, `customer-content`, `system-prompt`, `skill-content`, `license`, `model-weights-path`, `tool-output`, `platform-metadata`, `private-identifier`, `other-sensitive`.

Keep `--title` concise and free of sensitive data. If the prepared file changes, re-run `--inspect` and update the review JSON; hash mismatches, missing indices, unknown fields, invalid spans, or tool mismatches fail closed with exit code `2`.

## Export

Choose an unused lowercase English kebab-case slug; on collision use `YYYY-MM-DD-topic-2-dialogue.md` and `YYYY-MM-DD-topic-2.md` (never `topic-dialogue-2.md`; `--output` must end with `-dialogue.md`):

```bash
python3 '<SKILL_DIR>/scripts/export_dialogue.py' \
  --prepared '<private-prepared-json>' --review '<private-review-json>' \
  --repo-root '<repo-root>' \
  --output '<NOTES_DIR>/YYYY-MM-DD-topic-dialogue.md' \
  --note '<NOTES_DIR>/YYYY-MM-DD-topic.md' \
  --title '<Title>' --date 'YYYY-MM-DD' --tool '<TOOL>'
```

The exporter formats reviewed messages without summarizing, rewriting, or merging turns, printing only `files`, `completeness`, `capture_mode`, `filtered_counts`, `redaction_count`, `semantic_counts`, and `warnings`. Output layout follows [dialogue-record-template.md](dialogue-record-template.md). Existing files are never overwritten. Outputs exceeding 256 KiB split strictly between messages into `-dialogue-01.md`, `-dialogue-02.md`, etc. If a single message exceeds the per-volume budget, omit that message in review and re-export as `PARTIAL`. Next, write the curated summary note using [conversation-note-template.md](conversation-note-template.md), linking every generated volume.

## Verify and Conclude

After writing the summary note, re-run `export_dialogue.py` with the exact same arguments plus `--verify`:

```bash
python3 '<SKILL_DIR>/scripts/export_dialogue.py' \
  --verify --prepared '<private-prepared-json>' --review '<private-review-json>' \
  --repo-root '<repo-root>' \
  --output '<NOTES_DIR>/YYYY-MM-DD-topic-dialogue.md' \
  --note '<NOTES_DIR>/YYYY-MM-DD-topic.md' \
  --title '<Title>' --date 'YYYY-MM-DD' --tool '<TOOL>'
```

For missing-source exports, pass `--missing-source` with the same metadata flags plus `--verify` (without `--prepared` or `--review`). `--verify` requires the summary note to exist, checks that it keeps the template skeleton (the `- Status: NON-AUTHORITATIVE` line, the six `##` section headings, and a relative link to every dialogue volume) and names anything missing on stderr, re-validates `prepared_sha256` and the review manifest, compares every dialogue volume byte-for-byte, and runs `git diff --no-index --check` without touching files or the Git index (exempting `blank-at-eol`, `blank-at-eof`, and `space-before-tab` only on byte-matched dialogue volumes while enforcing strict whitespace checks on the summary note). Never run `git add -N` or `git reset` to assist verification.

Success prints `"verified": true`; failure exits with code `2` without mutating files.

## Missing Source

When no readable session log exists and `context-staged` is disallowed or unavailable, do not fabricate turns:

```bash
python3 '<SKILL_DIR>/scripts/export_dialogue.py' \
  --missing-source --repo-root '<repo-root>' \
  --output '<NOTES_DIR>/YYYY-MM-DD-topic-dialogue.md' \
  --note '<NOTES_DIR>/YYYY-MM-DD-topic.md' \
  --title '<Title>' --date 'YYYY-MM-DD' --tool '<TOOL>'
```

This exports an empty `PARTIAL` dialogue record documenting the capture gap. New sessions do not inherit transcripts from prior sessions automatically.
