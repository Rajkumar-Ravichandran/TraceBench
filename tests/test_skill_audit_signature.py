from __future__ import annotations

import base64
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

pytest.importorskip("cryptography")

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.skill_audit_freshness import (
    check_skill_audit_freshness,
    generate_skill_audit_keypair,
    sign_skill_audit_manifest,
    skill_directory_digest,
)

SOURCE_REPOSITORY = "example-org/example-skills"
SOURCE_COMMIT = "a" * 40


def _skill(root: Path) -> Path:
    path = root / "example-skill"
    path.mkdir(parents=True)
    (path / "SKILL.md").write_text("---\nname: example\n---\n", encoding="utf-8")
    (path / "script.py").write_text("print('safe fixture')\n", encoding="utf-8")
    return path


def _manifest(root: Path, *, verdict: str = "pass") -> Path:
    skill = _skill(root)
    manifest = {
        "schema_version": 1,
        "skills": [
            {
                "id": "example-skill",
                "path": skill.name,
                "content_sha256": skill_directory_digest(skill)["sha256"],
                "audit": {
                    "tool": "local-example-scanner",
                    "version": "1.2.0",
                    "verdict": verdict,
                    "audited_at": datetime.now(UTC).isoformat(),
                },
            }
        ],
    }
    path = root.parent / "manifest.json"
    path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    return path


def _signed_fixture(tmp_path: Path, *, verdict: str = "pass") -> dict[str, Path | dict]:
    skills_root = tmp_path / "skills"
    skills_root.mkdir()
    manifest_path = _manifest(skills_root, verdict=verdict)
    private_path = tmp_path / "audit-private.pem"
    public_path = tmp_path / "audit-public.json"
    keys = generate_skill_audit_keypair(private_path, public_path)
    public = json.loads(public_path.read_text(encoding="utf-8"))
    signature_path = tmp_path / "manifest.attestation.json"
    signature = sign_skill_audit_manifest(
        manifest_path,
        skills_root,
        private_path,
        key_id=keys["key_id"],
        source_repository=SOURCE_REPOSITORY,
        source_commit=SOURCE_COMMIT,
    )
    signature_path.write_text(json.dumps(signature, sort_keys=True), encoding="utf-8")
    policy_path = tmp_path / "trust-policy.json"
    policy_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "max_age_days": 30,
                "allowed_auditors": [
                    {"tool": "local-example-scanner", "versions": ["1.2.0"]}
                ],
                "require_signature": True,
                "trusted_signers": [
                    {
                        "key_id": keys["key_id"],
                        "public_key": public["public_key"],
                        "source_repositories": [SOURCE_REPOSITORY],
                    }
                ],
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return {
        "skills_root": skills_root,
        "manifest": manifest_path,
        "private": private_path,
        "public": public_path,
        "signature": signature_path,
        "policy": policy_path,
        "signature_data": signature,
        "key_id": keys["key_id"],
    }


def _check(paths: dict[str, Path | dict], **overrides):
    return check_skill_audit_freshness(
        paths["manifest"],
        paths["skills_root"],
        policy_path=paths["policy"],
        signature_path=paths["signature"],
        expected_source_repository=overrides.get("repository", SOURCE_REPOSITORY),
        expected_source_commit=overrides.get("commit", SOURCE_COMMIT),
    )


def test_key_generation_uses_private_permissions_and_public_only_output(
    tmp_path: Path,
) -> None:
    private = tmp_path / "private.pem"
    public = tmp_path / "public.json"

    result = generate_skill_audit_keypair(private, public)

    assert private.read_bytes().startswith(b"-----BEGIN PRIVATE KEY-----")
    assert private.stat().st_mode & 0o777 == 0o600
    public_record = json.loads(public.read_text(encoding="utf-8"))
    assert public_record["algorithm"] == "Ed25519"
    assert public_record["key_id"] == result["key_id"]
    assert len(base64.b64decode(public_record["public_key"], validate=True)) == 32


def test_valid_signature_authenticates_manifest_source_and_commit(
    tmp_path: Path,
) -> None:
    paths = _signed_fixture(tmp_path)

    report = _check(paths)

    assert report["status"] == "pass"
    assert report["signature_check"]["status"] == "accepted"
    assert report["signature_check"]["source_repository"] == SOURCE_REPOSITORY
    assert report["signature_check"]["source_commit"] == SOURCE_COMMIT
    assert not any("manifest is not signed" in item for item in report["limitations"])
    assert any("valid signature authenticates" in item for item in report["limitations"])


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [
        ("manifest", "manifest_mismatch"),
        ("signature", "invalid_signature"),
        ("signed_at", "invalid_signature"),
        ("key_id", "untrusted_key"),
    ],
)
def test_tampered_or_untrusted_attestations_hold(
    tmp_path: Path, mutation: str, expected: str
) -> None:
    paths = _signed_fixture(tmp_path)
    if mutation == "manifest":
        with Path(paths["manifest"]).open("a", encoding="utf-8") as stream:
            stream.write(" ")
    else:
        data = json.loads(Path(paths["signature"]).read_text(encoding="utf-8"))
        if mutation == "signature":
            data["signature"] = base64.b64encode(bytes(64)).decode("ascii")
        elif mutation == "signed_at":
            data["signed_at"] = "2026-12-29T00:00:00Z"
        else:
            data["key_id"] = "unknown-key"
        Path(paths["signature"]).write_text(json.dumps(data), encoding="utf-8")

    report = _check(paths)

    assert report["status"] == "hold"
    assert report["signature_check"]["status"] == expected
    assert any(
        "audit manifest was not authenticated" in item
        for item in report["limitations"]
    )


