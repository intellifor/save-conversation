from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


SKILL_ROOT = Path(__file__).resolve().parents[1]

# Root-level translations of README.md, exempt from the English-only check by exact name.
TRANSLATED_READMES = frozenset({"README.zh-CN.md", "README.ja.md", "README.ko.md"})
# Private Forgejo-only directories exempt from the English-only check (stripped before GitHub sync).
PRIVATE_NON_ENGLISH_DIRS = frozenset({".marketing"})


def _repository_files() -> list[Path]:
    """Tracked and untracked-but-not-ignored files; ignored local artifacts are not repository content."""

    try:
        listing = subprocess.run(
            ["git", "-C", str(SKILL_ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8")
        candidates = [SKILL_ROOT / name for name in listing.split("\0") if name]
    except (OSError, subprocess.CalledProcessError):
        candidates = [p for p in SKILL_ROOT.rglob("*") if ".git" not in p.parts]
    return sorted(p for p in candidates if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")


class SaveConversationSkillStandardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.skill_path = SKILL_ROOT / "SKILL.md"
        cls.skill = cls.skill_path.read_text(encoding="utf-8")
        cls.readme = (SKILL_ROOT / "README.md").read_text(encoding="utf-8")
        cls.dialogue_template = (SKILL_ROOT / "references/dialogue-record-template.md").read_text(encoding="utf-8")
        cls.summary_template = (SKILL_ROOT / "references/conversation-note-template.md").read_text(encoding="utf-8")
        cls.policy = (SKILL_ROOT / "references/dialogue-capture-policy.md").read_text(encoding="utf-8")
        cls.export = (SKILL_ROOT / "references/dialogue-export.md").read_text(encoding="utf-8")

    def test_conforms_to_agentskills_single_skill_repository_standard(self) -> None:
        all_skill_mds = [
            p.relative_to(SKILL_ROOT).as_posix()
            for p in _repository_files()
            if p.name == "SKILL.md"
        ]
        self.assertEqual(all_skill_mds, ["SKILL.md"])

        match = re.match(r"^---\n(.*?)\n---\n", self.skill, re.DOTALL)
        self.assertIsNotNone(match)
        frontmatter = match.group(1)  # type: ignore[union-attr]
        self.assertRegex(frontmatter, r"(?m)^name:\s*save-conversation\s*$")
        self.assertRegex(frontmatter, r"(?m)^description:\s*")
        self.assertRegex(frontmatter, r"(?m)^license:\s*MIT\s*$")
        self.assertRegex(frontmatter, r"(?m)^compatibility:\s*")

        self.assertTrue(self.readme.startswith("# Save Conversation SKILL\n\n"))
        self.assertIn("[Agent Skills (agentskills.io)](https://agentskills.io)", self.readme)
        self.assertTrue((SKILL_ROOT / "scripts/prepare_dialogue.py").is_file())
        self.assertTrue((SKILL_ROOT / "scripts/export_dialogue.py").is_file())
        self.assertTrue((SKILL_ROOT / "assets/conversations-readme.md").is_file())

    def test_repository_contains_english_only_text(self) -> None:
        cjk_re = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")
        for path in _repository_files():
            if path.suffix == ".png":
                continue  # Binary images carry no text to scan.
            rel_path = path.relative_to(SKILL_ROOT)
            if rel_path.as_posix() in TRANSLATED_READMES:
                continue  # Translated READMEs are allowed to contain non-English text.
            if rel_path.parts and rel_path.parts[0] in PRIVATE_NON_ENGLISH_DIRS:
                continue  # Private marketing drafts may contain non-English copy or media.
            content = path.read_text(encoding="utf-8")
            self.assertIsNone(cjk_re.search(content), f"Found non-English CJK character in {path}")

    def test_copied_skill_directory_works_standalone_in_any_harness(self) -> None:
        """Simulate `npx skills add -g` installing only SKILL.md, scripts/, references/, assets/ into `~/.agents/skills/save-conversation`."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            installed_skill = base / "global-agent-home/.agents/skills/save-conversation"
            installed_skill.mkdir(parents=True)
            (installed_skill / "SKILL.md").write_bytes(self.skill_path.read_bytes())
            for subdir in ("scripts", "references", "assets"):
                subprocess.run(["cp", "-R", str(SKILL_ROOT / subdir), str(installed_skill / subdir)], check=True)

            repo = base / "target-repo"
            repo.mkdir()
            subprocess.run(["git", "init", "--quiet", str(repo)], check=True)

            raw_turns = repo / ".save-conversation/raw/turns.json"
            raw_turns.parent.mkdir(parents=True)
            raw_turns.write_text(
                json.dumps([
                    {"role": "user", "content": "Please evaluate the API boundary api_key=sec_123"},
                    {"role": "assistant", "kind": "commentary", "content": "Inspecting module boundaries."},
                    {"role": "assistant", "kind": "final", "content": "Recommend a shared contract package."},
                ]),
                encoding="utf-8",
            )
            prepared = repo / ".save-conversation/prepared/turns.json"
            prep_res = subprocess.run(
                [
                    sys.executable,
                    str(installed_skill / "scripts/prepare_dialogue.py"),
                    "--messages-file", str(raw_turns),
                    "--repo-root", str(repo),
                    "--output", str(prepared),
                    "--tool", "cursor",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(prep_res.returncode, 0, prep_res.stderr)

            status_before_export = subprocess.check_output(["git", "-C", str(repo), "status", "--porcelain"], text=True)
            self.assertEqual(status_before_export, "")

            inspect_res = subprocess.run(
                [
                    sys.executable,
                    str(installed_skill / "scripts/export_dialogue.py"),
                    "--prepared", str(prepared),
                    "--repo-root", str(repo),
                    "--tool", "cursor",
                    "--inspect",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(inspect_res.returncode, 0, inspect_res.stderr)
            meta = json.loads(inspect_res.stdout)
            self.assertEqual(meta["tool"], "cursor")
            self.assertEqual(meta["capture_mode"], "context-staged")

            review = repo / ".save-conversation/prepared/turns-review.json"
            review.write_text(
                json.dumps({
                    "schema_version": 1,
                    "prepared_sha256": meta["prepared_sha256"],
                    "decisions": [{"index": i, "action": "keep"} for i in range(meta["message_count"])],
                }),
                encoding="utf-8",
            )
            dialogue_out = repo / "docs/notes/conversations/2026-12-02-api-design-dialogue.md"
            note_out = repo / "docs/notes/conversations/2026-12-02-api-design.md"
            exp_res = subprocess.run(
                [
                    sys.executable,
                    str(installed_skill / "scripts/export_dialogue.py"),
                    "--prepared", str(prepared),
                    "--review", str(review),
                    "--repo-root", str(repo),
                    "--output", str(dialogue_out),
                    "--note", str(note_out),
                    "--title", "API Contract Design",
                    "--date", "2026-12-02",
                    "--tool", "cursor",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(exp_res.returncode, 0, exp_res.stderr)
            template_headings = [line for line in self.summary_template.splitlines() if line.startswith("## ")]
            self.assertEqual(len(template_headings), 6)
            note_out.write_text(
                "# API Contract Design\n\n- Status: NON-AUTHORITATIVE\n"
                "- Dialogue Record: [2026-12-02-api-design-dialogue](2026-12-02-api-design-dialogue.md)\n"
                + "".join(f"\n{heading}\n\n- None\n" for heading in template_headings),
                encoding="utf-8",
            )

            ver_res = subprocess.run(
                [
                    sys.executable,
                    str(installed_skill / "scripts/export_dialogue.py"),
                    "--verify",
                    "--prepared", str(prepared),
                    "--review", str(review),
                    "--repo-root", str(repo),
                    "--output", str(dialogue_out),
                    "--note", str(note_out),
                    "--title", "API Contract Design",
                    "--date", "2026-12-02",
                    "--tool", "cursor",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(ver_res.returncode, 0, ver_res.stderr)
            rendered = dialogue_out.read_text(encoding="utf-8")
            self.assertIn("- Tool: cursor", rendered)
            self.assertIn("- Capture Mode: context-staged", rendered)
            self.assertNotIn("sec_123", rendered)

    def test_requires_dual_linked_artifacts_and_non_authoritative_dialogue(self) -> None:
        self.assertIn("mutually linked", self.skill)
        self.assertIn("YYYY-MM-DD-<topic>-dialogue.md", self.skill)
        self.assertIn("YYYY-MM-DD-<topic>.md", self.skill)
        self.assertIn("NON-AUTHORITATIVE", self.dialogue_template)
        self.assertIn("Summary Note", self.dialogue_template)
        self.assertIn("Dialogue Record", self.summary_template)

    def test_first_use_asks_for_output_directory_and_persists_choice(self) -> None:
        self.assertIn("First-use output directory choice", self.skill)
        step = next(line for line in self.skill.splitlines() if "First-use output directory choice" in line)
        for phrase in (
            "ask the user once",
            "`output_dir` in `.save-conversation.json`",
            "also when the user keeps the default",
            "merging into an existing file",
            "non-interactive",
        ):
            self.assertIn(phrase, step)
        sys.path.insert(0, str(SKILL_ROOT / "scripts"))
        try:
            import export_dialogue
        finally:
            sys.path.pop(0)
        self.assertIn(f"`{export_dialogue.DEFAULT_NOTES_DIR.as_posix()}`", step)
        for prefix in export_dialogue._FORBIDDEN_OUTPUT_PREFIXES:
            self.assertIn(f"`{prefix}`", step)
        self.assertIn("asks once", self.readme)

    def test_semantic_review_and_read_only_verify_are_enforced(self) -> None:
        self.assertIn("semantic sanitization review", self.skill)
        for phrase in ("customer-content", "license", "system-prompt", "model-weights-path"):
            self.assertIn(phrase, self.skill)
        for field in ('"prepared_sha256"', '"decisions"', '"index"', '"spans"'):
            self.assertIn(field, self.export)
        instructions = self.skill + self.export
        self.assertIn("--verify", instructions)
        self.assertIn("git add -N", instructions)
        self.assertIn("git reset", instructions)
        self.assertIn("byte-for-byte", instructions)
        self.assertIn("blank-at-eol", instructions)


if __name__ == "__main__":
    unittest.main()
