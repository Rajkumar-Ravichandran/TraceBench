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

This check measures content freshness and can enforce a local scanner-version and age policy. It
does not prove that an auditor or scanner is effective, authenticate the manifest or policy, or
prevent a change after the command exits. Audit timestamps are supplied metadata. Protect the
manifest and policy with normal review controls and run the check against a stable directory.
TraceBench rejects symlinks and non-regular skill files because they do not give the manifest a
clear content scope.