def test_signed_source_must_match_expected_repository_and_commit(
    tmp_path: Path,
) -> None:
    paths = _signed_fixture(tmp_path)

    report = _check(paths, commit="b" * 40)

    assert report["status"] == "hold"
    assert report["signature_check"]["status"] == "source_mismatch"


def test_trusted_signer_is_limited_to_configured_source_repositories(
    tmp_path: Path,
) -> None:
    paths = _signed_fixture(tmp_path)
    policy = json.loads(Path(paths["policy"]).read_text(encoding="utf-8"))
    policy["trusted_signers"][0]["source_repositories"] = ["other-org/other-repo"]
    Path(paths["policy"]).write_text(json.dumps(policy), encoding="utf-8")

    report = _check(paths)

    assert report["status"] == "hold"
    assert report["signature_check"]["status"] == "unapproved_source"


def test_signature_required_by_policy_holds_when_attestation_is_missing(
    tmp_path: Path,
) -> None:
    paths = _signed_fixture(tmp_path)

    report = check_skill_audit_freshness(
        paths["manifest"], paths["skills_root"], policy_path=paths["policy"]
    )

    assert report["status"] == "hold"
    assert report["signature_check"]["status"] == "missing"
    assert any(
        "audit manifest was not authenticated" in item
        for item in report["limitations"]
    )


def test_signing_rejects_a_nonpassing_manifest(tmp_path: Path) -> None:
    skills_root = tmp_path / "skills"
    skills_root.mkdir()
    manifest = _manifest(skills_root, verdict="needs_review")
    private = tmp_path / "audit-private.pem"
    public = tmp_path / "audit-public.json"
    keys = generate_skill_audit_keypair(private, public)

    with pytest.raises(InputError, match="cannot sign"):
        sign_skill_audit_manifest(
            manifest,
            skills_root,
            private,
            key_id=keys["key_id"],
            source_repository=SOURCE_REPOSITORY,
            source_commit=SOURCE_COMMIT,
        )


def test_signing_rejects_a_key_id_that_does_not_match_the_private_key(
    tmp_path: Path,
) -> None:
    paths = _signed_fixture(tmp_path)

    with pytest.raises(InputError, match="key_id does not match"):
        sign_skill_audit_manifest(
            paths["manifest"],
            paths["skills_root"],
            paths["private"],
            key_id="sha256:" + "0" * 24,
            source_repository=SOURCE_REPOSITORY,
            source_commit=SOURCE_COMMIT,
        )


def test_trust_policy_rejects_a_public_key_with_a_mismatched_key_id(
    tmp_path: Path,
) -> None:
    paths = _signed_fixture(tmp_path)
    policy = json.loads(Path(paths["policy"]).read_text(encoding="utf-8"))
    policy["trusted_signers"][0]["key_id"] = "sha256:" + "0" * 24
    Path(paths["policy"]).write_text(json.dumps(policy), encoding="utf-8")

    with pytest.raises(InputError, match="key_id does not match its public_key"):
        _check(paths)


@pytest.mark.skipif(os.name != "posix", reason="symlink behavior is POSIX-specific")
def test_symlink_signature_is_rejected(tmp_path: Path) -> None:
    paths = _signed_fixture(tmp_path)
    link = tmp_path / "linked-attestation.json"
    link.symlink_to(paths["signature"])

    with pytest.raises(InputError, match="regular file"):
        check_skill_audit_freshness(
            paths["manifest"],
            paths["skills_root"],
            policy_path=paths["policy"],
            signature_path=link,
            expected_source_repository=SOURCE_REPOSITORY,
            expected_source_commit=SOURCE_COMMIT,
        )


def test_cli_keygen_sign_and_required_signature_check(tmp_path: Path, capsys) -> None:
    skills_root = tmp_path / "skills"
    skills_root.mkdir()
    manifest = _manifest(skills_root)
    private = tmp_path / "private.pem"
    public = tmp_path / "public.json"
    signature = tmp_path / "signature.json"
    policy = tmp_path / "policy.json"

    assert (
        main(
            [
                "skill-audit-keygen",
                "--private-key-out",
                str(private),
                "--public-key-out",
                str(public),
            ]
        )
        == 0
    )
    keys = json.loads(capsys.readouterr().out)
    public_record = json.loads(public.read_text(encoding="utf-8"))
    assert keys["key_id"] == public_record["key_id"]
    assert (
        main(
            [
                "skill-audit-sign",
                str(manifest),
                "--skills-root",
                str(skills_root),
                "--private-key",
                str(private),
                "--key-id",
                keys["key_id"],
                "--source-repository",
                SOURCE_REPOSITORY,
                "--source-commit",
                SOURCE_COMMIT,
                "--json-out",
                str(signature),
            ]
        )
        == 0
    )
    capsys.readouterr()
    policy.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "max_age_days": 30,
                "allowed_auditors": [
                    {"tool": "local-example-scanner", "versions": ["1.2.0"]}
                ],
                "require_signature": True,
                "trusted_signers": [
                    {
                        "key_id": keys["key_id"],
                        "public_key": public_record["public_key"],
                        "source_repositories": [SOURCE_REPOSITORY],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    status = main(
        [
            "skill-audit-check",
            str(manifest),
            "--skills-root",
            str(skills_root),
            "--policy",
            str(policy),
            "--signature",
            str(signature),
            "--expected-source-repository",
            SOURCE_REPOSITORY,
            "--expected-source-commit",
            SOURCE_COMMIT,
        ]
    )

    assert status == 0
    assert (
        json.loads(capsys.readouterr().out)["signature_check"]["status"] == "accepted"
    )
