from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts/export_dialogue.py"


class ExportDialogueTests(unittest.TestCase):
    """Exercise the public exporter across arbitrary standard harness identifiers."""

    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name) / "repo"
        self.root.mkdir()
        self.notes = self.root / "docs/notes/conversations"
        self.note = self.notes / "2026-10-09-topic.md"
        self.output = self.notes / "2026-10-09-topic-dialogue.md"
        self.prepared = self.root / ".save-conversation/prepared/session.json"
        self.review = self.prepared.with_name("session-review.json")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    @staticmethod
    def user(content: str) -> dict[str, str]:
        return {"source": "UserPromptSubmit.prompt", "role": "user", "kind": "prompt", "content": content}

    @staticmethod
    def final(content: str) -> dict[str, str]:
        return {"source": "Stop.last_assistant_message", "role": "assistant", "kind": "final", "content": content}

    def write_artifacts(
        self,
        messages: list[dict[str, str]],
        *,
        tool: str = "claude-code",
        capture_mode: str = "transcript-captured",
        decisions: list[dict] | None = None,
    ) -> None:
        self.prepared.parent.mkdir(parents=True, exist_ok=True)
        completeness = "PARTIAL" if capture_mode == "context-staged" else "COMPLETE"
        payload = {
            "schema_version": 1,
            "tool": tool,
            "capture_mode": capture_mode,
            "completeness": completeness,
            "warnings": [],
            "filtered_counts": {},
            "redaction_count": 0,
            "messages": messages,
        }
        self.prepared.write_text(json.dumps(payload), encoding="utf-8")
        review = {
            "schema_version": 1,
            "prepared_sha256": hashlib.sha256(self.prepared.read_bytes()).hexdigest(),
            "decisions": decisions if decisions is not None else [{"index": index, "action": "keep"} for index in range(len(messages))],
        }
        self.review.write_text(json.dumps(review), encoding="utf-8")

    def run_cli(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPT_PATH), "--repo-root", str(self.root), *arguments], text=True, capture_output=True, check=False)

    def export(self, *, tool: str = "claude-code", missing: bool = False, verify: bool = False) -> subprocess.CompletedProcess[str]:
        source = (["--verify"] if verify else []) + (["--missing-source"] if missing else ["--prepared", str(self.prepared), "--review", str(self.review)])
        return self.run_cli(*source, "--output", str(self.output), "--note", str(self.note), "--title", "Synthetic Topic", "--date", "2026-10-09", "--tool", tool)

    def assert_rejected(self, result: subprocess.CompletedProcess[str], secret: str = "DO_NOT_ECHO") -> None:
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn(secret, result.stdout + result.stderr)
        self.assertFalse(self.output.exists())

    def initialize_git_with_user_staging(self) -> tuple[bytes, bytes]:
        def git(*arguments: str) -> None:
            result = subprocess.run(["git", "-C", str(self.root), *arguments], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
        git("init", "--quiet")
        git("config", "core.whitespace", "blank-at-eol,blank-at-eof,space-before-tab")
        user_file = self.root / "user-change.txt"
        user_file.write_text("user staged content\n", encoding="utf-8")
        git("add", "user-change.txt")
        user_file.write_text("user unstaged content\n", encoding="utf-8")
        return self.git_fingerprint()

    def git_fingerprint(self) -> tuple[bytes, bytes]:
        return ((self.root / ".git/index").read_bytes(), (self.root / ".git/config").read_bytes())

    def note_text(self) -> str:
        return (
            "# Synthetic Summary\n\n"
            "- Status: NON-AUTHORITATIVE\n"
            f"- Dialogue Record: [{self.output.stem}]({self.output.name})\n\n"
            "## Context\n\nSynthetic context.\n\n"
            "## Confirmed Decisions\n\n- Confirmed synthetic conclusion.\n\n"
            "## Candidate Options & Rationale\n\n- None\n\n"
            "## Rejected or Deferred Options\n\n- None\n\n"
            "## Open Questions\n\n- None\n\n"
            "## Follow-Up Actions\n\n- [ ] None\n"
        )

    def write_note(self, text: str | None = None) -> None:
        self.notes.mkdir(parents=True, exist_ok=True)
        self.note.write_text(self.note_text() if text is None else text, encoding="utf-8")

    def test_supports_any_standard_harness_slug_and_enforces_require_captured_source_policy(self) -> None:
        staged_msgs = [
            {"source": "context-staged", "role": "user", "kind": "prompt", "content": "Generic harness prompt"},
            {"source": "context-staged", "role": "assistant", "kind": "final", "content": "Generic harness reply"},
        ]
        for slug in ("cursor", "windsurf", "cline", "gemini-cli", "opencode", "github-copilot"):
            with self.subTest(tool=slug):
                self.write_artifacts(staged_msgs, tool=slug, capture_mode="context-staged")
                res = self.export(tool=slug)
                self.assertEqual(res.returncode, 0, res.stderr)
                text = self.output.read_text(encoding="utf-8")
                self.assertIn(f"- Tool: {slug}", text)
                self.assertIn("- Capture Mode: context-staged", text)
                self.assertIn("- Completeness: PARTIAL", text)
                self.output.unlink()

        (self.root / ".save-conversation.json").write_text(
            json.dumps({"require_captured_source": True}),
            encoding="utf-8",
        )
        self.write_artifacts(staged_msgs, tool="cursor", capture_mode="context-staged")
        self.assert_rejected(self.export(tool="cursor"), secret="Generic harness")

    def test_rejects_invalid_tool_slugs(self) -> None:
        self.write_artifacts([self.user("DO_NOT_ECHO")])
        for bad_tool in ("../evil", "UpperCase", "space name", "-leading"):
            with self.subTest(bad_tool=bad_tool):
                self.assert_rejected(self.export(tool=bad_tool))

    def test_supports_custom_output_dir_and_rejects_internal_or_escaping_dirs(self) -> None:
        self.notes = self.root / "docs/conversations"
        self.note = self.notes / "2026-10-09-topic.md"
        self.output = self.notes / "2026-10-09-topic-dialogue.md"
        config_file = self.root / ".save-conversation.json"
        config_file.write_text(json.dumps({"output_dir": "docs/conversations"}), encoding="utf-8")
        self.write_artifacts([self.user("Public content")])
        self.initialize_git_with_user_staging()
        self.write_note()
        self.assertEqual(self.export().returncode, 0)
        self.assertEqual(self.export(verify=True).returncode, 0)
        self.output.unlink()

        for bad_dir in ("../outside", "/tmp/abs", ".save-conversation/out", ".claude/notes", ".git/notes"):
            with self.subTest(bad_dir=bad_dir):
                config_file.write_text(json.dumps({"output_dir": bad_dir}), encoding="utf-8")
                self.assert_rejected(self.export())

    def test_semantic_omit_redaction_and_verify_preserve_git_state(self) -> None:
        content = "DO_NOT_ECHO trailing spaces  \n\tindented\t \n"
        self.write_artifacts(
            [
                self.user(content),
                self.final("DO_NOT_ECHO omit whole message"),
                self.final("SECRET_ID kept suffix"),
            ],
            decisions=[
                {"index": 0, "action": "keep"},
                {"index": 1, "action": "omit", "category": "customer-content"},
                {"index": 2, "action": "redact", "spans": [{"start": 0, "end": 9, "category": "private-identifier"}]},
            ],
        )
        fingerprint = self.initialize_git_with_user_staging()
        self.write_note()
        self.assertEqual(self.export().returncode, 0)
        record = self.output.read_text(encoding="utf-8")
        self.assertNotIn("omit whole message", record)
        self.assertNotIn("SECRET_ID", record)
        self.assertIn("[REDACTED: private-identifier] kept suffix", record)
        ver = self.export(verify=True)
        self.assertEqual(ver.returncode, 0, ver.stderr)
        self.assertIs(json.loads(ver.stdout)["verified"], True)
        self.assertEqual(self.git_fingerprint(), fingerprint)

    def test_verify_rejects_summary_note_that_ignores_the_template(self) -> None:
        self.write_artifacts([self.user("Synthetic question"), self.final("Synthetic answer")])
        self.assertEqual(self.export().returncode, 0)
        self.write_note("# Free-form Summary\n\nConfirmed synthetic conclusion.\n")
        ver = self.export(verify=True)
        self.assertEqual(ver.returncode, 2)
        self.assertIn("summary note does not follow the note template", ver.stderr)
        self.assertIn("missing heading '## Confirmed Decisions'", ver.stderr)
        self.assertIn(f"missing link to {self.output.name}", ver.stderr)
        self.write_note(self.note_text().replace("## Open Questions\n", "## Questions\n"))
        ver = self.export(verify=True)
        self.assertEqual(ver.returncode, 2)
        self.assertIn("missing heading '## Open Questions'", ver.stderr)
        self.write_note()
        ver = self.export(verify=True)
        self.assertEqual(ver.returncode, 0, ver.stderr)

    def test_typed_unknown_schema_warnings_are_allowlisted_strictly(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("export_dialogue", SCRIPT_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        pattern = module._WARNING_RE
        self.assertIsNotNone(pattern.fullmatch("Line 36 uses an unknown schema."))
        self.assertIsNotNone(pattern.fullmatch("Line 36 uses an unknown schema (type: file-history-delta)."))
        for unsafe in (
            "Line 36 uses an unknown schema (type: Not Safe!).",
            "Line 36 uses an unknown schema (type: " + "a" * 41 + ").",
            "Line 36 uses an unknown schema (type: x) and more.",
        ):
            self.assertIsNone(pattern.fullmatch(unsafe))

    def test_large_dialogue_splits_between_messages_and_rejects_oversize_single_message(self) -> None:
        messages = [self.user(f"MSG_{i}_START\n" + str(i) * (70 * 1024) + f"\nMSG_{i}_END") for i in range(5)]
        self.write_artifacts(messages)
        res = self.export()
        self.assertEqual(res.returncode, 0, res.stderr)
        paths = [Path(p) for p in json.loads(res.stdout)["files"]]
        self.assertGreater(len(paths), 1)
        for p in paths:
            self.assertLessEqual(p.stat().st_size, 256 * 1024)
            p.unlink()

        self.write_artifacts([self.user("DO_NOT_ECHO" + "x" * (256 * 1024))])
        self.assert_rejected(self.export())


if __name__ == "__main__":
    unittest.main()
