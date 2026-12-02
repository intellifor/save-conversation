#!/usr/bin/env python3
"""Export reviewed visible messages without asking a model to reproduce them."""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from typing import Any


_SPEC = importlib.util.spec_from_file_location("dialogue_preparation", Path(__file__).with_name("prepare_dialogue.py"))
assert _SPEC is not None and _SPEC.loader is not None
preparation = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(preparation)

MAX_FILE_BYTES = 256 * 1024
DEFAULT_NOTES_DIR = Path("docs/notes/conversations")
CONFIG_FILENAME = ".save-conversation.json"
_FORBIDDEN_OUTPUT_PREFIXES = {".git", ".claude", ".codex", ".antigravity", ".agents", ".save-conversation"}
CATEGORIES = {
    "credential",
    "local-path",
    "customer-content",
    "system-prompt",
    "skill-content",
    "license",
    "model-weights-path",
    "tool-output",
    "platform-metadata",
    "private-identifier",
    "other-sensitive",
}
FILTER_CATEGORIES = {
    "navigation",
    "git-operation",
    "save-command",
    "platform-wrapper",
    "embedded-control-lines",
    "unsupported-source",
    "semantic-omission",
}
LEGACY_TOOL_ROOTS = {
    "codex": Path(".codex/transcripts/prepared"),
    "claude-code": Path(".claude/prepared"),
    "antigravity": Path(".antigravity/prepared"),
}
UNIFIED_PREPARED_ROOT = Path(".save-conversation/prepared")
_NAME_RE = re.compile(r"\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*\.md")
_WARNING_RE = re.compile(
    r"(?:Line \d+ (?:is not valid JSON|uses an unknown schema(?: \(type: [a-z0-9][a-z0-9_-]{0,39}\))?"
    r"|has invalid message fields|has an unsupported message source)\."
    r"|Capture status: (?:transcript-unavailable|unsupported-transcript-format|unknown)\."
    r"|No visible messages available for export\."
    r"|The host harness did not expose a readable local session transcript; "
    r"visible turns were staged from the active session context and deterministically filtered and sanitized\.)"
)


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("invalid dialogue export input")


def _integer(value: Any) -> bool:
    return type(value) is int and value >= 0


def _safe_path(path: Path, root: Path) -> Path:
    """Confine path inside repository root and reject symlinks at every segment."""

    relative = Path(os.path.abspath(path)).relative_to(Path(os.path.abspath(root)))
    current = root.resolve(strict=True)
    for segment in relative.parts:
        current = current / segment
        _require(not current.is_symlink())
    return current


def _load_repo_config(root: Path) -> dict[str, Any]:
    resolved_root = root.resolve(strict=True)
    config_path = resolved_root / CONFIG_FILENAME
    try:
        metadata = config_path.lstat()
    except FileNotFoundError:
        return {}
    _require(stat.S_ISREG(metadata.st_mode))
    payload = json.loads(config_path.read_bytes())
    _require(isinstance(payload, dict))
    return payload


def _configured_notes_dir(root: Path) -> Path:
    """Read optional output_dir from .save-conversation.json; default to docs/notes/conversations."""

    payload = _load_repo_config(root)
    raw_dir = payload.get("output_dir", str(DEFAULT_NOTES_DIR))
    _require(isinstance(raw_dir, str) and bool(raw_dir.strip()))
    candidate = Path(raw_dir)
    _require(not candidate.is_absolute() and bool(candidate.parts))
    _require(all(part not in {"", ".", ".."} for part in candidate.parts))
    _require(candidate.parts[0] not in _FORBIDDEN_OUTPUT_PREFIXES)
    return candidate


def _require_captured_only(root: Path) -> bool:
    payload = _load_repo_config(root)
    flag = payload.get("require_captured_source", False)
    _require(isinstance(flag, bool))
    return flag


