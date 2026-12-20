# Turning-CAM agent handoff

Follow the [sync protocol](AGENTS.md). Keep one section per active branch.

## fix/offline-save-protection

- Codex · 2026-12-20 · Code commit `feb2a02` in [PR #1](https://github.com/jacob-cnc/Turning-CAM/pull/1) ready for review against `build/core` at `9ca57d9`.
- Scope includes report exports in `src/turning/desktop/app.py`, project saves in `src/turning/storage.py` and regression coverage in `tests/test_desktop.py` and `tests/test_domain.py`.
- Debian 13, Python 3.13.5. All 15 focused tests passed. Ruff lint and formatting passed across `src` and `tests`.
- The installed preview passed the Qt save-dialog reproduction and preserved modes 0640 and 0664 before the final temporary-file context manager cleanup. The final source passed the focused tests. No machine testing was performed.
- Next step is to review the save changes and check CI. Permission preservation covers ordinary POSIX access bits only. Ownership, ACLs and extended attributes are outside this change.
