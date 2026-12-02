#!/usr/bin/env python3
"""Prepare visible conversation messages for reviewed, sanitized Markdown export.

Works across any Agent Skills compatible harness:
  1. Native transcript / hook journal extraction (`--discover` or `--journal`)
  2. Universal context-staged messages input (`--messages-file`) for harnesses
     that do not expose local session transcripts on disk.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from typing import Any, Mapping


SCHEMA_VERSION = 1
TOOL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){0,7}$")
CAPTURE_MODES = {"transcript-captured", "context-staged"}
FORMATS = ("auto", "hook-journal", "antigravity", "codex", "claude-code")

DEFAULT_WORK_ROOT = Path(".save-conversation")
DEFAULT_PREPARED_ROOT = DEFAULT_WORK_ROOT / "prepared"
COMPAT_PREPARED_ROOTS = (
    DEFAULT_PREPARED_ROOT,
    Path(".codex/transcripts"),
    Path(".codex/transcripts/prepared"),
    Path(".claude/prepared"),
    Path(".antigravity/prepared"),
)

_HOOK_MESSAGES = {
    ("UserPromptSubmit.prompt", "user", "prompt"),
    ("UserPromptSubmit.prompt", "user", "save-command"),
    ("Stop.last_assistant_message", "assistant", "final"),
}
_CODEX_MESSAGES = {
    ("transcript-visible", "assistant", "commentary"),
    ("transcript-visible", "assistant", "final"),
    ("codex-transcript", "user", "prompt"),
    ("codex-transcript", "assistant", "commentary"),
    ("codex-transcript", "assistant", "final"),
}
_CLAUDE_TRANSCRIPT_MESSAGES = {
    ("claude-transcript", "user", "prompt"),
    ("claude-transcript", "assistant", "commentary"),
    ("claude-transcript", "assistant", "final"),
}
_ANTIGRAVITY_MESSAGES = {
    ("antigravity-transcript", "user", "prompt"),
    ("antigravity-transcript", "assistant", "commentary"),
    ("antigravity-transcript", "assistant", "final"),
}
_STAGED_MESSAGES = {
    ("context-staged", "user", "prompt"),
    ("context-staged", "assistant", "commentary"),
    ("context-staged", "assistant", "final"),
}

_ANTIGRAVITY_IGNORED_TYPES = {"GENERIC", "SYSTEM_MESSAGE"}
_ANTIGRAVITY_USER_REQUEST_RE = re.compile(r"<USER_REQUEST>\r?\n?(.*?)\r?\n?</USER_REQUEST>", re.DOTALL)
_ANTIGRAVITY_JOURNAL_RE = re.compile(
    r"^/(?:Users|home)/[^/\s]+/\.gemini/antigravity/brain/"
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/"
    r"\.system_generated/logs/transcript(?:_full)?\.jsonl$"
)
CAPTURE_STATUS_CODES = {"transcript-unavailable", "unsupported-transcript-format", "unknown"}
CONTEXT_STAGED_WARNING = (
    "The host harness did not expose a readable local session transcript; "
    "visible turns were staged from the active session context and deterministically filtered and sanitized."
)

# CJK and fullwidth punctuation that ends a home path. CJK prose has no
# spaces, so without these stops a match would swallow the rest of the sentence.
_CJK_PUNCTUATION = (
    r"\u3001\u3002\u300a\u300b\u300c\u300d\u300e\u300f\u3010\u3011"
    r"\uff01\uff08\uff09\uff0c\uff1a\uff1b\uff1f\u2018\u2019\u201c\u201d"
)
# A credential value stops only at sentence punctuation and closing quotes or brackets.
# Opening quotes and brackets are not stops, so a wrapped value such as a quoted password
# is still redacted instead of failing to match.
_CJK_VALUE_STOPS = (
    r"\u3001\u3002\uff0c\uff1b\uff01\uff1f"
    r"\u300d\u300f\u3011\u300b\uff09\u201d\u2019"
)
# Keywords are matched in ASCII (guarded by an ASCII-only lookbehind, because `\b` fails when
# a keyword directly follows a CJK character) or in Chinese, Japanese, and Korean:
# mima (simplified/traditional), kouling, miyao (simplified/traditional), lingpai;
# pasuwado, anshou-bangou, tokun; bimilbeonho, amho, tokeun.
_SECRET_ASSIGNMENT_RE = re.compile(
    r"(?i)((?<![A-Za-z0-9_])(?:api[_-]?key|access[_-]?token|refresh[_-]?token|secret|password|passwd|cookie|authorization)"
    r"|\u5bc6\u7801|\u5bc6\u78bc|\u53e3\u4ee4|\u5bc6\u94a5|\u5bc6\u9470|\u4ee4\u724c"
    r"|\u30d1\u30b9\u30ef\u30fc\u30c9|\u6697\u8a3c\u756a\u53f7|\u30c8\u30fc\u30af\u30f3"
    r"|\ube44\ubc00\ubc88\ud638|\uc554\ud638|\ud1a0\ud070)"
    r"(\s*[:=\uff1a\uff1d]\s*)([^\s,;" + _CJK_VALUE_STOPS + r"]+)"
)
_BEARER_RE = re.compile(r"(?i)(?<![A-Za-z0-9_])Bearer\s+[A-Za-z0-9._~+/=-]+")
_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [^-\n]*PRIVATE KEY-----.*?-----END [^-\n]*PRIVATE KEY-----",
    re.DOTALL,
)
# A space stays inside the path only while a later "/" follows on the same line through
# path-like characters (for example "Google Drive File Stream/x"). Trailing prose with no
# further "/" is left alone; when in doubt this errs toward over-redaction. Non-ASCII path
# characters (for example CJK directory names) count as path characters, except whitespace
# and CJK punctuation.
_NON_ASCII_PATH_CHAR = r"[^\x00-\x7f\s" + _CJK_PUNCTUATION + r"]"
_HOME_PATH_RE = re.compile(
    r"/(?:Users|home)/[^/\s]+/(?:[A-Za-z0-9._~+/-]|" + _NON_ASCII_PATH_CHAR
    + r"| (?=(?:[A-Za-z0-9._~+ -]|" + _NON_ASCII_PATH_CHAR + r")*/))+"
)
_CONTROL_LINE_RES = (
    re.compile(r"(?i)^\s*(?:continue|go on|proceed|next|next step)\s*[.!]*\s*$"),
    re.compile(r"(?i)^\s*(?:git\s+(?:commit|push|status|diff)|commit|push)\s*[.!]*\s*$"),
    re.compile(r"(?i)^\s*(?:[$/]save-conversation|save\s+(?:this\s+)?conversation|(?:archive|export)\s+this\s+conversation)\s*[.!]*\s*$"),
)
_PLATFORM_WRAPPER_RE = re.compile(
    r"(?s)^\s*(?:"
    r"<(?:environment_context|recommended_plugins|permissions instructions|apps_instructions|user_instructions|"
    r"local-command-caveat|local-command-stdout|command-name|command-message|system-reminder)>.*?</[^>]+>"
    r"|#\s*AGENTS\.md instructions\b.*"
    r")\s*$"
)


def is_valid_tool_name(tool: Any) -> bool:
    return isinstance(tool, str) and len(tool) <= 64 and TOOL_NAME_RE.fullmatch(tool) is not None


def allowed_message(tool: str, source: Any, role: Any, kind: Any, *, capture_mode: str = "transcript-captured") -> bool:
    """Accept only allowlisted visible message signatures; never downgrade unknown kinds."""

    if not is_valid_tool_name(tool) or not all(isinstance(v, str) for v in (source, role, kind)):
        return False
    signature = (source, role, kind)
    if capture_mode == "context-staged":
        return signature in _STAGED_MESSAGES
    if tool == "antigravity":
        return signature in _ANTIGRAVITY_MESSAGES
    if tool == "codex":
        return signature in _HOOK_MESSAGES or signature in _CODEX_MESSAGES
    if tool == "claude-code":
        return signature in _HOOK_MESSAGES or signature in _CLAUDE_TRANSCRIPT_MESSAGES
    return (
        signature in _HOOK_MESSAGES
        or signature in _CODEX_MESSAGES
        or signature in _CLAUDE_TRANSCRIPT_MESSAGES
        or signature in _ANTIGRAVITY_MESSAGES
    )


def _control_category(text: str, kind: Any) -> str | None:
    if kind == "save-command":
        return "save-command"
    if _PLATFORM_WRAPPER_RE.fullmatch(text):
        return "platform-wrapper"
    labels = ("navigation", "git-operation", "save-command")
    for label, pattern in zip(labels, _CONTROL_LINE_RES):
        if pattern.fullmatch(text):
            return label
    return None


def _strip_standalone_control_lines(text: str) -> tuple[str, int]:
    removed = 0
    kept: list[str] = []
    for line in text.splitlines(keepends=True):
        if any(pattern.fullmatch(line.rstrip("\r\n")) for pattern in _CONTROL_LINE_RES):
            removed += 1
            continue
        kept.append(line)
    return "".join(kept).strip(), removed


def _redact(text: str, repo_root: Path) -> tuple[str, int]:
    count = 0

    def replace_secret(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return f"{match.group(1)}{match.group(2)}[REDACTED: credential]"

    text = _SECRET_ASSIGNMENT_RE.sub(replace_secret, text)
    text, bearer_count = _BEARER_RE.subn("Bearer [REDACTED: credential]", text)
    text, key_count = _PRIVATE_KEY_RE.subn("[REDACTED: private-key]", text)
    count += bearer_count + key_count

    root_value = str(repo_root.resolve())
    text = text.replace(root_value + "/", "").replace(root_value, ".")

    def replace_home(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return "[REDACTED: local-path]"

    text = _HOME_PATH_RE.sub(replace_home, text)
    return text, count


class _AntigravityFullTranscriptCursor:
    """Lazily read matching lines from sibling transcript_full.jsonl, rejecting symlinks."""

    def __init__(self, compact_journal: Path) -> None:
        self._enabled = compact_journal.name == "transcript.jsonl"
        self._path = compact_journal.with_name("transcript_full.jsonl")
        self._handle: Any = None
        self._failed = False
        self._line_number = 0

    def close(self) -> None:
        if self._handle is not None:
            try:
                self._handle.close()
            finally:
                self._handle = None

    def read_validated_content(self, target_line: int, compact_raw: Mapping[str, Any]) -> str | None:
        if not self._enabled or self._failed or target_line <= self._line_number:
            return None
        if self._handle is None:
            try:
                lst = self._path.lstat()
            except OSError:
                self._failed = True
                return None
            if not stat.S_ISREG(lst.st_mode):
                self._failed = True
                return None
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            fd: int | None = None
            try:
                fd = os.open(self._path, flags)
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    self._failed = True
                    return None
                self._handle = os.fdopen(fd, "r", encoding="utf-8")
                fd = None
            except OSError:
                self._failed = True
                return None
            finally:
                if fd is not None:
                    os.close(fd)
        raw_line = ""
        try:
            while self._line_number < target_line:
                raw_line = self._handle.readline()
                if raw_line == "":
                    self._failed = True
                    return None
                self._line_number += 1
        except (OSError, UnicodeError):
            self._failed = True
            return None
        try:
            full_raw = json.loads(raw_line)
        except json.JSONDecodeError:
            return None
        if not isinstance(full_raw, Mapping):
            return None
        if (
            type(full_raw.get("step_index")) is not int
            or full_raw.get("step_index") != compact_raw.get("step_index")
            or full_raw.get("type") != compact_raw.get("type")
            or full_raw.get("source") != compact_raw.get("source")
        ):
            return None
        full_tool_calls = full_raw.get("tool_calls")
        if full_tool_calls is not None and not isinstance(full_tool_calls, list):
            return None
        if bool(full_tool_calls) != bool(compact_raw.get("tool_calls")):
            return None
        full_truncated = full_raw.get("truncated_fields")
        if full_truncated is not None:
            if not (isinstance(full_truncated, list) and all(isinstance(item, str) for item in full_truncated)):
                return None
            if "content" in full_truncated:
                return None
        full_content = full_raw.get("content")
        if not isinstance(full_content, str):
            return None
        return full_content


def _iter_antigravity_events(journal: Path) -> list[tuple[int, dict[str, Any] | None, str | None]]:
    records: list[tuple[int, dict[str, Any] | None, str | None]] = []
    full_cursor = _AntigravityFullTranscriptCursor(journal)
    try:
        with journal.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                try:
                    raw = json.loads(line)
                except json.JSONDecodeError:
                    records.append((line_number, None, f"Line {line_number} is not valid JSON."))
                    continue
                if not isinstance(raw, Mapping):
                    records.append((line_number, None, f"Line {line_number} uses an unknown schema."))
                    continue
                step_index = raw.get("step_index")
                event_type = raw.get("type")
                source = raw.get("source")
                if type(step_index) is not int or step_index < 0 or not isinstance(event_type, str) or not isinstance(source, str):
                    records.append((line_number, None, f"Line {line_number} uses an unknown schema."))
                    continue
                truncated = raw.get("truncated_fields")
                if truncated is not None and not (isinstance(truncated, list) and all(isinstance(item, str) for item in truncated)):
                    records.append((line_number, None, f"Line {line_number} uses an unknown schema."))
                    continue
                if event_type in _ANTIGRAVITY_IGNORED_TYPES:
                    continue
                if event_type == "CHECKPOINT":
                    if source != "SYSTEM":
                        records.append((line_number, None, f"Line {line_number} has an unsupported message source."))
                    continue
                if event_type == "USER_INPUT":
                    if source != "USER_EXPLICIT":
                        records.append((line_number, None, f"Line {line_number} has an unsupported message source."))
                        continue
                    raw_tool_calls = raw.get("tool_calls")
                    if raw_tool_calls is not None and not isinstance(raw_tool_calls, list):
                        records.append((line_number, None, f"Line {line_number} has invalid message fields."))
                        continue
                    if truncated and "content" in truncated:
                        raw_content = full_cursor.read_validated_content(line_number, raw)
                        if raw_content is None:
                            records.append((line_number, None, "Capture status: unsupported-transcript-format."))
                            continue
                    else:
                        raw_content = raw.get("content")
                        if not isinstance(raw_content, str):
                            records.append((line_number, None, f"Line {line_number} has invalid message fields."))
                            continue
                    if raw_content.count("<USER_REQUEST>") != 1 or raw_content.count("</USER_REQUEST>") != 1:
                        records.append((line_number, None, "Capture status: unsupported-transcript-format."))
                        continue
                    match = _ANTIGRAVITY_USER_REQUEST_RE.search(raw_content)
                    if match is None:
                        records.append((line_number, None, f"Line {line_number} uses an unknown schema."))
                        continue
                    extracted = match.group(1).strip()
                    if not extracted:
                        continue
                    records.append((
                        line_number,
                        {
                            "schema_version": SCHEMA_VERSION,
                            "event": "message",
                            "message_id": f"step-{step_index}",
                            "source": "antigravity-transcript",
                            "role": "user",
                            "kind": "prompt",
                            "content": extracted,
                        },
                        None,
                    ))
                    continue
                if event_type == "PLANNER_RESPONSE":
                    if source != "MODEL":
                        records.append((line_number, None, f"Line {line_number} has an unsupported message source."))
                        continue
                    tool_calls = raw.get("tool_calls")
                    if tool_calls is not None and not isinstance(tool_calls, list):
                        records.append((line_number, None, f"Line {line_number} has invalid message fields."))
                        continue
                    if truncated and "content" in truncated:
                        content_val = full_cursor.read_validated_content(line_number, raw)
                        if content_val is None:
                            records.append((line_number, None, "Capture status: unsupported-transcript-format."))
                            continue
                    else:
                        if "content" not in raw or raw.get("content") is None:
                            continue
                        content_val = raw.get("content")
                        if not isinstance(content_val, str):
                            records.append((line_number, None, f"Line {line_number} has invalid message fields."))
                            continue
                    if not content_val.strip():
                        continue
                    kind = "commentary" if tool_calls else "final"
                    records.append((
                        line_number,
                        {
                            "schema_version": SCHEMA_VERSION,
                            "event": "message",
                            "message_id": f"step-{step_index}",
                            "source": "antigravity-transcript",
                            "role": "assistant",
                            "kind": kind,
                            "content": content_val,
                        },
                        None,
                    ))
                    continue
                records.append((line_number, None, f"Line {line_number} uses an unknown schema."))
    finally:
        full_cursor.close()
    return records


def _extract_codex_text(content: Any, allowed_types: set[str]) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for item in content:
        if isinstance(item, Mapping) and item.get("type") in allowed_types:
            text = item.get("text")
            if isinstance(text, str) and text:
                parts.append(text)
    return "".join(parts)


_CODEX_IGNORED_OUTER = {
    "session_meta", "world_state", "turn_context",
    "inter_agent_communication_metadata", "token_usage_record",
}


_CODEX_FINAL_PHASES = {"final", "final_answer"}
_CODEX_COMMENTARY_PHASES = {None, "", "commentary"}


def _codex_assistant_kind(phase: Any) -> str | None:
    """Map an allowlisted Codex assistant phase to a message kind; None means unknown (fail closed)."""

    if isinstance(phase, str) and phase in _CODEX_FINAL_PHASES:
        return "final"
    if phase is None or (isinstance(phase, str) and phase in _CODEX_COMMENTARY_PHASES):
        return "commentary"
    return None


def _iter_codex_rollout_events(journal: Path) -> list[tuple[int, dict[str, Any] | None, str | None]]:
    """Parse native Codex ~/.codex/sessions/**/*.jsonl logs via a strict allowlist."""

    records: list[tuple[int, dict[str, Any] | None, str | None]] = []
    recognized = False
    last_assistant_sig: tuple[str, str] | None = None
    with journal.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            try:
                raw = json.loads(line)
            except json.JSONDecodeError:
                records.append((line_number, None, f"Line {line_number} is not valid JSON."))
                continue
            if not isinstance(raw, Mapping):
                records.append((line_number, None, f"Line {line_number} uses an unknown schema."))
                continue
            outer_type = raw.get("type")
            if outer_type in _CODEX_IGNORED_OUTER:
                recognized = True
                continue
            payload = raw.get("payload")
            if not isinstance(payload, Mapping):
                payload = raw.get("message") if isinstance(raw.get("message"), Mapping) else {}
            if outer_type == "response_item":
                recognized = True
                ptype = payload.get("type")
                role = payload.get("role")
                if ptype == "message" and role == "user":
                    text = _extract_codex_text(payload.get("content"), {"input_text", "text"}).strip()
                    if not text or _PLATFORM_WRAPPER_RE.fullmatch(text):
                        continue
                    last_assistant_sig = None
                    records.append((
                        line_number,
                        {
                            "schema_version": SCHEMA_VERSION,
                            "event": "message",
                            "message_id": f"codex-u-{line_number}",
                            "source": "codex-transcript",
                            "role": "user",
                            "kind": "prompt",
                            "content": text,
                        },
                        None,
                    ))
                    continue
                if ptype == "message" and role == "assistant":
                    kind = _codex_assistant_kind(payload.get("phase", payload.get("channel")))
                    if kind is None:
                        records.append((line_number, None, f"Line {line_number} uses an unknown schema."))
                        continue
                    text = _extract_codex_text(payload.get("content"), {"output_text", "text"}).strip()
                    if not text:
                        continue
                    sig = (kind, text)
                    if sig == last_assistant_sig:
                        continue
                    last_assistant_sig = sig
                    records.append((
                        line_number,
                        {
                            "schema_version": SCHEMA_VERSION,
                            "event": "message",
                            "message_id": f"codex-a-{line_number}",
                            "source": "codex-transcript",
                            "role": "assistant",
                            "kind": kind,
                            "content": text,
                        },
                        None,
                    ))
                    continue
                continue
            if outer_type == "event_msg":
                recognized = True
                if payload.get("type") == "agent_message":
                    kind = _codex_assistant_kind(payload.get("phase", payload.get("channel")))
                    if kind is None:
                        records.append((line_number, None, f"Line {line_number} uses an unknown schema."))
                        continue
                    val = payload.get("message")
                    text = val.strip() if isinstance(val, str) else ""
                    if not text:
                        continue
                    sig = (kind, text)
                    if sig == last_assistant_sig:
                        continue
                    last_assistant_sig = sig
                    records.append((
                        line_number,
                        {
                            "schema_version": SCHEMA_VERSION,
                            "event": "message",
                            "message_id": f"codex-e-{line_number}",
                            "source": "codex-transcript",
                            "role": "assistant",
                            "kind": kind,
                            "content": text,
                        },
                        None,
                    ))
                continue
    if not recognized:
        records.append((1, None, "Capture status: unsupported-transcript-format."))
    return records


_CLAUDE_IGNORED_TYPES = {
    "queue-operation", "attachment", "data-flow-records", "last-prompt",
    "custom-title", "agent-name", "file-history-snapshot", "atis-latch",
    "api-request-shape", "api-request-blob", "api-request", "bridge-session",
    "tools-used", "system", "cost-state", "summary",
    "mode", "file-history-delta", "relocated",
}
_CLAUDE_TOOL_BLOCKS = {"tool_use", "server_tool_use"}
_SCHEMA_TYPE_NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")


def _unknown_schema_warning(line_number: int, record_type: Any) -> str:
    """Name the unknown record type only when it is a short, safe schema identifier."""

    if isinstance(record_type, str) and _SCHEMA_TYPE_NAME_RE.fullmatch(record_type):
        return f"Line {line_number} uses an unknown schema (type: {record_type})."
    return f"Line {line_number} uses an unknown schema."


def _iter_claude_session_events(journal: Path) -> list[tuple[int, dict[str, Any] | None, str | None]]:
    """Parse native Claude Code ~/.claude/projects/**/*.jsonl logs via a strict allowlist."""

    raw_rows: list[tuple[int, Mapping[str, Any]]] = []
    warnings: list[tuple[int, dict[str, Any] | None, str | None]] = []
    assistant_has_tools: dict[str, bool] = {}
    recognized = False

    with journal.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            try:
                raw = json.loads(line)
            except json.JSONDecodeError:
                warnings.append((line_number, None, f"Line {line_number} is not valid JSON."))
                continue
            if not isinstance(raw, Mapping):
                warnings.append((line_number, None, f"Line {line_number} uses an unknown schema."))
                continue
            rtype = raw.get("type")
            if rtype in _CLAUDE_IGNORED_TYPES:
                recognized = True
                continue
            if rtype not in {"user", "assistant"}:
                warnings.append((line_number, None, _unknown_schema_warning(line_number, rtype)))
                continue
            recognized = True
            if raw.get("isMeta") or raw.get("isSidechain"):
                continue
            msg = raw.get("message")
            if not isinstance(msg, Mapping):
                warnings.append((line_number, None, f"Line {line_number} has invalid message fields."))
                continue
            if rtype == "assistant":
                mid = msg.get("id")
                content = msg.get("content")
                if isinstance(mid, str) and isinstance(content, list):
                    has_tool = any(isinstance(b, Mapping) and b.get("type") in _CLAUDE_TOOL_BLOCKS for b in content)
                    if has_tool:
                        assistant_has_tools[mid] = True
            raw_rows.append((line_number, raw))

    if not recognized and not warnings:
        return [(1, None, "Capture status: unsupported-transcript-format.")]

    records: list[tuple[int, dict[str, Any] | None, str | None]] = list(warnings)
    emitted_assistant_text: dict[str, list[str]] = {}
    for line_number, raw in raw_rows:
        rtype = raw.get("type")
        msg = raw["message"]
        content = msg.get("content")
        if rtype == "user":
            if isinstance(content, str):
                text = content.strip()
            elif isinstance(content, list):
                text_parts = [b.get("text", "") for b in content if isinstance(b, Mapping) and b.get("type") == "text" and isinstance(b.get("text"), str)]
                text = "\n".join(p for p in text_parts if p.strip()).strip()
            else:
                continue
            if not text or _PLATFORM_WRAPPER_RE.fullmatch(text):
                continue
            records.append((
                line_number,
                {
                    "schema_version": SCHEMA_VERSION,
                    "event": "message",
                    "message_id": f"claude-u-{raw.get('uuid') or line_number}",
                    "source": "claude-transcript",
                    "role": "user",
                    "kind": "prompt",
                    "content": text,
                },
                None,
            ))
        elif rtype == "assistant":
            if not isinstance(content, list):
                continue
            text_parts = [
                b.get("text", "").strip()
                for b in content
                if isinstance(b, Mapping) and b.get("type") == "text" and isinstance(b.get("text"), str) and b.get("text", "").strip()
            ]
            if not text_parts:
                continue
            text = "\n\n".join(text_parts)
            mid = msg.get("id")
            if isinstance(mid, str):
                seen_texts = emitted_assistant_text.setdefault(mid, [])
                if text in seen_texts:
                    continue
                seen_texts.append(text)
                kind = "commentary" if assistant_has_tools.get(mid, False) else "final"
                msg_id = f"claude-a-{mid}-{len(seen_texts)}"
            else:
                has_inline_tool = any(isinstance(b, Mapping) and b.get("type") in _CLAUDE_TOOL_BLOCKS for b in content)
                kind = "commentary" if has_inline_tool else "final"
                msg_id = f"claude-a-{line_number}"
            records.append((
                line_number,
                {
                    "schema_version": SCHEMA_VERSION,
                    "event": "message",
                    "message_id": msg_id,
                    "source": "claude-transcript",
                    "role": "assistant",
                    "kind": kind,
                    "content": text,
                },
                None,
            ))
    records.sort(key=lambda item: item[0])
    return records


def detect_journal_format(journal: Path, tool_hint: str | None = None) -> tuple[str, str]:
    """Infer (format_name, resolved_tool) from the first valid JSON entry and optional hint."""

    if tool_hint == "antigravity" or _ANTIGRAVITY_JOURNAL_RE.fullmatch(str(journal)):
        return "antigravity", tool_hint or "antigravity"
    try:
        with journal.open("r", encoding="utf-8") as handle:
            for line in handle:
                stripped = line.strip()
                if not stripped:
                    continue
                first = json.loads(stripped)
                if not isinstance(first, Mapping):
                    break
                if "schema_version" in first and first.get("event") in {"message", "capture_status"}:
                    return "hook-journal", tool_hint or "codex"
                if "step_index" in first and isinstance(first.get("type"), str) and isinstance(first.get("source"), str):
                    return "antigravity", tool_hint or "antigravity"
                if first.get("type") in _CODEX_IGNORED_OUTER | {"response_item", "event_msg"}:
                    return "codex", tool_hint or "codex"
                if first.get("type") in _CLAUDE_IGNORED_TYPES | {"user", "assistant"}:
                    return "claude-code", tool_hint or "claude-code"
                break
    except (OSError, UnicodeError, json.JSONDecodeError):
        pass
    if tool_hint in {"codex", "claude-code", "antigravity"}:
        return "hook-journal" if tool_hint != "antigravity" else "antigravity", tool_hint
    return "hook-journal", tool_hint or "agent"


def _iter_staged_messages(messages_file: Path) -> list[tuple[int, dict[str, Any] | None, str | None]]:
    """Parse JSON array or JSONL visible turns staged by a generic harness."""

    raw_text = messages_file.read_text(encoding="utf-8").strip()
    if not raw_text:
        return []
    items: list[tuple[int, Any]] = []
    if raw_text.startswith("["):
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError:
            return [(1, None, "Line 1 is not valid JSON.")]
        if not isinstance(parsed, list):
            return [(1, None, "Line 1 uses an unknown schema.")]
        items = [(idx + 1, item) for idx, item in enumerate(parsed)]
    else:
        for line_no, line in enumerate(raw_text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                items.append((line_no, json.loads(line)))
            except json.JSONDecodeError:
                items.append((line_no, "__bad_json__"))

    records: list[tuple[int, dict[str, Any] | None, str | None]] = []
    for index, item in items:
        if item == "__bad_json__":
            records.append((index, None, f"Line {index} is not valid JSON."))
            continue
        if not isinstance(item, Mapping):
            records.append((index, None, f"Line {index} uses an unknown schema."))
            continue
        role = item.get("role")
        content = item.get("content")
        if role not in {"user", "assistant"} or not isinstance(content, str):
            records.append((index, None, f"Line {index} has invalid message fields."))
            continue
        default_kind = "prompt" if role == "user" else "final"
        kind = item.get("kind", default_kind)
        if not isinstance(kind, str) or (role == "user" and kind != "prompt") or (role == "assistant" and kind not in {"commentary", "final"}):
            records.append((index, None, f"Line {index} has an unsupported message source."))
            continue
        records.append((
            index,
            {
                "schema_version": SCHEMA_VERSION,
                "event": "message",
                "message_id": f"staged-{index}",
                "source": "context-staged",
                "role": role,
                "kind": kind,
                "content": content,
            },
            None,
        ))
    return records


def _finalize_prepared(
    raw_iter: list[tuple[int, dict[str, Any] | None, str | None]],
    repo_root: Path,
    *,
    tool: str,
    capture_mode: str,
) -> dict[str, Any]:
    if not is_valid_tool_name(tool):
        raise ValueError("unsupported tool name")
    if capture_mode not in CAPTURE_MODES:
        raise ValueError("unsupported capture mode")

    messages: list[dict[str, str]] = []
    warnings: list[str] = []
    filtered: dict[str, int] = {}
    redaction_count = 0
    seen_ids: set[str] = set()
    partial = capture_mode == "context-staged"
    if capture_mode == "context-staged":
        warnings.append(CONTEXT_STAGED_WARNING)

    for line_number, event, pre_warning in raw_iter:
        if pre_warning is not None:
            partial = True
            if pre_warning.endswith("unsupported message source."):
                filtered["unsupported-source"] = filtered.get("unsupported-source", 0) + 1
            warnings.append(pre_warning)
            continue
        assert event is not None
        if not isinstance(event, Mapping) or event.get("schema_version") != SCHEMA_VERSION:
            partial = True
            warnings.append(f"Line {line_number} uses an unknown schema.")
            continue
        if event.get("event") == "capture_status":
            partial = True
            code = event.get("code")
            warnings.append(f"Capture status: {code if isinstance(code, str) and code in CAPTURE_STATUS_CODES else 'unknown'}.")
            continue
        if event.get("event") != "message":
            continue
        message_id = event.get("message_id")
        if isinstance(message_id, str) and message_id in seen_ids:
            continue
        if isinstance(message_id, str):
            seen_ids.add(message_id)
        role, kind, content = event.get("role"), event.get("kind"), event.get("content")
        source = event.get("source")
        if not isinstance(content, str):
            partial = True
            warnings.append(f"Line {line_number} has invalid message fields.")
            continue
        if not allowed_message(tool, source, role, kind, capture_mode=capture_mode):
            partial = True
            filtered["unsupported-source"] = filtered.get("unsupported-source", 0) + 1
            warnings.append(f"Line {line_number} has an unsupported message source.")
            continue
        category = _control_category(content, kind)
        if category:
            filtered[category] = filtered.get(category, 0) + 1
            continue
        content, removed_lines = _strip_standalone_control_lines(content)
        if removed_lines:
            filtered["embedded-control-lines"] = filtered.get("embedded-control-lines", 0) + removed_lines
        if not content:
            continue
        content, count = _redact(content, repo_root)
        redaction_count += count
        messages.append({
            "source": str(source),
            "role": str(role),
            "kind": str(kind),
            "content": content,
        })

    if not messages:
        partial = True
        warnings.append("No visible messages available for export.")
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": tool,
        "capture_mode": capture_mode,
        "completeness": "PARTIAL" if partial else "COMPLETE",
        "warnings": list(dict.fromkeys(warnings)),
        "filtered_counts": dict(sorted(filtered.items())),
        "redaction_count": redaction_count,
        "messages": messages,
    }


def prepare(
    journal: Path,
    repo_root: Path,
    *,
    tool: str = "codex",
    fmt: str = "auto",
) -> dict[str, Any]:
    if not is_valid_tool_name(tool):
        raise ValueError("unsupported tool")
    resolved_fmt = fmt
    if resolved_fmt == "auto":
        resolved_fmt, _ = detect_journal_format(journal, tool_hint=tool)

    if resolved_fmt == "antigravity":
        raw_iter = _iter_antigravity_events(journal)
    elif resolved_fmt == "codex":
        raw_iter = _iter_codex_rollout_events(journal)
    elif resolved_fmt == "claude-code":
        raw_iter = _iter_claude_session_events(journal)
    elif resolved_fmt == "hook-journal":
        raw_iter = []
        with journal.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                try:
                    loaded = json.loads(line)
                except json.JSONDecodeError:
                    raw_iter.append((line_number, None, f"Line {line_number} is not valid JSON."))
                else:
                    raw_iter.append((line_number, loaded if isinstance(loaded, dict) else {"__invalid__": True}, None))
    else:
        raise ValueError(f"unsupported format: {resolved_fmt}")

    return _finalize_prepared(raw_iter, repo_root, tool=tool, capture_mode="transcript-captured")


def prepare_from_messages_file(messages_file: Path, repo_root: Path, *, tool: str) -> dict[str, Any]:
    if not is_valid_tool_name(tool):
        raise ValueError("unsupported tool")
    raw_iter = _iter_staged_messages(messages_file)
    return _finalize_prepared(raw_iter, repo_root, tool=tool, capture_mode="context-staged")


def _ensure_self_ignoring_work_dir(repo_root: Path) -> None:
    """Create .save-conversation/.gitignore with '*' so git status stays clean."""

    work_dir = repo_root / DEFAULT_WORK_ROOT
    work_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    if work_dir.is_symlink():
        raise OSError("work directory cannot be a symlink")
    os.chmod(work_dir, 0o700)
    ignore_file = work_dir / ".gitignore"
    if ignore_file.is_symlink():
        raise OSError(".save-conversation/.gitignore cannot be a symlink")
    if not ignore_file.exists():
        ignore_file.write_text("*\n", encoding="utf-8")


def _atomic_write(output: Path, payload: Mapping[str, Any], repo_root: Path | None = None) -> None:
    if repo_root is not None:
        try:
            output.resolve(strict=False).relative_to((repo_root / DEFAULT_WORK_ROOT).resolve(strict=False))
        except ValueError:
            pass
        else:
            _ensure_self_ignoring_work_dir(repo_root)

    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if output.parent.is_symlink():
        raise OSError("output directory cannot be a symlink")
    os.chmod(output.parent, 0o700)
    descriptor, temporary_value = tempfile.mkstemp(prefix=".prepared-", dir=output.parent)
    temporary = Path(temporary_value)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, output)
        os.chmod(output, 0o600)
    finally:
        temporary.unlink(missing_ok=True)


def write_prepared(output: Path, payload: Mapping[str, Any], repo_root: Path | None = None) -> None:
    """Shared atomic writer for CLI and optional capture hooks."""

    _atomic_write(output, payload, repo_root=repo_root)


def _validate_private_output(raw_repo_root: Path, repo_root: Path, raw_output: Path, output: Path) -> bool:
    try:
        relative = Path(os.path.abspath(raw_output)).relative_to(Path(os.path.abspath(raw_repo_root)))
    except ValueError:
        return False
    current = repo_root
    for segment in relative.parts:
        current = current / segment
        if current.is_symlink():
            return False
    if output.suffix != ".json":
        return False
    for allowed_prefix in COMPAT_PREPARED_ROOTS:
        prefix_resolved = (repo_root / allowed_prefix).resolve(strict=False)
        try:
            output.relative_to(prefix_resolved)
        except ValueError:
            continue
        if output != prefix_resolved:
            return True
    return False


def _validate_antigravity_paths(raw_journal: Path, journal: Path, raw_repo_root: Path, repo_root: Path, raw_output: Path, output: Path) -> bool:
    if raw_journal.is_symlink():
        return False
    match = _ANTIGRAVITY_JOURNAL_RE.fullmatch(str(journal))
    if match is None:
        return False
    expected_id = os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
    if expected_id is not None and expected_id != match.group(1):
        return False
    if not _validate_private_output(raw_repo_root, repo_root, raw_output, output):
        return False
    for prefix in (DEFAULT_PREPARED_ROOT, Path(".antigravity/prepared")):
        target_prefix = (repo_root / prefix).resolve(strict=False)
        try:
            output.relative_to(target_prefix)
            return output != target_prefix
        except ValueError:
            continue
    return False


def _session_matches_repo_claude(path: Path, repo_root: Path, session_id: str | None) -> bool:
    try:
        with path.open("r", encoding="utf-8") as handle:
            for _, line in zip(range(40), handle):
                obj = json.loads(line)
                if not isinstance(obj, Mapping):
                    continue
                if obj.get("isSidechain"):
                    return False
                if session_id and obj.get("sessionId") == session_id:
                    return True
                cwd = obj.get("cwd")
                if isinstance(cwd, str) and cwd:
                    try:
                        resolved_cwd = Path(cwd).resolve(strict=False)
                        resolved_cwd.relative_to(repo_root)
                        return session_id is None or obj.get("sessionId") == session_id or path.stem == session_id
                    except ValueError:
                        return False
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    return False


def _session_matches_repo_codex(path: Path, repo_root: Path, session_id: str | None) -> bool:
    try:
        with path.open("r", encoding="utf-8") as handle:
            for _, line in zip(range(20), handle):
                obj = json.loads(line)
                if not isinstance(obj, Mapping) or obj.get("type") != "session_meta":
                    continue
                payload = obj.get("payload")
                if not isinstance(payload, Mapping):
                    return False
                if session_id and payload.get("id") != session_id and session_id not in path.stem:
                    return False
                cwd = payload.get("cwd")
                if isinstance(cwd, str) and cwd:
                    try:
                        Path(cwd).resolve(strict=False).relative_to(repo_root)
                        return True
                    except ValueError:
                        return False
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    return False


def discover_local_journal(
    repo_root: Path,
    *,
    tool: str | None = None,
    session_id: str | None = None,
    home: Path | None = None,
) -> tuple[Path, str, str] | None:
    """Locate the newest regular non-symlink transcript belonging to repo_root."""

    user_home = (home or Path.home()).resolve(strict=False)
    candidates: list[tuple[float, Path, str, str]] = []

    def add_candidate(path: Path, fmt_name: str, resolved_tool: str) -> None:
        try:
            lst = path.lstat()
        except OSError:
            return
        if not stat.S_ISREG(lst.st_mode):
            return
        candidates.append((lst.st_mtime, path.resolve(strict=True), fmt_name, resolved_tool))

    ag_id = session_id or os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
    if (tool in {None, "antigravity"}) and ag_id:
        ag_path = user_home / f".gemini/antigravity/brain/{ag_id}/.system_generated/logs/transcript.jsonl"
        add_candidate(ag_path, "antigravity", "antigravity")

    if tool in {None, "codex"}:
        for p in (repo_root / ".codex/transcripts/live").glob("*.jsonl"):
            if session_id is None or session_id in p.stem:
                add_candidate(p, "hook-journal", "codex")
    if tool in {None, "claude-code"}:
        for p in (repo_root / ".claude/transcripts/live").glob("*.jsonl"):
            if session_id is None or session_id in p.stem:
                add_candidate(p, "hook-journal", "claude-code")

    if tool in {None, "claude-code"}:
        projects_dir = user_home / ".claude/projects"
        if projects_dir.is_dir() and not projects_dir.is_symlink():
            for p in projects_dir.glob("*/*.jsonl"):
                if p.is_symlink():
                    continue
                if _session_matches_repo_claude(p, repo_root, session_id):
                    add_candidate(p, "claude-code", "claude-code")

    if tool in {None, "codex"}:
        sessions_dir = user_home / ".codex/sessions"
        if sessions_dir.is_dir() and not sessions_dir.is_symlink():
            for p in sessions_dir.rglob("*.jsonl"):
                if p.is_symlink():
                    continue
                if _session_matches_repo_codex(p, repo_root, session_id):
                    add_candidate(p, "codex", "codex")

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    _, best_path, best_fmt, best_tool = candidates[0]
    return best_path, best_fmt, best_tool


def main() -> int:
    parser = argparse.ArgumentParser()
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--discover", action="store_true", help="Auto-discover the latest local transcript for --repo-root")
    source_group.add_argument("--journal", type=Path, help="Path to a local session transcript or hook journal")
    source_group.add_argument("--messages-file", type=Path, help="Path to a JSON/JSONL file of visible turns staged by a generic harness")
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tool", help="Harness identifier in lowercase kebab-case (e.g. claude-code, codex, cursor, antigravity)")
    parser.add_argument("--format", choices=FORMATS, default="auto")
    parser.add_argument("--session-id", help="Optional session UUID/slug hint for --discover")
    args = parser.parse_args()

    try:
        repo_root = args.repo_root.resolve(strict=True)
        output = args.output.resolve(strict=False)
        if args.tool is not None and not is_valid_tool_name(args.tool):
            return 2
        if not _validate_private_output(args.repo_root, repo_root, args.output, output):
            return 2

        if args.messages_file is not None:
            if args.messages_file.is_symlink():
                return 2
            messages_path = args.messages_file.resolve(strict=True)
            if not stat.S_ISREG(messages_path.stat().st_mode):
                return 2
            resolved_tool = args.tool or "agent"
            payload = prepare_from_messages_file(messages_path, repo_root, tool=resolved_tool)
            _atomic_write(output, payload, repo_root=repo_root)
            return 0

        if args.discover:
            discovered = discover_local_journal(repo_root, tool=args.tool, session_id=args.session_id)
            if discovered is None:
                return 3
            journal, fmt_name, resolved_tool = discovered
            payload = prepare(journal, repo_root, tool=args.tool or resolved_tool, fmt=fmt_name)
            _atomic_write(output, payload, repo_root=repo_root)
            return 0

        assert args.journal is not None
        if args.journal.is_symlink():
            return 2
        journal = args.journal.resolve(strict=True)
        if not stat.S_ISREG(journal.stat().st_mode):
            return 2

        fmt_name = args.format
        resolved_tool = args.tool
        if fmt_name == "auto" or resolved_tool is None:
            inferred_fmt, inferred_tool = detect_journal_format(journal, tool_hint=args.tool)
            if fmt_name == "auto":
                fmt_name = inferred_fmt
            if resolved_tool is None:
                resolved_tool = inferred_tool

        if resolved_tool == "antigravity" or fmt_name == "antigravity":
            if not _validate_antigravity_paths(args.journal, journal, args.repo_root, repo_root, args.output, output):
                return 2
        elif fmt_name == "hook-journal" and resolved_tool in {"codex", "claude-code"}:
            in_unified = False
            try:
                output.relative_to((repo_root / DEFAULT_PREPARED_ROOT).resolve(strict=False))
                in_unified = True
            except ValueError:
                in_unified = False
            if not in_unified:
                expected_out = Path(".codex/transcripts") if resolved_tool == "codex" else Path(".claude/prepared")
                expected_in = Path(".codex/transcripts") if resolved_tool == "codex" else Path(".claude/transcripts")
                try:
                    journal.relative_to((repo_root / expected_in).resolve(strict=False))
                    output.relative_to((repo_root / expected_out).resolve(strict=False))
                except ValueError:
                    return 2

        payload = prepare(journal, repo_root, tool=resolved_tool, fmt=fmt_name)
        _atomic_write(output, payload, repo_root=repo_root)
        return 0
    except (OSError, TypeError, ValueError, UnicodeError):
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