def _allowed_private_roots(tool: str | None) -> list[Path]:
    if tool is None:
        return [UNIFIED_PREPARED_ROOT, *LEGACY_TOOL_ROOTS.values()]
    _require(preparation.is_valid_tool_name(tool))
    roots = [UNIFIED_PREPARED_ROOT]
    if tool in LEGACY_TOOL_ROOTS:
        roots.append(LEGACY_TOOL_ROOTS[tool])
    return roots


def _private_path(path: Path, root: Path, tool: str | None) -> Path:
    safe = _safe_path(path, root)
    relative = safe.relative_to(root.resolve())
    roots = _allowed_private_roots(tool)
    _require(any(relative.is_relative_to(prefix) and relative != prefix for prefix in roots))
    _require(safe.suffix == ".json" and safe.is_file())
    return safe


def _document_path(path: Path, root: Path) -> Path:
    safe = _safe_path(path, root)
    notes_dir = _configured_notes_dir(root)
    _require(safe.parent == root.resolve() / notes_dir)
    _require(_NAME_RE.fullmatch(safe.name) is not None)
    return safe


def _load_prepared(path: Path, root: Path, tool: str | None) -> tuple[dict[str, Any], str]:
    safe = _private_path(path, root, tool)
    raw = safe.read_bytes()
    payload = json.loads(raw)
    _require(isinstance(payload, dict) and payload.get("schema_version") == 1)
    actual_tool = payload.get("tool")
    _require(preparation.is_valid_tool_name(actual_tool))
    _require(tool is None or actual_tool == tool)
    _private_path(path, root, actual_tool)
    capture_mode = payload.get("capture_mode", "transcript-captured")
    _require(isinstance(capture_mode, str) and capture_mode in preparation.CAPTURE_MODES)
    if _require_captured_only(root):
        _require(capture_mode == "transcript-captured")
    _require(payload.get("completeness") in {"COMPLETE", "PARTIAL"})
    if capture_mode == "context-staged":
        _require(payload.get("completeness") == "PARTIAL")
    _require(isinstance(payload.get("warnings"), list))
    counts = payload.get("filtered_counts")
    _require(isinstance(counts, dict) and all(key in FILTER_CATEGORIES and _integer(value) for key, value in counts.items()))
    _require(_integer(payload.get("redaction_count")))
    messages = payload.get("messages")
    _require(isinstance(messages, list))
    for message in messages:
        _require(isinstance(message, dict) and set(message) == {"source", "role", "kind", "content"})
        _require(preparation.allowed_message(
            actual_tool,
            message.get("source"),
            message.get("role"),
            message.get("kind"),
            capture_mode=capture_mode,
        ))
        _require(isinstance(message.get("content"), str))
    return payload, hashlib.sha256(raw).hexdigest()


def _review_messages(payload: dict[str, Any], digest: str, review: Any) -> tuple[list[dict[str, str]], dict[str, int], int, int]:
    _require(isinstance(review, dict) and set(review) == {"schema_version", "prepared_sha256", "decisions"})
    _require(review["schema_version"] == 1 and review["prepared_sha256"] == digest)
    decisions = review["decisions"]
    messages = payload["messages"]
    _require(isinstance(decisions, list) and len(decisions) == len(messages))
    by_index: dict[int, dict[str, Any]] = {}
    for decision in decisions:
        _require(isinstance(decision, dict))
        index = decision.get("index")
        _require(_integer(index) and index < len(messages) and index not in by_index)
        by_index[index] = decision
    kept: list[dict[str, str]] = []
    semantic_counts: dict[str, int] = {}
    omissions = redactions = 0
    for index, message in enumerate(messages):
        decision = by_index[index]
        action = decision.get("action")
        content = message["content"]
        if action == "keep":
            _require(set(decision) == {"index", "action"})
        elif action == "omit":
            _require(set(decision) == {"index", "action", "category"})
            category = decision["category"]
            _require(isinstance(category, str) and category in CATEGORIES)
            semantic_counts[category] = semantic_counts.get(category, 0) + 1
            omissions += 1
            continue
        elif action == "redact":
            _require(set(decision) == {"index", "action", "spans"})
            spans = decision["spans"]
            _require(isinstance(spans, list) and bool(spans))
            validated = []
            for span in spans:
                _require(isinstance(span, dict) and set(span) == {"start", "end", "category"})
                start, end, category = span["start"], span["end"], span["category"]
                _require(_integer(start) and _integer(end) and start < end <= len(content))
                _require(isinstance(category, str) and category in CATEGORIES)
                validated.append((start, end, category))
            validated.sort()
            _require(all(left[1] <= right[0] for left, right in zip(validated, validated[1:])))
            for start, end, category in reversed(validated):
                content = content[:start] + f"[REDACTED: {category}]" + content[end:]
                semantic_counts[category] = semantic_counts.get(category, 0) + 1
                redactions += 1
        else:
            raise ValueError("unsupported review action")
        kept.append({"role": message["role"], "kind": message["kind"], "content": content})
    return kept, semantic_counts, omissions, redactions


