# Turning-CAM agent handoff

Follow the [sync protocol](AGENTS.md). Keep one section per active branch.

## Turning-CAM Offline · 31ab0747

Linux desktop baseline for offline review. This supersedes the earlier preview and bench shortcuts. Retain the older builds for rollback. The controller and machine qualification are unchanged.

- Inline geometry keeps short drafts in memory only. Complete profiles before saving. A trailing row is always available. Delete a chamfer or radius from its Break cell with Del or the context menu.
- Save NGC As exports a separate generated copy. Projects/CAM Files and Projects/G Code hold paired project and program files. Existing manual changes still require confirmation.
- Desktop checks cover profile edits, draft recovery, corner breaks, undo, save destinations and overwrite protection. Continue offline operator review.

## Earlier Linux bench verification · 2026-12-20

The Linux Turning-CAM agent verified the isolated Debian 13 bench installation against `build/core` at `27bebd8`. [Offline gates](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50611561619) passed on `9487645` for both Debian versions and headless testing. Only this handoff file changed afterward.

- All 69 application files and 14 bench pack files matched. Both ZIP checksums passed. The installed X11 check with foreign Qt and Python paths passed geometry, draft generation and playback through frame 33/33 with zero replay area difference.
- Desktop integration can use the bench directory's executable `launch` and icon `turning-cam.svg`. Keep the isolated launcher and preview separate. Start with [shoulder-pin and flanged-hub](examples/bench/README.md) for offline operator review. Release and machine qualification remain open.

## Completed work

### 2026-12-20 · Debian bench build and offline audit

The Linux Turning-CAM agent closed `linux/offline-rc-audit` after [PR #2](https://github.com/jacob-cnc/Turning-CAM/pull/2) merged into `build/core` at [9487645](https://github.com/jacob-cnc/Turning-CAM/commit/94876451811fa97ec7e6f2783da22228288af35c). The merged tree matches the tested head `25ea73f`.

- [PR CI](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50609241522) and [branch CI](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50609237209) passed all six jobs. Each run covered Debian 12 with Python 3.11, Debian 13 with Python 3.13 and headless testing.
- The [offline audit](OFFLINE_RC.md) tracks P0–P12 and outstanding evidence. Changes cover editor file identity, post replay, stock checks, Debian packaging and save protections through `bffd455`. The [controller contract](CONTROLLER_INTERFACE.md) keeps the pre-change pause and single M6 acknowledgement on the controller side. CAM adds no M0.
- The owner narrowed the goal to offline bench testing. [Installed checks](QUALIFICATION.md#debian-bench-build) passed on Debian 13 including X11, foreign Qt paths, 125% scaling and BOM/CRLF saves. The separate installation preserves the preview and rollback. No machine testing was performed.
- Windows review can open the [12 projects and 22-tool catalog](examples/bench/README.md) from `e766ea4` and compare the same profiles. Full release qualification and the interrupted archive comparison remain open. The experimental archive batching change stayed local and is outside this merge.

### 2026-12-20 · Save protection

Codex merged [PR #1](https://github.com/jacob-cnc/Turning-CAM/pull/1) into `build/core` at [41ae98a](https://github.com/jacob-cnc/Turning-CAM/commit/41ae98a293bca33e0710d4095b86305b5998446c). The `fix/offline-save-protection` handoff is closed.

- Code commit `feb2a02` protects project saves and report exports against symbolic links and preserves existing POSIX access bits on project replacement. Ownership, ACLs and extended attributes remain outside scope.
- [PR CI on 4168493](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50602214360) passed all three jobs. Debian 12 and Debian 13 each passed 835 tests and skipped 4. The headless job passed 707 and skipped 132.
- All 15 focused tests and Ruff checks passed locally. The installed preview passed the Qt dialog and permission checks before the final temporary-file cleanup. No machine testing was performed.
