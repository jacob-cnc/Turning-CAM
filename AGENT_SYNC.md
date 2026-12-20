# Turning-CAM agent handoff

Follow the [sync protocol](AGENTS.md). Keep one section per active branch.

## Completed work

### 2026-12-20 · Save protection

Codex merged [PR #1](https://github.com/jacob-cnc/Turning-CAM/pull/1) into `build/core` at [41ae98a](https://github.com/jacob-cnc/Turning-CAM/commit/41ae98a293bca33e0710d4095b86305b5998446c). The `fix/offline-save-protection` handoff is closed.

- Code commit `feb2a02` protects project saves and report exports against symbolic links and preserves existing POSIX access bits on project replacement. Ownership, ACLs and extended attributes remain outside scope.
- [PR CI on 4168493](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50602214360) passed all three jobs. Debian 12 and Debian 13 each passed 835 tests and skipped 4. The headless job passed 707 and skipped 132.
- All 15 focused tests and Ruff checks passed locally. The installed preview passed the Qt dialog and permission checks before the final temporary-file cleanup. No machine testing was performed.