def _counts(counts: dict[str, int]) -> str:
    return "; ".join(f"{key}: {value}" for key, value in sorted(counts.items()) if value) or "none"


def _render(title: str, export_date: str, tool: str, note: Path, messages: list[dict[str, str]],
            result: dict[str, Any], previous: Path | None = None, following: Path | None = None) -> str:
    capture_line = (
        f"- Capture Mode: {result['capture_mode']}\n"
        if result.get("capture_mode") and result["capture_mode"] != "transcript-captured"
        else ""
    )
    text = (
        f"# {title}: Visible Dialogue Record\n\n"
        f"- Status: NON-AUTHORITATIVE\n- Completeness: {result['completeness']}\n"
        f"- Tool: {tool}\n"
        f"{capture_line}"
        f"- Date: {export_date}\n- Summary Note: [{note.stem}]({note.name})\n"
        f"- Deterministic Filtering: {_counts(result['filtered_counts'])}\n"
        f"- Redactions: {result['redaction_count']}\n- Semantic Review: {_counts(result['semantic_counts'])}\n\n"
        "> This document preserves reviewed, filtered, and sanitized conversation turns for communication context only. "
        "It is not an authoritative source of truth and does not override project specifications.\n"
    )
    if result["warnings"]:
        text += "\n## Known Gaps\n\n" + "\n".join(f"- {warning}" for warning in result["warnings"]) + "\n"
    if previous or following:
        navigation = []
        if previous:
            navigation.append(f"[Previous Part]({previous.name})")
        if following:
            navigation.append(f"[Next Part]({following.name})")
        text += "\n" + " · ".join(navigation) + "\n"
    text += "\n## Dialogue\n"
    for message in messages:
        label = "User" if message["role"] == "user" else (
            "Assistant (Final)" if message["kind"] == "final" else "Assistant (Commentary)"
        )
        text += f"\n### {label}\n\n{message['content']}\n"
    return text


def _documents(output: Path, title: str, export_date: str, tool: str, note: Path,
               messages: list[dict[str, str]], result: dict[str, Any]) -> list[tuple[Path, str]]:
    def render(group: list[dict[str, str]], previous: Path | None = None, following: Path | None = None) -> str:
        return _render(title, export_date, tool, note, group, result, previous, following)

    single = render(messages)
    if len(single.encode("utf-8")) <= MAX_FILE_BYTES:
        return [(output, single)]

    def part(index: int) -> Path:
        return output.with_name(f"{output.stem}-{index:02d}.md")

    groups: list[list[dict[str, str]]] = [[]]
    for message in messages:
        index = len(groups)
        candidate = groups[-1] + [message]
        if len(render(candidate, part(index - 1) if index > 1 else None, part(index + 1)).encode("utf-8")) > MAX_FILE_BYTES:
            _require(bool(groups[-1]))
            groups.append([])
            index += 1
            _require(len(render([message], part(index - 1), part(index + 1)).encode("utf-8")) <= MAX_FILE_BYTES)
        groups[-1].append(message)
    return [(part(index), render(group, part(index - 1) if index > 1 else None,
                                  part(index + 1) if index < len(groups) else None))
            for index, group in enumerate(groups, 1)]


