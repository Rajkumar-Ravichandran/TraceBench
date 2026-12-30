"""Check whether skill audit records still describe the current skill content."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

from .errors import InputError
from .jsonutil import DuplicateJSONKeyError, reject_duplicate_keys

SCHEMA_VERSION = 1
MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_POLICY_BYTES = 64 * 1024
MAX_SKILLS = 1_000
MAX_SKILL_FILES = 10_000
MAX_SKILL_FILE_BYTES = 25 * 1024 * 1024
MAX_SKILL_TOTAL_BYTES = 100 * 1024 * 1024
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_VERDICTS = frozenset({"pass", "fail", "needs_review"})
_BASE64_KEY = re.compile(r"^[A-Za-z0-9+/]{43}=$")
_GIT_COMMIT = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_SOURCE_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _read_json_object(
    path: str | Path, label: str, max_bytes: int
) -> tuple[dict[str, Any], str]:
    source = Path(path)
    try:
        path_info = source.lstat()
        if not stat.S_ISREG(path_info.st_mode):
            raise InputError(f"{label} must be a regular file")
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
                raise InputError(f"{label} changed while it was opened")
            if opened.st_size > max_bytes:
                raise InputError(f"{label} exceeds {max_bytes} bytes")
            raw = stream.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise InputError(f"{label} exceeds {max_bytes} bytes")
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=reject_duplicate_keys)
    except InputError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
        raise InputError(f"cannot read {label} {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError(f"{label} must be a JSON object")
    return value, hashlib.sha256(raw).hexdigest()


def _read_manifest(path: str | Path) -> dict[str, Any]:
    return _read_manifest_with_digest(path)[0]


def _read_manifest_with_digest(path: str | Path) -> tuple[dict[str, Any], str]:
    value, digest = _read_json_object(path, "skill audit manifest", MAX_MANIFEST_BYTES)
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
    return value, digest


def _read_policy(path: str | Path) -> dict[str, Any]:
    value, digest = _read_json_object(
        path, "skill audit trust policy", MAX_POLICY_BYTES
    )
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("skill audit trust policy schema_version must be 1")
    max_age_days = value.get("max_age_days")
    if type(max_age_days) is not int or not 1 <= max_age_days <= 3_650:
        raise InputError(
            "skill audit trust policy max_age_days must be an integer from 1 to 3650"
        )
    entries = value.get("allowed_auditors")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 100:
        raise InputError(
            "skill audit trust policy allowed_auditors must contain 1 to 100 entries"
        )
    allowed: dict[str, frozenset[str]] = {}
    for index, entry in enumerate(entries, start=1):
        where = f"skill audit trust policy auditor {index}"
        if not isinstance(entry, dict):
            raise InputError(f"{where} must be an object")
        tool = _nonempty_text(entry.get("tool"), f"{where} tool")
        versions = entry.get("versions")
        if not isinstance(versions, list) or not versions:
            raise InputError(f"{where} versions must be a non-empty array")
        normalized = [
            _nonempty_text(version, f"{where} version") for version in versions
        ]
        if len(normalized) != len(set(normalized)):
            raise InputError(f"{where} contains duplicate versions")
        if tool in allowed:
            raise InputError("skill audit trust policy contains duplicate tools")
        allowed[tool] = frozenset(normalized)
    require_signature = value.get("require_signature", False)
    if type(require_signature) is not bool:
        raise InputError("skill audit trust policy require_signature must be a boolean")
    raw_signers = value.get("trusted_signers", [])
    if not isinstance(raw_signers, list) or len(raw_signers) > 100:
        raise InputError(
            "skill audit trust policy trusted_signers must be an array of at most 100 entries"
        )
    trusted_signers: dict[str, dict[str, Any]] = {}
    for index, entry in enumerate(raw_signers, start=1):
        where = f"skill audit trust policy signer {index}"
        if not isinstance(entry, dict):
            raise InputError(f"{where} must be an object")
        key_id = _nonempty_text(entry.get("key_id"), f"{where} key_id")
        encoded_key = entry.get("public_key")
        if not isinstance(encoded_key, str) or not _BASE64_KEY.fullmatch(encoded_key):
            raise InputError(f"{where} public_key must be a base64 Ed25519 public key")
        try:
            public_key = base64.b64decode(encoded_key, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise InputError(f"{where} public_key must be valid base64") from exc
        if len(public_key) != 32:
            raise InputError(f"{where} public_key must encode exactly 32 bytes")
        derived_key_id = "sha256:" + hashlib.sha256(public_key).hexdigest()[:24]
        if key_id != derived_key_id:
            raise InputError(f"{where} key_id does not match its public_key")
        repositories = entry.get("source_repositories")
        if not isinstance(repositories, list) or not repositories:
            raise InputError(f"{where} source_repositories must be a non-empty array")
        normalized_repositories = [
            _nonempty_text(repository, f"{where} source repository")
            for repository in repositories
        ]
        if any(
            not _SOURCE_REPOSITORY.fullmatch(repository)
            for repository in normalized_repositories
        ):
            raise InputError(
                f"{where} source_repositories must use owner/repository names"
            )
        if len(normalized_repositories) != len(set(normalized_repositories)):
            raise InputError(f"{where} contains duplicate source repositories")
        if key_id in trusted_signers:
            raise InputError(
                "skill audit trust policy contains duplicate signer key IDs"
            )
        trusted_signers[key_id] = {
            "public_key": public_key,
            "source_repositories": frozenset(normalized_repositories),
        }
    if require_signature and not trusted_signers:
        raise InputError("required signatures need at least one trusted signer")
    return {
        "sha256": digest,
        "max_age_days": max_age_days,
        "allowed_auditors": allowed,
        "require_signature": require_signature,
        "trusted_signers": trusted_signers,
    }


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


def _check_audit_policy(
    audit: dict[str, str], policy: dict[str, Any], checked_at: datetime
) -> dict[str, str]:
    versions = policy["allowed_auditors"].get(audit["tool"])
    if versions is None or audit["version"] not in versions:
        return {
            "status": "unapproved_tool_version",
            "reason": "audit tool and version are not in the trust policy",
        }
    audited_at = datetime.fromisoformat(audit["audited_at"]).astimezone(UTC)
    if audited_at > checked_at:
        return {
            "status": "future_timestamp",
            "reason": "audit timestamp is later than the check time",
        }
    if checked_at - audited_at > timedelta(days=policy["max_age_days"]):
        return {
            "status": "expired",
            "reason": "audit is older than the trust policy limit",
        }
    return {"status": "accepted", "reason": "tool version and audit age meet policy"}


def check_skill_audit_freshness(
    manifest_path: str | Path,
    skills_root: str | Path,
    *,
    policy_path: str | Path | None = None,
    signature_path: str | Path | None = None,
    expected_source_repository: str | None = None,
    expected_source_commit: str | None = None,
) -> dict[str, Any]:
    """Compare audited skill content and, when supplied, auditor trust policy."""
    root = Path(skills_root)
    if root.is_symlink() or not root.is_dir():
        raise InputError("skills root must be a real directory")
    root = root.resolve(strict=True)
    manifest, manifest_digest = _read_manifest_with_digest(manifest_path)
    policy = _read_policy(policy_path) if policy_path is not None else None
    signature_check = None
    if signature_path is not None:
        if policy is None:
            raise InputError(
                "a skill audit signature requires --policy with trusted_signers"
            )
        if expected_source_repository is None or expected_source_commit is None:
            raise InputError(
                "a skill audit signature requires expected source repository and commit"
            )
        signature_check = _check_manifest_signature(
            signature_path,
            policy,
            expected_manifest_sha256=manifest_digest,
            expected_source_repository=expected_source_repository,
            expected_source_commit=expected_source_commit,
        )
    elif policy is not None and policy["require_signature"]:
        signature_check = {
            "status": "missing",
            "reason": "the trust policy requires a detached signature",
        }
    checked_at = datetime.now(UTC)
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
    policy_rejected_count = 0
    for record in validated:
        policy_check = (
            _check_audit_policy(record["audit"], policy, checked_at)
            if policy is not None
            else None
        )
        if policy_check is not None and policy_check["status"] != "accepted":
            policy_rejected_count += 1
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
                    **({"policy_check": policy_check} if policy_check else {}),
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
                **({"policy_check": policy_check} if policy_check else {}),
            }
        )
    fresh_count = sum(item["freshness"] == "fresh" for item in results)
    stale_count = sum(item["freshness"] == "stale" for item in results)
    not_evaluable_count = sum(item["freshness"] == "not_evaluable" for item in results)
    nonpassing_audit_count = sum(item["audit"]["verdict"] != "pass" for item in results)
    passed = (
        stale_count == 0
        and not_evaluable_count == 0
        and nonpassing_audit_count == 0
        and policy_rejected_count == 0
        and (signature_check is None or signature_check["status"] == "accepted")
    )
    summary = {
        "skill_count": len(results),
        "fresh_count": fresh_count,
        "stale_count": stale_count,
        "not_evaluable_count": not_evaluable_count,
        "nonpassing_audit_count": nonpassing_audit_count,
    }
    report = {
        "schema_version": SCHEMA_VERSION,
        "status": "pass" if passed else "hold",
        "manifest_sha256": manifest_digest,
        "summary": summary,
        "skills": results,
        "limitations": [
            "Content freshness does not prove that an audit tool is effective or that a skill is safe.",
            "Run this check against a stable skill directory. The check cannot prevent changes after it exits.",
        ],
    }
    if policy is not None:
        summary["policy_rejected_count"] = policy_rejected_count
        report["trust_policy"] = {
            "sha256": policy["sha256"],
            "max_age_days": policy["max_age_days"],
            "approved_tool_count": len(policy["allowed_auditors"]),
            "rejected_count": policy_rejected_count,
        }
        if signature_check is not None and signature_check["status"] == "accepted":
            report["signature_check"] = signature_check
            report["limitations"].append(
                "A valid signature authenticates the signer and signed manifest bytes; it does not prove scanner effectiveness or skill safety. Protect the local trust policy."
            )
        elif signature_check is not None:
            report["signature_check"] = signature_check
            report["limitations"].append(
                "The audit manifest was not authenticated because its signature check did not pass."
            )
        else:
            report["limitations"].append(
                "The trust policy and audit metadata are unsigned local inputs. A policy pass does not authenticate the scanner or timestamp."
            )
    else:
        report["limitations"].append(
            "No signature was checked. Protect the manifest and audit records with your normal review controls."
        )
        report["limitations"].append(
            "This check does not compare scanner versions or policy updates with a current trust policy."
        )
    return report


def _canonical_json(value: dict[str, Any]) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _read_regular_bytes(
    path: str | Path,
    label: str,
    max_bytes: int,
    *,
    require_private_mode: bool = False,
) -> bytes:
    source = Path(path)
    try:
        info = source.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise InputError(f"{label} must be a regular file")
        descriptor = os.open(
            source,
            os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0),
        )
        with os.fdopen(descriptor, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (
                info.st_dev,
                info.st_ino,
            ):
                raise InputError(f"{label} changed while it was opened")
            if require_private_mode and os.name == "posix" and opened.st_mode & 0o077:
                raise InputError(
                    "Ed25519 private key permissions must not allow group or other access"
                )
            if opened.st_size > max_bytes:
                raise InputError(f"{label} exceeds {max_bytes} bytes")
            value = stream.read(max_bytes + 1)
        if len(value) > max_bytes:
            raise InputError(f"{label} exceeds {max_bytes} bytes")
        return value
    except InputError:
        raise
    except OSError as exc:
        raise InputError(f"cannot read {label} {source}: {exc}") from exc


def _crypto_types():
    try:
        from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,
            Ed25519PublicKey,
        )
    except ImportError as exc:
        raise InputError(
            "Ed25519 support is optional; install TraceBench with the skill-signing extra"
        ) from exc
    return (
        Ed25519PrivateKey,
        Ed25519PublicKey,
        serialization,
        InvalidSignature,
        UnsupportedAlgorithm,
    )


def _source_fields(repository: str, commit: str) -> dict[str, str]:
    if not _SOURCE_REPOSITORY.fullmatch(repository):
        raise InputError("source repository must use an owner/repository name")
    if not _GIT_COMMIT.fullmatch(commit):
        raise InputError(
            "source commit must be a full 40- or 64-character lowercase Git ID"
        )
    return {"repository": repository, "commit": commit}


def generate_skill_audit_keypair(
    private_key_path: str | Path, public_key_path: str | Path
) -> dict[str, str]:
    """Create an Ed25519 private key with restricted permissions and a public-key record."""
    private_path = Path(private_key_path)
    public_path = Path(public_key_path)
    if private_path.resolve() == public_path.resolve():
        raise InputError("private and public key paths must be different")
    if (
        private_path.exists()
        or private_path.is_symlink()
        or public_path.exists()
        or public_path.is_symlink()
    ):
        raise InputError("key output paths must not already exist")
    private_type, _, serialization, _, _ = _crypto_types()
    private_key = private_type.generate()
    private_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_raw = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    key_id = "sha256:" + hashlib.sha256(public_raw).hexdigest()[:24]
    public_record = {
        "algorithm": "Ed25519",
        "key_id": key_id,
        "public_key": base64.b64encode(public_raw).decode("ascii"),
    }
    private_fd = None
    public_fd = None
    private_created = False
    public_created = False
    try:
        private_fd = os.open(
            private_path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
        private_created = True
        public_fd = os.open(
            public_path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o644,
        )
        public_created = True
        with os.fdopen(private_fd, "wb") as stream:
            private_fd = None
            stream.write(private_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        with os.fdopen(public_fd, "w", encoding="utf-8") as stream:
            public_fd = None
            json.dump(public_record, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as exc:
        if private_created:
            private_path.unlink(missing_ok=True)
        if public_created:
            public_path.unlink(missing_ok=True)
        raise InputError(f"cannot write skill audit key files: {exc}") from exc
    finally:
        if private_fd is not None:
            os.close(private_fd)
        if public_fd is not None:
            os.close(public_fd)
    return {"algorithm": "Ed25519", "key_id": key_id}


def sign_skill_audit_manifest(
    manifest_path: str | Path,
    skills_root: str | Path,
    private_key_path: str | Path,
    *,
    key_id: str,
    source_repository: str,
    source_commit: str,
) -> dict[str, Any]:
    """Sign exact manifest bytes and source identity as a detached Ed25519 attestation."""
    freshness = check_skill_audit_freshness(manifest_path, skills_root)
    if freshness["status"] != "pass":
        raise InputError(
            "cannot sign a skill audit that is stale, non-passing, or incomplete"
        )
    raw = _read_regular_bytes(manifest_path, "skill audit manifest", MAX_MANIFEST_BYTES)
    if hashlib.sha256(raw).hexdigest() != freshness["manifest_sha256"]:
        raise InputError(
            "skill audit manifest changed while it was checked for signing"
        )
    _source_fields(source_repository, source_commit)
    private_bytes = _read_regular_bytes(
        private_key_path,
        "Ed25519 private key",
        16 * 1024,
        require_private_mode=True,
    )
    private_type, _, serialization, _, unsupported_algorithm = _crypto_types()
    try:
        private_key = serialization.load_pem_private_key(private_bytes, password=None)
    except (ValueError, TypeError, unsupported_algorithm) as exc:
        raise InputError(
            "Ed25519 private key must be an unencrypted PEM private key"
        ) from exc
    if not isinstance(private_key, private_type):
        raise InputError("private key must use Ed25519")
    public_raw = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    derived_key_id = "sha256:" + hashlib.sha256(public_raw).hexdigest()[:24]
    normalized_key_id = _nonempty_text(key_id, "signing key_id")
    if normalized_key_id != derived_key_id:
        raise InputError("signing key_id does not match the private key")
    payload = {
        "schema_version": 1,
        "algorithm": "Ed25519",
        "key_id": normalized_key_id,
        "manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "source": {"repository": source_repository, "commit": source_commit},
        "signed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    signature = private_key.sign(_canonical_json(payload))
    return {**payload, "signature": base64.b64encode(signature).decode("ascii")}


def _check_manifest_signature(
    signature_path: str | Path,
    policy: dict[str, Any],
    *,
    expected_manifest_sha256: str,
    expected_source_repository: str,
    expected_source_commit: str,
) -> dict[str, Any]:
    _source_fields(expected_source_repository, expected_source_commit)
    attestation, _ = _read_json_object(
        signature_path, "skill audit signature", 64 * 1024
    )
    expected_fields = {
        "schema_version",
        "algorithm",
        "key_id",
        "manifest_sha256",
        "source",
        "signed_at",
        "signature",
    }
    if set(attestation) != expected_fields:
        raise InputError("skill audit signature has missing or unknown fields")
    if (
        type(attestation["schema_version"]) is not int
        or attestation["schema_version"] != 1
    ):
        raise InputError("skill audit signature schema_version must be 1")
    if attestation["algorithm"] != "Ed25519":
        raise InputError("skill audit signature algorithm must be Ed25519")
    key_id = _nonempty_text(attestation["key_id"], "skill audit signature key_id")
    recorded_manifest_sha256 = attestation["manifest_sha256"]
    if not isinstance(recorded_manifest_sha256, str) or not _SHA256.fullmatch(
        recorded_manifest_sha256
    ):
        raise InputError(
            "skill audit signature manifest_sha256 must be a SHA-256 digest"
        )
    source = attestation["source"]
    if not isinstance(source, dict) or set(source) != {"repository", "commit"}:
        raise InputError(
            "skill audit signature source must contain repository and commit"
        )
    source_repository = _nonempty_text(
        source["repository"], "signature source repository"
    )
    source_commit = _nonempty_text(source["commit"], "signature source commit")
    _source_fields(source_repository, source_commit)
    signed_at = _nonempty_text(attestation["signed_at"], "signature signed_at")
    try:
        timestamp = datetime.fromisoformat(signed_at)
    except ValueError as exc:
        raise InputError(
            "skill audit signature signed_at must be an ISO 8601 timestamp"
        ) from exc
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise InputError("skill audit signature signed_at must include a time zone")
    signature_text = attestation["signature"]
    if not isinstance(signature_text, str):
        raise InputError("skill audit signature must be base64 text")
    try:
        signature = base64.b64decode(signature_text, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise InputError("skill audit signature must be valid base64") from exc
    if len(signature) != 64:
        raise InputError("Ed25519 signature must encode exactly 64 bytes")
    signers = policy["trusted_signers"]
    signer = signers.get(key_id)
    if signer is None:
        return {
            "status": "untrusted_key",
            "key_id": key_id,
            "reason": "signing key is not trusted",
        }
    if source_repository not in signer["source_repositories"]:
        return {
            "status": "unapproved_source",
            "key_id": key_id,
            "reason": "signer is not trusted for this source repository",
        }
    if (
        source_repository != expected_source_repository
        or source_commit != expected_source_commit
    ):
        return {
            "status": "source_mismatch",
            "key_id": key_id,
            "reason": "signed source does not match the expected repository and commit",
        }
    if expected_manifest_sha256 != recorded_manifest_sha256:
        return {
            "status": "manifest_mismatch",
            "key_id": key_id,
            "reason": "signed manifest bytes have changed",
        }
    public_type = _crypto_types()[1]
    payload = {key: attestation[key] for key in attestation if key != "signature"}
    invalid_signature = _crypto_types()[3]
    try:
        public_type.from_public_bytes(signer["public_key"]).verify(
            signature, _canonical_json(payload)
        )
    except invalid_signature:
        return {
            "status": "invalid_signature",
            "key_id": key_id,
            "reason": "signature verification failed",
        }
    return {
        "status": "accepted",
        "key_id": key_id,
        "manifest_sha256": recorded_manifest_sha256,
        "source_repository": source_repository,
        "source_commit": source_commit,
        "signed_at": signed_at,
    }
