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
  --json-out ./reports/skill-audit-freshness.json
```

The command exits with `0` when every content hash matches and every recorded verdict is
`pass`. It exits with `1` when a skill is stale, cannot be checked, or has another verdict. It
exits with `2` when the manifest or command input is invalid. The JSON report gives each skill a
`fresh`, `stale`, or `not_evaluable` state. It does not include skill file contents.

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

This check measures content freshness. It does not prove that an auditor or scanner is effective,
authenticate the manifest, verify a scanner policy against a current trust policy, or prevent a
change after the command exits. The manifest is unsigned. Protect it with normal review controls
and run the check against a stable directory. TraceBench rejects symlinks and non-regular skill
files because they do not give the manifest a clear content scope.
