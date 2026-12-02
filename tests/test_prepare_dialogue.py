from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts/prepare_dialogue.py"
SPEC = importlib.util.spec_from_file_location("prepare_dialogue", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
prepare_dialogue = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare_dialogue)


class PrepareDialogueTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name) / "repo"
        self.private = self.root / ".codex/transcripts/live"
        self.private.mkdir(parents=True)
        self.journal = self.private / "session.jsonl"

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def write(self, *events: dict[str, object]) -> None:
        self.journal.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")

    @staticmethod
    def message(message_id: str, role: str, kind: str, content: str) -> dict[str, object]:
        source = "UserPromptSubmit.prompt" if role == "user" else "transcript-visible"
        return {"schema_version": 1, "event": "message", "message_id": message_id, "source": source, "role": role, "kind": kind, "content": content}

    def test_filters_control_messages_and_preserves_substantive_order(self) -> None:
        self.write(
            self.message("1", "user", "prompt", "continue"),
            self.message("2", "user", "prompt", "Keep this question\ngit commit\nand this rationale"),
            self.message("3", "assistant", "commentary", "Progress update"),
            self.message("4", "user", "save-command", "$save-conversation"),
        )
        result = prepare_dialogue.prepare(self.journal, self.root, fmt="hook-journal")
        self.assertEqual([item["content"] for item in result["messages"]], ["Keep this question\nand this rationale", "Progress update"])
        self.assertEqual(result["filtered_counts"], {"embedded-control-lines": 1, "navigation": 1, "save-command": 1})
        self.assertEqual(result["completeness"], "COMPLETE")

    def test_redacts_credentials_private_keys_and_paths(self) -> None:
        private_key_block = "\n".join([
            "-----BEGIN " + "PRIVATE KEY-----",
            "placeholder",
            "-----END " + "PRIVATE KEY-----",
        ])
        content = f"api_key=abc123 Bearer token-value\n{self.root}/docs/a.md\n/Users/alice/private/file\n{private_key_block}"
        self.write(self.message("1", "user", "prompt", content))
        result = prepare_dialogue.prepare(self.journal, self.root, fmt="hook-journal")
        text = result["messages"][0]["content"]
        self.assertNotIn("abc123", text)
        self.assertNotIn("token-value", text)
        self.assertNotIn("/Users/alice", text)
        self.assertNotIn("BEGIN PRIVATE KEY", text)
        self.assertIn("[REDACTED: credential]", text)
        self.assertIn("[REDACTED: local-path]", text)
        self.assertIn("[REDACTED: private-key]", text)
        self.assertIn("docs/a.md", text)
        self.assertGreaterEqual(result["redaction_count"], 4)

    def test_home_path_redaction_stops_at_prose_but_keeps_spaced_directories(self) -> None:
        content = (
            "Config lives at /Users/alice/private/config.env and it currently contains settings.\n"
            "Notes are in /Users/alice/My Documents/Team Notes/plan.md today.\n"
            "Contract: /Users/alice/Google Drive File Stream/client-x/contract.pdf\n"
            "Compare /Users/alice/a.env and then /Users/alice/b.env here.\n"
            "Budget: /Users/alice/finance/Q3 budget.xlsx"
        )
        self.write(self.message("1", "user", "prompt", content))
        result = prepare_dialogue.prepare(self.journal, self.root, fmt="hook-journal")
        self.assertEqual(
            result["messages"][0]["content"],
            "Config lives at [REDACTED: local-path] and it currently contains settings.\n"
            "Notes are in [REDACTED: local-path] today.\n"
            "Contract: [REDACTED: local-path]\n"
            # Prose between two paths on one line is swallowed: over-redaction is the safe side.
            "Compare [REDACTED: local-path] here.\n"
            # Known limit: a space in the final path segment ends the match, so the tail of
            # that file name survives. Semantic review (Layer 2) must redact it.
            "Budget: [REDACTED: local-path] budget.xlsx",
        )
        self.assertNotIn("alice", result["messages"][0]["content"])

    def test_cjk_text_does_not_hide_credentials_or_home_paths(self) -> None:
        # Escapes keep this file ASCII-only. Chinese "my", fullwidth comma, and sentence tails:
        zh_my = "\u6211\u7684"
        comma = "\uff0c"
        tail = "\u540e\u9762\u8fd9\u53e5\u4fdd\u7559"
        lines = [
            # ASCII keyword glued to a preceding CJK character (\b used to fail here).
            f"{zh_my}password=GLUED1{comma}{tail}",
            # Fullwidth colon separator.
            "api_key\uff1aFULLWIDTH2 ok",
            # Chinese, Japanese, and Korean keywords.
            "\u5bc6\u7801=ZHSECRET3\u3002",
            "\u30d1\u30b9\u30ef\u30fc\u30c9: JASECRET4 \u3067\u3059",
            "\ube44\ubc00\ubc88\ud638=KOSECRET5 \uc785\ub2c8\ub2e4",
            # A credential value made of Hangul is still redacted in full.
            "secret=\ucf54\ub9ac\uc548\uac12 tail",
            f"{zh_my}Bearer GLUEDBEARER6{comma}{tail}",
            # Values wrapped in CJK or fullwidth quotes and brackets.
            "password=\u201cWRAPPED7\u201d",
            "\u5bc6\u7801\uff1a\u300cWRAPPED8\u300d",
            "api_key=\uff08WRAPPED9\uff09",
            # Home paths whose first or a later segment is CJK.
            f"/Users/alice/\u6587\u6863/\u62a5\u544a.md{comma}{tail}",
            f"/Users/alice/Developer/\u9879\u76ee/main.py{comma}{tail}",
            "/home/alice/\ubb38\uc11c/\ubcf4\uace0\uc11c.hwp \uc774\uace0",
        ]
        self.write(self.message("1", "user", "prompt", "\n".join(lines)))
        result = prepare_dialogue.prepare(self.journal, self.root, fmt="hook-journal")
        text = result["messages"][0]["content"]
        for leaked in (
            "GLUED1", "FULLWIDTH2", "ZHSECRET3", "JASECRET4", "KOSECRET5", "\ucf54\ub9ac\uc548\uac12",
            "GLUEDBEARER6", "WRAPPED7", "WRAPPED8", "WRAPPED9", "alice", "\u62a5\u544a", "\u9879\u76ee", "\ubcf4\uace0\uc11c",
        ):
            self.assertNotIn(leaked, text)
        out = text.split("\n")
        # CJK punctuation ends the value or path, so the rest of the sentence survives.
        self.assertEqual(out[0], f"{zh_my}password=[REDACTED: credential]{comma}{tail}")
        self.assertEqual(out[1], "api_key\uff1a[REDACTED: credential] ok")
        self.assertEqual(out[2], "\u5bc6\u7801=[REDACTED: credential]\u3002")
        self.assertEqual(out[3], "\u30d1\u30b9\u30ef\u30fc\u30c9: [REDACTED: credential] \u3067\u3059")
        self.assertEqual(out[4], "\ube44\ubc00\ubc88\ud638=[REDACTED: credential] \uc785\ub2c8\ub2e4")
        self.assertEqual(out[10], f"[REDACTED: local-path]{comma}{tail}")
        self.assertEqual(out[11], f"[REDACTED: local-path]{comma}{tail}")
        self.assertEqual(out[12], "[REDACTED: local-path] \uc774\uace0")
        self.assertGreaterEqual(result["redaction_count"], 13)

    def test_cjk_home_path_followed_by_unpunctuated_prose_is_over_redacted(self) -> None:
        # Known limit: CJK prose glued to a path with no space or punctuation is swallowed.
        # Over-redaction is the safe side; semantic review (Layer 2) can restore nothing, but
        # nothing private leaks.
        content = "/Users/alice/\u6587\u6863/a.md\u548c\u90a3\u4e2a"
        self.write(self.message("1", "user", "prompt", content))
        result = prepare_dialogue.prepare(self.journal, self.root, fmt="hook-journal")
        self.assertEqual(result["messages"][0]["content"], "[REDACTED: local-path]")

    def test_claude_metadata_records_are_ignored_and_unknown_types_are_named(self) -> None:
        claude_jsonl = Path(self.temporary_directory.name) / "claude-metadata.jsonl"
        events = [
            {"type": "mode", "mode": "acceptEdits"},
            {"type": "file-history-delta", "delta": {}},
            {"type": "user", "cwd": str(self.root), "uuid": "u1", "message": {"role": "user", "content": "Visible question"}},
            {"type": "assistant", "message": {"id": "msg_01", "role": "assistant", "content": [{"type": "text", "text": "Visible answer"}]}},
        ]
        claude_jsonl.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        result = prepare_dialogue.prepare(claude_jsonl, self.root, tool="claude-code")
        self.assertEqual((result["completeness"], result["warnings"]), ("COMPLETE", []))

        events.append({"type": "future-record", "payload": "HIDDEN_PAYLOAD"})
        events.append({"type": "Not A Safe Name!", "payload": "HIDDEN_PAYLOAD"})
        claude_jsonl.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        result = prepare_dialogue.prepare(claude_jsonl, self.root, tool="claude-code")
        self.assertEqual(result["completeness"], "PARTIAL")
        self.assertEqual(
            result["warnings"],
            ["Line 5 uses an unknown schema (type: future-record).", "Line 6 uses an unknown schema."],
        )
        self.assertNotIn("HIDDEN_PAYLOAD", json.dumps(result))

    def test_claude_relocated_records_are_ignored_without_leaking_paths(self) -> None:
        claude_jsonl = Path(self.temporary_directory.name) / "claude-relocated.jsonl"
        events = [
            {"type": "relocated", "relocatedCwd": "/Users/alice/secret-worktree", "sessionId": "SESSION_ID_X"},
            {"type": "user", "cwd": str(self.root), "uuid": "u1", "message": {"role": "user", "content": "Visible question"}},
            {"type": "relocated", "relocatedCwd": "/Users/alice/secret-worktree", "sessionId": "SESSION_ID_X"},
            {"type": "assistant", "message": {"id": "msg_01", "role": "assistant", "content": [{"type": "text", "text": "Visible answer"}]}},
        ]
        claude_jsonl.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        result = prepare_dialogue.prepare(claude_jsonl, self.root, tool="claude-code")
        self.assertEqual((result["completeness"], result["warnings"]), ("COMPLETE", []))
        self.assertEqual([m["content"] for m in result["messages"]], ["Visible question", "Visible answer"])
        serialized = json.dumps(result)
        self.assertNotIn("secret-worktree", serialized)
        self.assertNotIn("SESSION_ID_X", serialized)

        # A near-miss type name must still fail closed.
        events.append({"type": "relocated-v2", "relocatedCwd": "/Users/alice/secret-worktree"})
        claude_jsonl.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        result = prepare_dialogue.prepare(claude_jsonl, self.root, tool="claude-code")
        self.assertEqual(result["completeness"], "PARTIAL")
        self.assertEqual(result["warnings"], ["Line 5 uses an unknown schema (type: relocated-v2)."])

    def test_native_claude_session_jsonl_extracts_visible_turns_without_hooks(self) -> None:
        claude_jsonl = Path(self.temporary_directory.name) / "claude-session.jsonl"
        events = [
            {"type": "queue-operation"},
            {"type": "user", "cwd": str(self.root), "sessionId": "s1", "uuid": "u1", "message": {"role": "user", "content": "How should we split this module?"}},
            {"type": "assistant", "message": {"id": "msg_01", "role": "assistant", "content": [{"type": "thinking", "thinking": "HIDDEN_THINKING"}]}},
            {"type": "assistant", "message": {"id": "msg_01", "role": "assistant", "content": [{"type": "text", "text": "Checking existing dependencies first."}]}},
            {"type": "assistant", "message": {"id": "msg_01", "role": "assistant", "content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "SECRET_TOOL"}}]}},
            {"type": "user", "cwd": str(self.root), "sessionId": "s1", "uuid": "u2", "message": {"role": "user", "content": [{"type": "tool_result", "content": "RAW_TOOL_RESULT"}]}},
            {"type": "api-request-blob", "message": {"role": "system", "content": [{"type": "text", "text": "SYSTEM_PROMPT_SECRET"}]}},
            {"type": "assistant", "message": {"id": "msg_02", "role": "assistant", "content": [{"type": "text", "text": "Split into two independent packages along contract boundaries."}]}},
        ]
        claude_jsonl.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        result = prepare_dialogue.prepare(claude_jsonl, self.root, tool="claude-code")
        self.assertEqual(result["completeness"], "COMPLETE")
        self.assertEqual(
            [(m["role"], m["kind"], m["content"]) for m in result["messages"]],
            [
                ("user", "prompt", "How should we split this module?"),
                ("assistant", "commentary", "Checking existing dependencies first."),
                ("assistant", "final", "Split into two independent packages along contract boundaries."),
            ],
        )
        dumped = json.dumps(result)
        for secret in ("HIDDEN_THINKING", "SECRET_TOOL", "RAW_TOOL_RESULT", "SYSTEM_PROMPT_SECRET"):
            self.assertNotIn(secret, dumped)

    def test_native_codex_rollout_jsonl_and_auto_discover_work_without_hooks(self) -> None:
        fake_home = Path(self.temporary_directory.name) / "fake-home"
        rollout = fake_home / ".codex/sessions/2026/12/02/rollout-test.jsonl"
        rollout.parent.mkdir(parents=True)
        events = [
            {"type": "session_meta", "payload": {"id": "sess_cx_1", "cwd": str(self.root.resolve())}},
            {"type": "response_item", "payload": {"type": "message", "role": "developer", "content": [{"type": "input_text", "text": "DEV_SECRET"}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<environment_context>\nCWD_META\n</environment_context>"}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Please verify exporter path checks"}]}},
            {"type": "response_item", "payload": {"type": "reasoning", "summary": "HIDDEN_REASONING"}},
            {"type": "response_item", "payload": {"type": "message", "role": "assistant", "phase": "commentary", "content": [{"type": "output_text", "text": "Reading exporter implementation."}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "assistant", "phase": "final", "content": [{"type": "output_text", "text": "Verification complete."}]}},
            {"type": "event_msg", "payload": {"type": "agent_message", "phase": "final", "message": "Verification complete."}},
        ]
        rollout.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")

        discovered = prepare_dialogue.discover_local_journal(self.root.resolve(), home=fake_home)
        assert discovered is not None
        disc_path, disc_fmt, disc_tool = discovered
        self.assertEqual((disc_path, disc_fmt, disc_tool), (rollout.resolve(), "codex", "codex"))

        result = prepare_dialogue.prepare(disc_path, self.root, tool=disc_tool, fmt=disc_fmt)
        self.assertEqual(result["completeness"], "COMPLETE")
        self.assertEqual(
            [(m["role"], m["kind"], m["content"]) for m in result["messages"]],
            [
                ("user", "prompt", "Please verify exporter path checks"),
                ("assistant", "commentary", "Reading exporter implementation."),
                ("assistant", "final", "Verification complete."),
            ],
        )
        dumped = json.dumps(result)
        for secret in ("DEV_SECRET", "CWD_META", "HIDDEN_REASONING"):
            self.assertNotIn(secret, dumped)

    def test_codex_final_answer_phase_and_instruction_wrapper_are_handled(self) -> None:
        rollout = Path(self.temporary_directory.name) / "rollout-final-answer.jsonl"
        wrapper = (
            "# AGENTS.md instructions\n\n<INSTRUCTIONS>\nGLOBAL_RULES_SECRET\n</INSTRUCTIONS>"
            "<environment_context>\nCWD_META\n</environment_context>"
        )
        events = [
            {"type": "session_meta", "payload": {"id": "sess_cx_2", "cwd": str(self.root.resolve())}},
            {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": wrapper}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Which storage should we use?"}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Use the embedded database."}]}},
        ]
        rollout.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        result = prepare_dialogue.prepare(rollout, self.root, tool="codex", fmt="codex")
        self.assertEqual(result["completeness"], "COMPLETE")
        self.assertEqual(
            [(m["role"], m["kind"], m["content"]) for m in result["messages"]],
            [
                ("user", "prompt", "Which storage should we use?"),
                ("assistant", "final", "Use the embedded database."),
            ],
        )
        dumped = json.dumps(result)
        for secret in ("GLOBAL_RULES_SECRET", "CWD_META"):
            self.assertNotIn(secret, dumped)

    def test_codex_unknown_assistant_phase_fails_closed_as_partial(self) -> None:
        rollout = Path(self.temporary_directory.name) / "rollout-unknown-phase.jsonl"
        events = [
            {"type": "session_meta", "payload": {"id": "sess_cx_3", "cwd": str(self.root.resolve())}},
            {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Which storage should we use?"}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "assistant", "phase": "future_phase", "content": [{"type": "output_text", "text": "UNKNOWN_PHASE_TEXT"}]}},
            {"type": "event_msg", "payload": {"type": "agent_message", "phase": "future_phase", "message": "UNKNOWN_PHASE_TEXT"}},
        ]
        rollout.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        result = prepare_dialogue.prepare(rollout, self.root, tool="codex", fmt="codex")
        self.assertEqual(result["completeness"], "PARTIAL")
        self.assertEqual(len(result["warnings"]), 2)
        self.assertEqual([m["role"] for m in result["messages"]], ["user"])
        self.assertNotIn("UNKNOWN_PHASE_TEXT", json.dumps(result))

    def test_generic_harness_messages_file_marks_context_staged_and_creates_self_ignoring_dir(self) -> None:
        raw_file = self.root / ".save-conversation/raw/turns.json"
        raw_file.parent.mkdir(parents=True)
        raw_file.write_text(
            json.dumps([
                {"role": "user", "content": "Question one\ncontinue"},
                {"role": "assistant", "kind": "final", "content": "Answer one secret=topsecret"},
            ]),
            encoding="utf-8",
        )
        out_file = self.root / ".save-conversation/prepared/turns.json"
        cli = subprocess.run(
            [
                sys.executable, str(SCRIPT_PATH),
                "--messages-file", str(raw_file),
                "--repo-root", str(self.root),
                "--output", str(out_file),
                "--tool", "windsurf",
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(cli.returncode, 0, cli.stderr)
        self.assertEqual((self.root / ".save-conversation/.gitignore").read_text(encoding="utf-8"), "*\n")
        payload = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(payload["tool"], "windsurf")
        self.assertEqual(payload["capture_mode"], "context-staged")
        self.assertEqual(payload["completeness"], "PARTIAL")
        self.assertNotIn("topsecret", json.dumps(payload))
        self.assertEqual(payload["messages"][0]["content"], "Question one")

    def test_antigravity_backfills_truncated_content_from_transcript_full_and_ignores_system_checkpoint(self) -> None:
        logs_dir = Path(self.temporary_directory.name) / "logs-ok"
        logs_dir.mkdir(parents=True)
        compact = logs_dir / "transcript.jsonl"
        full = logs_dir / "transcript_full.jsonl"

        long_user_prompt = ("Long user question: " + ("cross-module contract evaluation details " * 160)).strip()
        long_commentary = ("Long commentary: " + ("checking stage gates and module boundaries " * 180)).strip()
        long_final = ("Long final reply: " + ("detailed feasibility conclusion and phased plan " * 220)).strip()

        compact_events = [
            {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "<USER_REQUEST>\ntruncated prefix", "truncated_fields": ["content"]},
            {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "truncated_fields": ["thinking", "content"], "tool_calls": [{"name": "read_file"}]},
            {"step_index": 2, "source": "SYSTEM", "type": "CHECKPOINT", "content": "CHECKPOINT_SECRET"},
            {"step_index": 3, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "truncated tail", "truncated_fields": ["content"]},
        ]
        full_events = [
            {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": f"<USER_REQUEST>\n{long_user_prompt}\n</USER_REQUEST>\n<ADDITIONAL_METADATA>META_SECRET</ADDITIONAL_METADATA>", "truncated_fields": []},
            {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "thinking": "THINK_SECRET", "content": long_commentary, "tool_calls": [{"name": "read_file"}]},
            {"step_index": 2, "source": "SYSTEM", "type": "CHECKPOINT", "content": "FULL_CHECKPOINT_SECRET"},
            {"step_index": 3, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_final, "truncated_fields": []},
        ]
        compact.write_text("".join(json.dumps(item) + "\n" for item in compact_events), encoding="utf-8")
        full.write_text("".join(json.dumps(item) + "\n" for item in full_events), encoding="utf-8")

        result = prepare_dialogue.prepare(compact, self.root, tool="antigravity", fmt="antigravity")
        self.assertEqual(result["completeness"], "COMPLETE")
        self.assertEqual(
            [(m["role"], m["kind"], m["content"]) for m in result["messages"]],
            [
                ("user", "prompt", long_user_prompt),
                ("assistant", "commentary", long_commentary),
                ("assistant", "final", long_final),
            ],
        )
        serialized = json.dumps(result)
        for forbidden in ("META_SECRET", "THINK_SECRET", "CHECKPOINT_SECRET", "FULL_CHECKPOINT_SECRET"):
            self.assertNotIn(forbidden, serialized)

    def test_antigravity_cli_validates_transcript_path_and_supports_unified_work_dir(self) -> None:
        conv_id = "dc987dae-a895-4efc-b872-2185b14534bc"
        fake_home = Path("/Users/synthetic-test-user")
        valid_journal = fake_home / f".gemini/antigravity/brain/{conv_id}/.system_generated/logs/transcript.jsonl"
        self.root.mkdir(parents=True, exist_ok=True)
        resolved_root = self.root.resolve()
        unified_out = self.root / ".save-conversation/prepared/out.json"
        raw_transcript = Path(self.temporary_directory.name) / "raw.jsonl"
        raw_transcript.write_text(
            json.dumps({"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "<USER_REQUEST>ok</USER_REQUEST>"}) + "\n",
            encoding="utf-8",
        )
        old_env = os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
        try:
            os.environ["ANTIGRAVITY_CONVERSATION_ID"] = conv_id
            self.assertTrue(prepare_dialogue._validate_antigravity_paths(raw_transcript, valid_journal, self.root, resolved_root, unified_out, unified_out.resolve(strict=False)))
            os.environ["ANTIGRAVITY_CONVERSATION_ID"] = "00000000-0000-0000-0000-000000000000"
            self.assertFalse(prepare_dialogue._validate_antigravity_paths(raw_transcript, valid_journal, self.root, resolved_root, unified_out, unified_out.resolve(strict=False)))
        finally:
            if old_env is None:
                os.environ.pop("ANTIGRAVITY_CONVERSATION_ID", None)
            else:
                os.environ["ANTIGRAVITY_CONVERSATION_ID"] = old_env


if __name__ == "__main__":
    unittest.main()