def _publish(documents: list[tuple[Path, str]]) -> None:
    """Stage and atomically hard-link all volumes; clean up only newly created files on failure."""

    _require(all(not path.exists() and not path.is_symlink() for path, _ in documents))
    temporary_files: list[tuple[Path, Path]] = []
    published: list[Path] = []
    try:
        for path, text in documents:
            _require(len(text.encode("utf-8")) <= MAX_FILE_BYTES)
            path.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temporary_value = tempfile.mkstemp(prefix=".dialogue-", dir=path.parent)
            temporary = Path(temporary_value)
            temporary_files.append((temporary, path))
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
        for temporary, path in temporary_files:
            os.link(temporary, path)
            published.append(path)
    except OSError:
        for path in published:
            path.unlink(missing_ok=True)
        raise
    finally:
        for temporary, _ in temporary_files:
            temporary.unlink(missing_ok=True)


def _check_document(path: Path, *, verbatim: bool) -> None:
    """Validate whitespace on untracked/tracked files without modifying the Git index."""

    whitespace = ("-blank-at-eol,-blank-at-eof,-space-before-tab" if verbatim
                  else "blank-at-eol,blank-at-eof,space-before-tab")
    command = ["git", "--no-pager", "-c", f"core.whitespace={whitespace}"]
    command += ["diff", "--no-ext-diff", "--no-textconv", "--no-index", "--check", "--", os.devnull, str(path)]
    check = subprocess.run(command, cwd=path.parent, capture_output=True, timeout=30, check=False)
    _require(check.returncode in {0, 1} and not check.stdout and not check.stderr)


class NoteStructureError(ValueError):
    """Summary note skeleton problem; the message holds only fixed strings and volume file names."""


NOTE_REQUIRED_HEADINGS = (
    "## Context",
    "## Confirmed Decisions",
    "## Candidate Options & Rationale",
    "## Rejected or Deferred Options",
    "## Open Questions",
    "## Follow-Up Actions",
)


def _check_note_structure(note: Path, volumes: list[Path]) -> None:
    """Require the summary note to keep the template skeleton and link every dialogue volume."""

    try:
        text = note.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise NoteStructureError("summary note is not readable UTF-8 text") from None
    lines = [line.rstrip() for line in text.splitlines()]
    problems = []
    if "- Status: NON-AUTHORITATIVE" not in lines:
        problems.append("missing '- Status: NON-AUTHORITATIVE' line")
    problems += [f"missing heading '{heading}'" for heading in NOTE_REQUIRED_HEADINGS if heading not in lines]
    problems += [f"missing link to {path.name}" for path in volumes if f"]({path.name})" not in text]
    if problems:
        raise NoteStructureError("summary note does not follow the note template: " + "; ".join(problems))


