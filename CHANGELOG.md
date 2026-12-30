# Changelog

## 2026-12-30

- Added `tracebench worktree-plan` to report exact and parent/child overlaps in declared worker write scopes before parallel work starts. An optional strict mode returns non-zero when scopes overlap. Reports cap path examples and keep the full overlap count. The check is local and deterministic. It does not create worktrees or enforce file ownership.
- Extended `tracebench worktree-audit` to compare committed and uncommitted worker changes with declared `planned_paths`, and fail when a worker changes paths outside its scope.
