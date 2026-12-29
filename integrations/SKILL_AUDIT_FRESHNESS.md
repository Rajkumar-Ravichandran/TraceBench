# Skill audit freshness

TraceBench can check whether an audit record still names the exact content in a local skill
directory. It hashes every regular file, including hidden and nested files. It does not execute
skill files or contact a registry.

## Quick start

Create an audit manifest after an external audit. Record the SHA-256 value from:

```bash
tracebench skill-audit-hash ./skills/example-skill
```

Then check one or more records against the current files:

```bash
tracebench skill-audit-check audit-manifest.json \
  --skills-root ./skills \
  --policy ./audit-trust-policy.json \
  --json-out ./reports/skill-audit-freshness.json
```

The command exits with `0` when every content hash matches and every recorded verdict is
`pass`. It exits with `1` when a skill is stale, cannot be checked, or has another verdict. It
exits with `2` when the manifest or command input is invalid. The JSON report gives each skill a
`fresh`, `stale`, or `not_evaluable` state. It does not include skill file contents.

The optional `--policy` file adds two local checks: an exact allowlist of scanner names and
versions, and a maximum audit age. The command returns `hold` if the scanner version is not
allowed, the audit is too old, or its timestamp is in the future. Without `--policy`, existing
behavior does not change.

Example policy:

```json
{
  "schema_version": 1,
  "max_age_days": 30,
  "allowed_auditors": [
    {"tool": "scanner-name", "versions": ["1.2.3"]}
  ]
}
```

The policy file is the operator's local trust decision. The report includes a hash of its exact
bytes so that each result records which policy it used.

## Signed audit attestations

For a stronger local gate, install the optional signing support and create an Ed25519 key pair.
Keep the private key outside the repository and do not upload it:

```bash
pip install -e '.[skill-signing]'
mkdir -p "$HOME/.config/tracebench"
tracebench skill-audit-keygen \
  --private-key-out "$HOME/.config/tracebench/audit-private.pem" \
  --public-key-out ./audit-public-key.json
```

The private key is created with owner-only file permissions. The public-key JSON contains a
`key_id` and a base64 public key. Add those values to the policy under `trusted_signers`, with
the repository names that this key may sign. Set `require_signature` to `true` to hold when an
attestation is missing. Protect and review the policy because it is the local root of trust.
The signer entry has this form:

```json
{
  "schema_version": 1,
  "max_age_days": 30,
  "allowed_auditors": [
    {"tool": "scanner-name", "versions": ["1.2.3"]}
  ],
  "require_signature": true,
  "trusted_signers": [
    {
      "key_id": "sha256:copy-the-generated-key-id",
      "public_key": "copy-the-generated-base64-public-key",
      "source_repositories": ["owner/repository"]
    }
  ]
}
```

Sign only a passing manifest whose skill files still match its recorded digests:

```bash
tracebench skill-audit-sign audit-manifest.json \
  --skills-root ./skills \
  --private-key "$HOME/.config/tracebench/audit-private.pem" \
  --key-id 'sha256:replace-with-key-id' \
  --source-repository owner/repository \
  --source-commit 0123456789abcdef0123456789abcdef01234567 \
  --json-out audit-manifest.attestation.json
```

The detached attestation signs the exact manifest bytes, source repository, full Git commit,
signer key ID, and signing time. Since the manifest contains each skill-tree digest and audit
tool, version, verdict, and audit time, the signature also binds those values. Verify it with
the expected source identity:

```bash
tracebench skill-audit-check audit-manifest.json \
  --skills-root ./skills \
  --policy ./audit-trust-policy.json \
  --signature audit-manifest.attestation.json \
  --expected-source-repository owner/repository \
  --expected-source-commit 0123456789abcdef0123456789abcdef01234567
```

The checker holds for a missing required signature, an untrusted key, a source mismatch, changed
manifest bytes, or an invalid signature. Existing unsigned checks keep their prior behavior when
the policy does not require signatures. The source identity is an assertion by the signer; the
signature does not independently prove that the files came from that Git commit.

## Manifest format

The manifest uses schema version 1. Each record needs a stable `id`, a relative `path` under the
skills root, the content hash returned by `skill-audit-hash`, and basic audit metadata.

```json
{
  "schema_version": 1,
  "skills": [
    {
      "id": "example-skill",
      "path": "example-skill",
      "content_sha256": "replace-with-the-64-character-hash",
      "audit": {
        "tool": "scanner-name",
        "version": "1.2.3",
        "verdict": "pass",
        "audited_at": "2026-12-29T10:00:00Z"
      }
    }
  ]
}
```

`verdict` can be `pass`, `fail`, or `needs_review`. Content freshness and audit outcome remain
separate in the report. A matching hash does not turn a failed audit into a pass.

## Example fixture

The files in [`examples/skill-audit-freshness/`](../examples/skill-audit-freshness/) are synthetic.
The recorded `pass` verdict is a schema example. No scanner ran and it is not evidence that the
sample skill is safe.

## Limits

This check measures content freshness and can enforce a local scanner-version and age policy. A
valid signature proves that the holder of a trusted private key signed the exact manifest and
source identity. It does not prove that an auditor or scanner is effective, that a skill is safe,
or that a source claim is true. Protect the public-key policy and run the check against a stable
directory. The check cannot prevent a change after it exits. TraceBench rejects symlinks and
non-regular skill files because they do not give the manifest a clear content scope.