def _verify_documents(documents: list[tuple[Path, str]], output: Path, note: Path, root: Path) -> None:
    """Recompute and compare all volumes byte-for-byte without mutating files or staging area."""

    expected = {path for path, _ in documents}
    existing = set(output.parent.glob(f"{output.stem}-[0-9]*.md"))
    if output.exists() or output.is_symlink():
        existing.add(output)
    _require(existing == expected)
    for path, text in documents:
        _document_path(path, root.resolve(strict=True))
        _require(path.is_file() and path.read_bytes() == text.encode("utf-8"))
    _require(note.is_file())
    _check_note_structure(note, [path for path, _ in documents])
    for path, _ in documents:
        _check_document(path, verbatim=True)
    _check_document(note, verbatim=False)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--tool", help="Harness identifier in lowercase kebab-case")
    parser.add_argument("--prepared", type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--missing-source", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--note", type=Path)
    parser.add_argument("--title")
    parser.add_argument("--date")
    args = parser.parse_args()
    try:
        if args.tool is not None:
            _require(preparation.is_valid_tool_name(args.tool))
        if args.inspect:
            _require(args.prepared is not None and args.review is None and not args.missing_source and not args.verify)
            payload, digest = _load_prepared(args.prepared, args.repo_root, args.tool)
            print(json.dumps({
                "prepared_sha256": digest,
                "message_count": len(payload["messages"]),
                "tool": payload["tool"],
                "capture_mode": payload.get("capture_mode", "transcript-captured"),
            }))
            return 0
        _require(args.tool is not None and args.output is not None and args.note is not None)
        _require(isinstance(args.title, str) and re.fullmatch(r"[^\r\n\x00-\x1f]{1,200}", args.title) is not None)
        _require(isinstance(args.date, str) and date.fromisoformat(args.date).isoformat() == args.date)
        output = _document_path(args.output, args.repo_root)
        note = _document_path(args.note, args.repo_root)
        _require(output != note and output.stem.endswith("-dialogue"))
        if not args.verify:
            _require(not output.exists())
            _require(not any(output.parent.glob(f"{output.stem}-[0-9]*.md")))
        if args.missing_source:
            _require(args.prepared is None and args.review is None)
            messages: list[dict[str, str]] = []
            result: dict[str, Any] = {
                "completeness": "PARTIAL",
                "capture_mode": "missing-source",
                "filtered_counts": {},
                "redaction_count": 0,
                "semantic_counts": {},
                "warnings": ["No captured message source was available for this session; missing turns were not reconstructed."],
            }
        else:
            _require(args.prepared is not None and args.review is not None)
            payload, digest = _load_prepared(args.prepared, args.repo_root, args.tool)
            review_path = _private_path(args.review, args.repo_root, args.tool)
            _require(review_path != _private_path(args.prepared, args.repo_root, args.tool))
            review = json.loads(review_path.read_bytes())
            messages, semantic_counts, omissions, redactions = _review_messages(payload, digest, review)
            warnings = [
                warning if isinstance(warning, str) and _WARNING_RE.fullmatch(warning)
                else "Unrecognized capture warning encountered; missing turns were not reconstructed."
                for warning in payload["warnings"]
            ]
            if omissions:
                warnings.append("Semantic review omitted messages that could not be safely retained.")
            if not messages:
                warnings.append("No reviewed messages remained available for export.")
            filtered = dict(payload["filtered_counts"])
            if omissions:
                filtered["semantic-omission"] = filtered.get("semantic-omission", 0) + omissions
            capture_mode = payload.get("capture_mode", "transcript-captured")
            result = {
                "completeness": "PARTIAL" if warnings or payload["completeness"] == "PARTIAL" or capture_mode != "transcript-captured" else "COMPLETE",
                "capture_mode": capture_mode,
                "filtered_counts": filtered,
                "redaction_count": payload["redaction_count"] + redactions,
                "semantic_counts": semantic_counts,
                "warnings": list(dict.fromkeys(warnings)),
            }
        title, extra_redactions = preparation._redact(args.title, args.repo_root)
        result["redaction_count"] += extra_redactions
        documents = _documents(output, title, args.date, args.tool, note, messages, result)
        if args.verify:
            _verify_documents(documents, output, note, args.repo_root)
            result["verified"] = True
        else:
            _publish(documents)
        result["files"] = [str(path) for path, _ in documents]
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except NoteStructureError as error:
        print(f"Dialogue verification failed: {error}", file=sys.stderr)
        return 2
    except (OSError, TypeError, ValueError, UnicodeError, KeyError, subprocess.TimeoutExpired):
        operation = "verification" if args.verify else "export"
        print(f"Dialogue {operation} failed: check source, review coverage, paths, documents and the 256 KiB limit.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
