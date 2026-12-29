"""Check whether skill audit records still describe the current skill content."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

from .errors import InputError
from .jsonutil import DuplicateJSONKeyError, reject_duplicate_keys

SCHEMA_VERSION = 1
MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_SKILLS = 1_000
MAX_SKILL_FILES = 10_000
MAX_SKILL_FILE_BYTES = 25 * 1024 * 1024
MAX_SKILL_TOTAL_BYTES = 100 * 1024 * 1024
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_VERDICTS = frozenset({"pass", "fail", "needs_review"})


def _read_manifest(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    try:
        path_info = source.lstat()
        if not stat.S_ISREG(path_info.st_mode):
            raise InputError("skill audit manifest must be a regular file")
        descriptor = os.open(
            source,
            os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0),
        )
        with os.fdopen(descriptor, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (
                path_info.st_dev,
                path_info.st_ino,
            ):
                raise InputError("skill audit manifest changed while it was opened")
            if opened.st_size > MAX_MANIFEST_BYTES:
                raise InputError("skill audit manifest exceeds 4 MiB")
            raw = stream.read(MAX_MANIFEST_BYTES + 1)
            if len(raw) > MAX_MANIFEST_BYTES:
                raise InputError("skill audit manifest exceeds 4 MiB")
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=reject_duplicate_keys)
    except InputError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
        raise InputError(f"cannot read skill audit manifest {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError("skill audit manifest must be a JSON object")
    if (
        type(value.get("schema_version")) is not int
        or value["schema_version"] != SCHEMA_VERSION
    ):
        raise InputError(
            f"skill audit manifest schema_version must be {SCHEMA_VERSION}"
        )
    skills = value.get("skills")
    if not isinstance(skills, list) or not 1 <= len(skills) <= MAX_SKILLS:
        raise InputError(
            f"skill audit manifest skills must contain 1 to {MAX_SKILLS} entries"
        )
    return value


def _nonempty_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{field} must be a non-empty string")
    return value.strip()


def _safe_relative_path(value: Any, field: str) -> PurePosixPath:
    raw = _nonempty_text(value, field)
    path = PurePosixPath(raw)
    if (
        path.is_absolute()
        or ".." in path.parts
        or "\\" in raw
        or "\0" in raw
        or raw in {"", "."}
        or path.as_posix() != raw
    ):
        raise InputError(f"{field} must be a safe relative POSIX path")
    return path


def _skill_files(skill_dir: Path) -> list[tuple[str, Path, os.stat_result]]:
    if skill_dir.is_symlink() or not skill_dir.is_dir():
        raise InputError("skill path is missing or is not a real directory")
    root = skill_dir.resolve(strict=True)
    files: list[tuple[str, Path, os.stat_result]] = []
    total_bytes = 0

    def fail_walk(exc: OSError) -> None:
        raise InputError(f"cannot enumerate skill content: {exc}") from exc

    for current, directories, names in os.walk(
        root, topdown=True, followlinks=False, onerror=fail_walk
    ):
        directories.sort()
        names.sort()
        current_path = Path(current)
        for name in directories:
            directory = current_path / name
            info = directory.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise InputError(
                    "skill content contains a symlink or non-directory entry"
                )
        for name in names:
            item = current_path / name
            info = item.lstat()
            if not stat.S_ISREG(info.st_mode):
                raise InputError("skill content contains a symlink or non-regular file")
            if info.st_size > MAX_SKILL_FILE_BYTES:
                raise InputError("skill file exceeds 25 MiB")
            total_bytes += info.st_size
            if total_bytes > MAX_SKILL_TOTAL_BYTES:
                raise InputError("skill content exceeds 100 MiB")
            relative = item.relative_to(root).as_posix()
            files.append((relative, item, info))
            if len(files) > MAX_SKILL_FILES:
                raise InputError(f"skill content exceeds {MAX_SKILL_FILES} files")
    if not files or "SKILL.md" not in {relative for relative, _, _ in files}:
        raise InputError("skill directory must contain a regular SKILL.md file")
    return files


def _resolve_skill_directory(root: Path, relative_path: PurePosixPath) -> Path:
    current = root
    for part in relative_path.parts:
        current = current / part
        try:
            info = current.lstat()
        except OSError as exc:
            raise InputError(
                f"skill path is missing or unreadable: {relative_path}"
            ) from exc
        if stat.S_ISLNK(info.st_mode):
            raise InputError(f"skill path contains a symlink: {relative_path}")
        if not stat.S_ISDIR(info.st_mode):
            raise InputError(f"skill path is not a directory: {relative_path}")
    return current


def skill_directory_digest(skill_dir: str | Path) -> dict[str, Any]:
    """Hash every regular file in a skill directory with stable path framing."""
    directory = Path(skill_dir)
    try:
        files = _skill_files(directory)
        digest = hashlib.sha256(b"tracebench-skill-content-v1\0")
        total_bytes = 0
        for relative, path, discovered in files:
            descriptor = os.open(
                path,
                os.O_RDONLY
                | getattr(os, "O_CLOEXEC", 0)
                | getattr(os, "O_NOFOLLOW", 0),
            )
            with os.fdopen(descriptor, "rb") as stream:
                opened = os.fstat(stream.fileno())
                if not stat.S_ISREG(opened.st_mode) or (
                    opened.st_dev,
                    opened.st_ino,
                ) != (discovered.st_dev, discovered.st_ino):
                    raise InputError(
                        f"skill file changed while it was opened: {relative}"
                    )
                data = stream.read(MAX_SKILL_FILE_BYTES + 1)
                after = os.fstat(stream.fileno())
            if len(data) > MAX_SKILL_FILE_BYTES:
                raise InputError(f"skill file exceeds 25 MiB: {relative}")
            if (opened.st_size, opened.st_mtime_ns) != (
                after.st_size,
                after.st_mtime_ns,
            ):
                raise InputError(f"skill file changed while it was read: {relative}")
            name_bytes = relative.encode("utf-8")
            digest.update(len(name_bytes).to_bytes(4, "big"))
            digest.update(name_bytes)
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)
            total_bytes += len(data)
        return {
            "sha256": digest.hexdigest(),
            "file_count": len(files),
            "total_bytes": total_bytes,
        }
    except InputError:
        raise
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot hash skill content in {directory}: {exc}") from exc


def _validated_skill_record(record: Any, index: int) -> dict[str, Any]:
    where = f"skill {index}"
    if not isinstance(record, dict):
        raise InputError(f"{where} must be an object")
    skill_id = _nonempty_text(record.get("id"), f"{where} id")
    relative_path = _safe_relative_path(record.get("path"), f"{where} path")
    expected = record.get("content_sha256")
    if not isinstance(expected, str) or not _SHA256.fullmatch(expected):
        raise InputError(
            f"{where} content_sha256 must be 64 lowercase hexadecimal characters"
        )
    audit = record.get("audit")
    if not isinstance(audit, dict):
        raise InputError(f"{where} audit must be an object")
    tool = _nonempty_text(audit.get("tool"), f"{where} audit tool")
    version = _nonempty_text(audit.get("version"), f"{where} audit version")
    verdict = audit.get("verdict")
    if not isinstance(verdict, str) or verdict not in _VERDICTS:
        raise InputError(
            f"{where} audit verdict must be one of pass, fail, needs_review"
        )
    audited_at = _nonempty_text(audit.get("audited_at"), f"{where} audit audited_at")
    try:
        timestamp = datetime.fromisoformat(audited_at)
    except ValueError as exc:
        raise InputError(
            f"{where} audit audited_at must be an ISO 8601 timestamp"
        ) from exc
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise InputError(f"{where} audit audited_at must include a time zone")
    return {
        "id": skill_id,
        "path": relative_path,
        "content_sha256": expected,
        "audit": {
            "tool": tool,
            "version": version,
            "verdict": verdict,
            "audited_at": audited_at,
        },
    }


def check_skill_audit_freshness(
    manifest_path: str | Path, skills_root: str | Path
) -> dict[str, Any]:
    """Compare audited content hashes with the current local skill directories."""
    root = Path(skills_root)
    if root.is_symlink() or not root.is_dir():
        raise InputError("skills root must be a real directory")
    root = root.resolve(strict=True)
    manifest = _read_manifest(manifest_path)
    validated = [
        _validated_skill_record(item, index)
        for index, item in enumerate(manifest["skills"], 1)
    ]
    ids = [item["id"] for item in validated]
    paths = [item["path"] for item in validated]
    if len(ids) != len(set(ids)):
        raise InputError("skill audit manifest contains duplicate skill IDs")
    if len(paths) != len(set(paths)):
        raise InputError("skill audit manifest contains duplicate skill paths")

    results: list[dict[str, Any]] = []
    for record in validated:
        try:
            skill_path = _resolve_skill_directory(root, record["path"])
            current = skill_directory_digest(skill_path)
        except InputError as exc:
            results.append(
                {
                    "id": record["id"],
                    "path": record["path"].as_posix(),
                    "freshness": "not_evaluable",
                    "recorded_sha256": record["content_sha256"],
                    "current_sha256": None,
                    "reason": str(exc),
                    "audit": record["audit"],
                }
            )
            continue
        fresh = current["sha256"] == record["content_sha256"]
        results.append(
            {
                "id": record["id"],
                "path": record["path"].as_posix(),
                "freshness": "fresh" if fresh else "stale",
                "recorded_sha256": record["content_sha256"],
                "current_sha256": current["sha256"],
                "file_count": current["file_count"],
                "total_bytes": current["total_bytes"],
                "audit": record["audit"],
            }
        )
    fresh_count = sum(item["freshness"] == "fresh" for item in results)
    stale_count = sum(item["freshness"] == "stale" for item in results)
    not_evaluable_count = sum(item["freshness"] == "not_evaluable" for item in results)
    nonpassing_audit_count = sum(item["audit"]["verdict"] != "pass" for item in results)
    passed = (
        stale_count == 0 and not_evaluable_count == 0 and nonpassing_audit_count == 0
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "pass" if passed else "hold",
        "summary": {
            "skill_count": len(results),
            "fresh_count": fresh_count,
            "stale_count": stale_count,
            "not_evaluable_count": not_evaluable_count,
            "nonpassing_audit_count": nonpassing_audit_count,
        },
        "skills": results,
        "limitations": [
            "Content freshness does not prove that an audit tool is effective or that a skill is safe.",
            "This check does not compare scanner versions or policy updates with a current trust policy.",
            "The manifest is not signed. Protect its source and audit records with your normal review controls.",
            "Run this check against a stable skill directory. The check cannot prevent changes after it exits.",
        ],
    }
