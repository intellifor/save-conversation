# Visible Message Capture, Filtering, and Sanitization Policy

`<SKILL_DIR>` denotes the directory containing `SKILL.md`. `<TOOL>` is the active harness identifier in lowercase kebab-case (for example `claude-code`, `codex`, `antigravity`, `cursor`, `windsurf`, `cline`, `gemini-cli`, or `opencode`). The default private staging directory is `<repo-root>/.save-conversation/prepared/` (which automatically creates `.save-conversation/.gitignore` containing `*` so `git status` remains clean; legacy `.claude/prepared/`, `.codex/transcripts/prepared/`, and `.antigravity/prepared/` remain supported).

## Source Tiers and Completeness

Select the highest-fidelity available source tier in order:

1. **Pre-Prepared Hook Artifacts (`transcript-captured`)**:
   - If an optional lifecycle hook (`scripts/hooks/conversation_capture.py`) is active and provided a prepared JSON file in context (such as `.claude/prepared/*.json`), proceed directly to semantic review without re-running preparation. If the hook provided a live capture journal (`.codex/transcripts/live/*.jsonl`), pass it to `--journal`.
2. **Native Local Session Transcript Extraction (`transcript-captured`, Zero Hooks)**:
   - **Auto-discovery (Claude Code / Codex / Antigravity)**:
     ```bash
     python3 '<SKILL_DIR>/scripts/prepare_dialogue.py' \
       --discover --repo-root '<repo-root>' \
       --output '.save-conversation/prepared/<safe-name>.json' \
       --tool '<TOOL>'
     ```
     The script locates the latest regular non-symlink transcript belonging to `<repo-root>` (with optional `--session-id`) across `~/.claude/projects/`, `~/.codex/sessions/`, `~/.gemini/antigravity/brain/`, and repo-local hook journals, parsing via versioned allowlists:
     - **Claude Code Native JSONL**: Extracts non-`isMeta`, non-`isSidechain` user text prompts and assistant `text` blocks (grouped by `message.id`: marked `commentary` when accompanied by `tool_use` / `server_tool_use`, otherwise `final`), excluding `thinking`, `tool_use`, `tool_result`, and internal request blobs.
     - **Codex Native JSONL**: Extracts visible user prompts and assistant `commentary` / `final` messages from `response_item` and `event_msg`, excluding injected environment wrappers, `reasoning`, and `function_call` items.
     - **Antigravity Native JSONL**: May also be invoked explicitly with `--journal ~/.gemini/antigravity/brain/<conversation-uuid>/.system_generated/logs/transcript.jsonl --tool antigravity` (accepts `transcript_full.jsonl` as well; when `ANTIGRAVITY_CONVERSATION_ID` is set, the UUID must match). Accepts only `<USER_REQUEST>` text from `USER_INPUT` (`source=USER_EXPLICIT`) and non-empty `content` from `PLANNER_RESPONSE` (`source=MODEL`, `commentary` with `tool_calls` and `final` without). When `content` appears in `truncated_fields`, the parser lazily validates and backfills the matching line from regular non-symlink `transcript_full.jsonl` (`step_index`, `type`, `source`, `bool(tool_calls)` must match and not remain truncated). Excludes `thinking`, `tool_calls`, `GENERIC`, `SYSTEM_MESSAGE`, and `CHECKPOINT` (`source=SYSTEM`). Models must never read raw `transcript.jsonl` or `transcript_full.jsonl` directly.
3. **Universal Harness Context-Staged Fallback (`context-staged`)**:
   - When `--discover` exits with code `3` (for example on Cursor, Windsurf, Cline, web/IDE harnesses without local session logs, or sandboxes blocking `$HOME` reads) and `.save-conversation.json` does not set `"require_captured_source": true`:
   - Write the visible user and assistant turns shown in the active session to `.save-conversation/raw/<safe-name>.json` as a JSON array of `{"role": "user"|"assistant", "kind": "prompt"|"commentary"|"final", "content": "..."}` (preserving full visible text without summarization, system prompts, hidden reasoning, or raw tool outputs), then run:
     ```bash
     python3 '<SKILL_DIR>/scripts/prepare_dialogue.py' \
       --messages-file '.save-conversation/raw/<safe-name>.json' \
       --repo-root '<repo-root>' \
       --output '.save-conversation/prepared/<safe-name>.json' \
       --tool '<TOOL>'
     ```
   - Payloads from this tier carry `capture_mode: "context-staged"`, export as `PARTIAL`, and disclose the staging provenance under `Known Gaps`.
4. **Fail-Closed Validation & Missing Source**:
   - All transcript parsers use versioned allowlists and fail closed: unknown schemas, malformed JSON lines, missing/symlinked/mismatched `transcript_full.jsonl`, non-`SYSTEM` `CHECKPOINT` events, or semantic omissions mark the export as `PARTIAL`. When `"require_captured_source": true` is configured and no transcript is available, use `export_dialogue.py --missing-source` rather than `--messages-file`.

## Deterministic Filtering

Messages consisting solely of operational control commands are removed automatically:

- Navigation: `continue`, `go on`, `proceed`, `next`, `next step`.
- Git operations: standalone `git commit`, `git push`, `git status`, `git diff`, `commit`, `push`.
- Save triggers: `$save-conversation`, `/save-conversation`, `save conversation`, `save this conversation`, `archive this conversation`, `export this conversation`.
- Recognized platform environment and instruction wrapper blocks.

When substantive messages contain standalone control lines, only those standalone control lines are stripped while preserving the substantive body. Filter counts are recorded in metadata without inserting inline placeholders.

## Sanitization

- Preparation deterministically scrubs obvious secret/token/password/cookie assignments, Bearer credentials, private key blocks, and local user home paths; target repository absolute paths are normalized to repository-relative paths.
- Deterministic scrubbing does not replace semantic review. Inspect every message before export for customer content, full system/developer prompts, full skill text, licenses, model weights paths, sensitive tool outputs, platform metadata, private identifiers, and other sensitive details.
- Record zero-based character spans `[start, end)` and categories in the review JSON so the exporter replaces them with `[REDACTED: <category>]`; omit the entire message (`PARTIAL`) when exact span boundaries cannot be determined reliably.
- Never write local journal paths, session IDs, message IDs, prepared payloads, or review manifests into Git or exported Markdown documents.
