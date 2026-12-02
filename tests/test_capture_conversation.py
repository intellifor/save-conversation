from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts/hooks/conversation_capture.py"
SPEC = importlib.util.spec_from_file_location("conversation_capture", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
capture = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(capture)


class CaptureConversationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name) / "repo"
        self.cwd = self.root / "subdir"
        self.cwd.mkdir(parents=True)
        self.transcript = Path(self.temporary_directory.name) / "rollout.jsonl"
        records = [
            {"type": "response_item", "payload": {"type": "message", "role": "assistant", "phase": "commentary", "id": "c1", "content": [{"type": "output_text", "text": "Progress commentary"}]}},
            {"type": "response_item", "payload": {"type": "reasoning", "summary": "Hidden reasoning"}},
            {"type": "response_item", "payload": {"type": "function_call", "name": "shell"}},
            {"type": "event_msg", "payload": {"type": "agent_message", "phase": "final", "id": "f1", "message": "Final answer"}},
        ]
        self.transcript.write_text("".join(json.dumps(item) + "\n" for item in records), encoding="utf-8")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def event(self, name: str, **values: str) -> dict[str, str]:
        event = {
            "session_id": "thr_123",
            "transcript_path": str(self.transcript),
            "cwd": str(self.cwd),
            "hook_event_name": name,
            "turn_id": "turn_1",
        }
        event.update(values)
        return event

    def read_events(self, journal: Path) -> list[dict[str, object]]:
        return [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()]

    def test_user_prompt_is_captured_exactly_with_private_permissions(self) -> None:
        prompt = "First line\n\n```python\nprint('x')\n```"
        journal = capture.capture_event(self.event("UserPromptSubmit", prompt=prompt), self.root)
        assert journal is not None
        events = self.read_events(journal)
        self.assertEqual(events[0]["content"], prompt)
        self.assertEqual(events[0]["role"], "user")
        self.assertEqual(stat.S_IMODE(journal.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(journal.parent.stat().st_mode), 0o700)

    def test_precompact_captures_only_visible_assistant_messages(self) -> None:
        journal = capture.capture_event(self.event("PreCompact"), self.root)
        assert journal is not None
        text = json.dumps(self.read_events(journal))
        self.assertIn("Progress commentary", text)
        self.assertIn("Final answer", text)
        self.assertNotIn("Hidden reasoning", text)
        self.assertNotIn("shell", text)

    def test_final_answer_phase_is_captured_as_final(self) -> None:
        record = {"type": "response_item", "payload": {"type": "message", "role": "assistant", "phase": "final_answer", "id": "fa1", "content": [{"type": "output_text", "text": "Newer final answer"}]}}
        self.transcript.write_text(json.dumps(record) + "\n", encoding="utf-8")
        journal = capture.capture_event(self.event("PreCompact"), self.root)
        assert journal is not None
        messages = [e for e in self.read_events(journal) if e.get("event") == "message"]
        self.assertEqual([(m["kind"], m["content"]) for m in messages], [("final", "Newer final answer")])

    def test_stop_deduplicates_transcript_final_and_fallback(self) -> None:
        journal = capture.capture_event(self.event("Stop", last_assistant_message="Final answer"), self.root)
        assert journal is not None
        events = self.read_events(journal)
        self.assertEqual(sum(event.get("content") == "Final answer" for event in events), 1)

    def test_repeated_transcript_scan_is_idempotent(self) -> None:
        first = capture.capture_event(self.event("PreCompact"), self.root)
        second = capture.capture_event(self.event("PreCompact", turn_id="turn_2"), self.root)
        self.assertEqual(first, second)
        assert second is not None
        self.assertEqual(len([event for event in self.read_events(second) if event["event"] == "message"]), 2)

    def test_save_trigger_scans_transcript_and_returns_private_context(self) -> None:
        event = self.event("UserPromptSubmit", prompt="$save-conversation")
        journal = capture.capture_event(event, self.root)
        output = capture.hook_output(event, journal)
        assert journal is not None
        self.assertIn(str(journal), output["hookSpecificOutput"]["additionalContext"])
        events = self.read_events(journal)
        self.assertEqual(events[-1]["kind"], "save-command")
        self.assertTrue(any(event.get("content") == "Progress commentary" for event in events))

    def test_unknown_transcript_format_records_partial_status(self) -> None:
        self.transcript.write_text('{"type":"future_format","payload":{}}\n', encoding="utf-8")
        journal = capture.capture_event(self.event("PreCompact"), self.root)
        assert journal is not None
        self.assertEqual(self.read_events(journal)[0]["code"], "unsupported-transcript-format")

    def test_unsafe_session_and_outside_cwd_are_safe(self) -> None:
        journal = capture.capture_event(self.event("UserPromptSubmit", session_id="../../bad/session$id", prompt="x"), self.root)
        assert journal is not None
        self.assertEqual(journal.parent, (self.root / ".codex/transcripts/live").resolve())
        self.assertNotIn("..", journal.name)
        outside = Path(self.temporary_directory.name) / "outside"
        outside.mkdir()
        self.assertIsNone(capture.capture_event(self.event("UserPromptSubmit", cwd=str(outside), prompt="x"), self.root))

    def test_symlink_journal_is_rejected(self) -> None:
        live = self.root / ".codex/transcripts/live"
        live.mkdir(parents=True)
        target = Path(self.temporary_directory.name) / "target"
        target.write_text("safe", encoding="utf-8")
        (live / "thr_123.jsonl").symlink_to(target)
        self.assertIsNone(capture.capture_event(self.event("UserPromptSubmit", prompt="x"), self.root))
        self.assertEqual(target.read_text(encoding="utf-8"), "safe")

    def test_unwritable_journal_does_not_block_hook(self) -> None:
        with mock.patch.object(capture, "_append_events", side_effect=PermissionError("read-only")):
            result = capture.capture_event(self.event("UserPromptSubmit", prompt="x"), self.root)
        self.assertIsNone(result)

    def test_stop_command_outputs_required_json_object_in_any_git_repo(self) -> None:
        subprocess.run(["git", "init", "--quiet", str(self.root)], check=True, capture_output=True)
        event = {
            "session_id": "manual-capture-test",
            "transcript_path": str(self.transcript),
            "cwd": str(self.root),
            "hook_event_name": "Stop",
            "last_assistant_message": "done",
        }
        result = subprocess.run([sys.executable, str(SCRIPT_PATH)], input=json.dumps(event), text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {})
        self.assertEqual(result.stderr, "")
        journal = self.root / ".codex/transcripts/live/manual-capture-test.jsonl"
        self.assertTrue(journal.is_file())


if __name__ == "__main__":
    unittest.main()
