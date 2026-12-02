#!/usr/bin/env python3
"""Optional SessionEnd raw transcript archiver."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from typing import Any, Mapping, Optional


ARCHIVE_RELATIVE_PATH = Path(".codex/transcripts")
_SAFE_SESSION_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _git_root(path: Path) -> Optional[Path]:
    try:
        result = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=0.5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    output = result.stdout.strip()
    return Path(output).resolve() if output else None


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _safe_session_name(session_id: str) -> str:
    cleaned = _SAFE_SESSION_RE.sub("-", session_id).strip("-.") or "session"
    cleaned = cleaned[:64]
    if cleaned != session_id or session_id in {".", ".."}:
        digest = hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:12]
        cleaned = f"{cleaned}-{digest}"
    return f"{cleaned}.jsonl"


def _existing_archive(destination: Path) -> Optional[Path]:
    try:
        metadata = destination.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(metadata.st_mode):
        return None
    os.chmod(destination, 0o600)
    return destination


def archive_event(event: Mapping[str, Any], repo_root: Optional[Path] = None) -> Optional[Path]:
    if event.get("hook_event_name") != "SessionEnd":
        return None
    session_id = event.get("session_id")
    transcript_value = event.get("transcript_path")
    cwd_value = event.get("cwd")
    if not all(isinstance(value, str) and value for value in (session_id, transcript_value, cwd_value)):
        return None
    try:
        cwd = Path(cwd_value).resolve(strict=True)
        root = Path(repo_root).resolve(strict=True) if repo_root is not None else _git_root(cwd)
        if root is None or not _is_within(cwd, root):
            return None
        source = Path(transcript_value).resolve(strict=True)
        if not stat.S_ISREG(source.stat().st_mode):
            return None
        archive_dir = root / ARCHIVE_RELATIVE_PATH
        archive_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        if archive_dir.is_symlink() or archive_dir.resolve() != archive_dir:
            return None
        os.chmod(archive_dir, 0o700)
        destination = archive_dir / _safe_session_name(session_id)
        if destination.exists():
            return _existing_archive(destination)
        temporary_path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile(mode="w+b", prefix=".archive-", dir=archive_dir, delete=False) as temporary:
                temporary_path = Path(temporary.name)
                os.chmod(temporary_path, 0o600)
                with source.open("rb") as transcript:
                    shutil.copyfileobj(transcript, temporary, length=1024 * 1024)
                temporary.flush()
                os.fsync(temporary.fileno())
            try:
                os.link(temporary_path, destination)
            except FileExistsError:
                return _existing_archive(destination)
            os.chmod(destination, 0o600)
            return destination
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
    except (OSError, TypeError, ValueError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("codex", "claude-code"), default="codex")
    args, _ = parser.parse_known_args()
    global ARCHIVE_RELATIVE_PATH
    if args.mode == "claude-code":
        ARCHIVE_RELATIVE_PATH = Path(".claude/transcripts")
    try:
        event = json.load(sys.stdin)
        if isinstance(event, dict):
            archive_event(event)
    except (json.JSONDecodeError, OSError, TypeError, ValueError):
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
