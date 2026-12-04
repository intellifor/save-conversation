# Save Conversation SKILL

**English** | [&#31616;&#20307;&#20013;&#25991;](README.zh-CN.md) | [&#26085;&#26412;&#35486;](README.ja.md) | [&#54620;&#44397;&#50612;](README.ko.md)

> Your agent session, saved to the repo. Verbatim transcript, secrets scrubbed, decisions written down.

[![License: MIT](https://img.shields.io/badge/license-MIT-6e5aff?style=flat-square)](LICENSE)
[![Live Example](https://img.shields.io/badge/live_example-inspect_output-f59e0b?style=flat-square)](#live-exported-example)
[![Agent Skills](https://img.shields.io/badge/Agent_Skills-compatible-16d3b4?style=flat-square)](https://agentskills.io)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776ab?style=flat-square)](#development--testing)
[![Dependencies: stdlib only](https://img.shields.io/badge/dependencies-stdlib_only-0a0a0c?style=flat-square)](#development--testing)
[![Claude Code](https://img.shields.io/badge/Claude_Code-native-d97757?style=flat-square)](#key-capabilities)
[![Codex](https://img.shields.io/badge/Codex-native-0a0a0c?style=flat-square)](#key-capabilities)
[![Antigravity](https://img.shields.io/badge/Antigravity-native-4285f4?style=flat-square)](#key-capabilities)
[![Follow @intellifor on X](https://img.shields.io/badge/follow-%40intellifor-0a0a0c?style=flat-square&logo=x)](https://x.com/intellifor)

<img src=".github/social-preview.png" alt="Example of the two Markdown files produced by save-conversation: a script-exported dialogue record with redacted secrets, and a summary note of decisions." width="100%" />

<p align="center">
  <a href="docs/notes/conversations/2026-12-03-layer1-zero-config-redaction.md"><img src="https://img.shields.io/badge/View_Live_Summary_Note-16d3b4?style=for-the-badge" alt="View Live Summary Note" /></a>
  &nbsp;&nbsp;
  <a href="docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md"><img src="https://img.shields.io/badge/View_Scrubbed_Dialogue_Record-6e5aff?style=for-the-badge" alt="View Scrubbed Dialogue Record" /></a>
</p>

Save Conversation SKILL captures, sanitizes, and distills visible AI coding agent sessions into two mutually linked, non-authoritative Markdown artifacts: a verbatim, deterministically formatted dialogue record and a curated summary note of confirmed decisions, candidate options, and open follow-ups—keeping exploratory chat history cleanly separated from authoritative project documentation.

It deterministically exports visible agent conversation records vetted through two-layer sanitization—combining automated credential, key, and path scrubbing with model-driven semantic span review—without asking the model to retype message bodies. With zero pre-installed private hooks required, it installs directly onto any standard harness agent (including Claude Code, Codex, Cursor, Windsurf, Cline, Gemini CLI, OpenCode, Antigravity, and more) and works out of the box.

A standalone, standard-compliant skill repository built to the open [Agent Skills (agentskills.io)](https://agentskills.io) specification.

---

## Live Exported Example

This repository dogfoods `save-conversation` on its own architectural discussions under [`docs/notes/conversations/`](docs/notes/conversations/), verified byte-for-byte with `export_dialogue.py --verify`:

| Generated Artifact | Role | What It Demonstrates |
| :--- | :--- | :--- |
| **[2026-12-03-layer1-zero-config-redaction.md](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction.md)** | Curated Summary Note | `NON-AUTHORITATIVE` banner, confirmed architectural decisions, candidate trade-offs, deferred options, and follow-up checklist |
| **[2026-12-03-layer1-zero-config-redaction-dialogue.md](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md)** | Verbatim Scrubbed Dialogue | Native `claude-code` capture (`COMPLETE`), `[REDACTED: local-path]` & `[REDACTED: credential]` scrubbing, control-line filtering, and `Commentary` vs `Final` turns |

Excerpt from the exported dialogue record ([open full file](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md)):

```markdown
# Layer 1 Zero-Config Redaction Decision: Visible Dialogue Record

- Status: NON-AUTHORITATIVE
- Completeness: COMPLETE
- Tool: claude-code
- Date: 2026-12-03
- Summary Note: [2026-12-03-layer1-zero-config-redaction](2026-12-03-layer1-zero-config-redaction.md)
- Deterministic Filtering: embedded-control-lines: 1
- Redactions: 3
- Semantic Review: none

### User

... evaluate a design question: should we add a custom regex config flag to Layer 1
(for example loading org rules from [REDACTED: local-path] to catch internal ticket IDs
like ENG-4821 alongside secrets such as api_key=[REDACTED: credential], or keep Layer 1
strictly zero-config and handle context-dependent identifiers in Layer 2 ...
```

---

## Standard Directory Layout

```text
save-conversation/
├── SKILL.md                      # Root skill definition (agentskills.io YAML frontmatter)
├── scripts/                      # Self-contained deterministic Python scripts (stdlib + git only)
│   ├── prepare_dialogue.py       # Multi-source preparation: auto-discover / journal / staged turns
│   ├── export_dialogue.py        # SHA256 review check, Markdown rendering, 256 KiB splitting & --verify
│   └── hooks/                    # Optional real-time capture helpers (not required for standard use)
│       ├── conversation_capture.py
│       └── transcript_archive.py
├── references/                   # Progressive-disclosure policies, CLI guides, and templates
├── assets/                       # Static templates (target repository conversations README)
├── agents/                       # Optional platform UI metadata (openai.yaml)
├── tests/                        # Specification contract and security regression tests
└── LICENSE                       # MIT License — Copyright (c) 2026 Intellifor Lab
```

---

## Key Capabilities

1. **Works Out of the Box Across Any Standard Harness**
   - **Native Transcript Extraction (`transcript-captured`, Zero Hooks)**: `prepare_dialogue.py --discover` automatically locates and parses the latest local session log matching the active repository across `~/.claude/projects/` (Claude Code), `~/.codex/sessions/` (Codex), and `~/.gemini/antigravity/brain/` (Antigravity, with validated `transcript_full.jsonl` backfill for truncated compact fields). Internal `thinking`, tool calls/outputs, and system wrappers are strictly excluded via versioned allowlists.
   - **Universal Context-Staged Fallback (`context-staged`)**: On IDE or web harnesses that do not expose local transcripts on disk (such as Cursor, Windsurf, or Cline), visible turns can be passed via `--messages-file` through the exact same deterministic filtering, scrubbing, semantic review, and byte-level verification pipeline, honestly labeled as `context-staged` (`PARTIAL`).
   - **Optional Real-Time Capture Hooks**: Repositories with strict sandbox isolation can optionally wire `scripts/hooks/conversation_capture.py`.
2. **Zero Target Repository Configuration Pollution**
   - Uses `<repo>/.save-conversation/` as the default private staging directory and automatically writes `*` to `.save-conversation/.gitignore` (the same self-ignoring cache pattern used by `pytest` and `ruff`), leaving `git status` and `git add .` completely untouched without editing the target project's root `.gitignore`. The only file ever added at the repository root is the optional `.save-conversation.json`, written when you answer the first-use output directory question.
3. **Two-Layer Sanitization & Byte-Exact Read-Only Verification**
   - Layer 1 deterministically scrubs secret assignments, Bearer tokens, private key blocks, and local home paths; Layer 2 binds a model-authored JSON review manifest of zero-based character spans `[start, end)` to the SHA256 digest of the prepared payload without copying message text.
   - `--verify` recomputes expected output bytes across all split volumes and runs `git diff --no-index --check` without mutating files or the Git index.

---

## Where Records Are Saved

By default, records are written to `docs/notes/conversations/` inside the repository you are working in:

```text
<your-repo>/
├── .save-conversation.json              # Optional; stores your output directory choice
└── docs/notes/conversations/            # Default output directory
    ├── README.md                        # Created on first save
    ├── YYYY-MM-DD-<topic>.md            # Curated summary note
    └── YYYY-MM-DD-<topic>-dialogue.md   # Dialogue record
```

You can choose a different directory the first time you use the skill in a repository: the agent asks once whether to keep the default or use a custom repository-relative directory, then remembers the answer. See [Optional Repository Configuration](#optional-repository-configuration-save-conversationjson) to change it later.

---

## Installation & Cross-Project Reuse

Because the repository follows the single-skill root `SKILL.md` standard, no custom installer script is needed. The quickest route is to let your agent install it; you can also freely combine **Mode A (Machine-Global)** and **Mode B (Repository-Pinned)**:

### Quick Install: Ask Your Agent

Send the repository URL to your coding agent and ask it to install the skill:

```text
Install this skill for me: https://github.com/intellifor/save-conversation
```

The agent reads this README and installs the skill using Mode A or Mode B below. Say "globally" or "into this repository" if you have a preference, and review the commands it proposes before approving them.

### Mode A: Global Installation (Maintain Once, Use Everywhere)

Install globally across your local harness agents with the standard `skills` CLI:

```bash
# Install globally from GitHub (supports @tag pinning)
npx skills add intellifor/save-conversation -g

# Or install globally from a self-hosted Forgejo / Git URL
npx skills add ssh://git@<your-forgejo-host>/intellifor/save-conversation.git -g
```

Or symlink a local checkout into standard global skill directories (keeping the link name `save-conversation`):

```bash
ln -s /path/to/save-conversation ~/.agents/skills/save-conversation
```

The same link can be placed under `~/.claude/skills/`, `~/.codex/skills/`, or `~/.gemini/config/skills/` for harnesses that read those directories.

> When a repository also contains a project-scoped `.agents/skills/save-conversation`, standard harnesses give workspace skills higher precedence automatically—allowing Mode A and Mode B to coexist seamlessly.

### Mode B: Repository-Pinned Installation (Team & CI Repositories)

Install into the active repository with the `skills` CLI:

```bash
npx skills add intellifor/save-conversation
```

Or vendor with native `git subtree` (zero Node.js dependency; works immediately on `git clone`):

```bash
# Initial vendor into repository
git subtree add --prefix .agents/skills/save-conversation https://github.com/intellifor/save-conversation.git main --squash

# Pull upstream updates
git subtree pull --prefix .agents/skills/save-conversation https://github.com/intellifor/save-conversation.git main --squash
```

---

## Optional Repository Configuration (`.save-conversation.json`)

The first time the skill runs in a repository that has neither an `output_dir` setting nor an existing `docs/notes/conversations/` directory, the agent asks whether to keep that default or use a custom directory, and saves the answer as `output_dir` in `.save-conversation.json` so the question is not repeated. This file is the only item the skill adds at the repository root; commit it to share the choice with your team, or ignore it to keep the choice local. Skill installation itself runs no code (`npx skills add`, symlinks, and `git subtree` have no install hook), so the question is asked on first use rather than at install time.

To set or change the configuration by hand, place a non-symlink `.save-conversation.json` file at the repository root:

```json
{
  "output_dir": "docs/conversations",
  "require_captured_source": false
}
```

- `output_dir`: Safe repository-relative output path (symlinks, parent traversal, and internal dot-directories are rejected).
- `require_captured_source`: When `true`, rejects `context-staged` inputs and permits only `transcript-captured` logs or `--missing-source`.

---

## Development & Testing

Requires only Python 3.9+ standard library and `git` CLI:

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

---

## License

Released under the [MIT License](LICENSE).
Copyright (c) 2026 Intellifor Lab.
