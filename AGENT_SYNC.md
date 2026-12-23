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

## linux/preview-control-point

Linux desktop session on build/core e97f589. Draw programmed control-point paths and marker in desktop/scene.py. Update guide, Paths tooltip and desktop tests. No planner or post changes.

Display commit 0261145a, guide follow-up 311107c2. All 144 desktop tests passed, including control-point arc and stock checks. Ruff, installed wheel, XCB probe and 45-move offline playback passed. No full kernel suite or physical qualification. Local branch only. Next step is operator review of the programmed path overlay.

Follow-up on linux/preview-control-point. Linux desktop session separates the simulated surface from the optional control path in scene.py, app.py, guide.py and desktop tests.

a905324d · Default to surface view, with X/Z path available on demand. All 144 desktop tests, Ruff, installed wheel, XCB probe and offline playback passed. Checked all 45 movements at start, midpoint and end. Draft hash and sampled stock boundary unchanged. Local desktop shortcuts updated. No PR or machine checks. Next step is operator review.

Linux desktop follow-up on linux/preview-control-point. Add per-pass edge tracing and path choices in desktop scene, toolbar, help and tests.

98eb6814 · Per-pass surface trace and four path modes. 145 desktop tests passed, Ruff and installed wheel and XCB checks passed. Installed build replayed 45 movements in all four modes with identical posted bytes. Blue traces are simulated changes to stock, not measured contact. No machine test. Local branch. Next step is operator review.

## linux/coordinate-scales

Linux desktop session continuing from 8998a8e. Add grid dimensions in desktop/scene.py and tool columns in desktop/app.py with desktop tests. Local review only.

d3870510 · Coordinate scales and separate tool number column. 146 desktop tests and Ruff passed. Offline GCH playback checked across 45 moves. Desktop and Applications shortcuts updated. Local branch, no PR. Next action is operator review.

## linux/review-78f2908b

Linux offline checkpoint, December 22 · [PR #4](https://github.com/jacob-cnc/Turning-CAM/pull/4) · source commit 6aaf365, installed fingerprint 78f2908b. Scope covers the offline package, external thread examples and native stock batching test. Jacob requested main as the merge target. No machine tests.

- All 14 external thread projects loaded. Copy the External threads directory from examples/bench/Templates into the bench Templates folder for menu discovery. The M8 four-zone job passed generation and offline replay with 34 synchronized segments.
- Focused pytest run on test_playback.py, test_roughing.py and test_recess.py passed 68 checks and failed seven. Four assertions expected older cleanup text, two expected depth-first pocket ordering and one expected a reverse taper to be rejected. A separate reverse taper replay returned zero stock area difference. Review these differences before qualification. Native batching and full platform qualification remain unverified.
- Preserve this checkpoint before further tuning. No active editing claim after merge.

## December 22–23 roughing handoff

[PR #5](https://github.com/jacob-cnc/Turning-CAM/pull/5) consolidates the six local checkpoints below. Their editing claims are retired with this handoff. Code through edcfbc0 matches offline build 3c066897. See [toolpath decisions](TOOLPATH_DECISIONS.md) at d2bb9a0 for current expectations and the deferred chamfer proposal. The older next steps and pass counts below are historical. The final local DOC rerun passed all 25 tests. GitHub Actions was pending at handoff. No hardware qualification. Next step is review of CI results and operator feedback.

### linux/automatic-od-zones

Linux offline desktop · local branch based on main 7fa3ddc. Code 9d6125d, installed build 25f9b097. Temporary OD roughing regions, local journal spacing, headings and editor help. Manual ordering and restricted permissions retain priority. Six focused regression cases passed across two pytest runs, including M4, M8 and M12 offline replay, two recesses, rollback and a manual override. M8 matched the saved benchmark except for heading text. No hardware operation or full suite run. Next step is operator review of the local build.

### linux/roughing-doc-balance — Linux offline desktop
Local code 8b134e7, offline build a62ed941. Internal half-DOC tail balancing in planner, automatic, recess and longitudinal modules with tests/test_preferred_doc.py.
Focused pytest run interrupted after 31 passes. Manual priority, small-step and three peck cases passed separately. Installed M4/M8/M12 generation and replay passed, four launcher checks passed. M4 and M8 unchanged, M12 redistributed two pairs. No full suite or hardware test. Next step is operator review of offline M12.

### linux/feature-links — Linux offline desktop
Local code 6386add, offline build 54e0858b. Automatic rising OD boundaries, shared grid and local links in automatic, planner, longitudinal, recess, profile_links and operator_notes. Taper regression and bore link rejection test. 38 focused cases passed across runs including the corrected fallback comparison (original failed also on baseline due to independent preload). M8 automatic and manual replay unchanged, taper replay and playback checked, four launcher paths verified. No hardware or full suite run. Next step is offline review of the three-stage arbor.

### linux/shoulder-ownership — Linux offline desktop
Local code 5f98e8b, build ec387a69. Automatic shoulder ownership in recess.py, checked rearward links in profile_links.py and regression in test_automatic_zones.py. Offline replay passed on M8 and taper arbor (identical listings) and stepped shaft (10/7/3). Three targeted tests passed including per-stage permissions and deliberate overrun rejection. Four launchers verified. No hardware or full suite run. Next step is operator review of playback.

### linux/rough-envelope — Linux offline desktop
Local code a82e60f. Installed build 9ca6f9de. Planner, recess and profile links share roughing permissions across selected zones, with regression coverage in test_automatic_zones. Six targeted cases passed across runs, including shoulder overlap, excluded region, finish allowance and finished geometry rejection, manual priority, taper and fallback checks. Offline generation and replay passed on automatic and manual M8, taper arbor and stepped shaft. One fewer longitudinal pass each. Four launcher checks passed. No full suite or machine testing. Next step is operator review of the shaft recording and M8 exits.

### linux/longitudinal-exits — Linux offline desktop
Local code edcfbc0, offline build 3c066897. Shared longitudinal diagonal evaluation in profile_links, regression in test_automatic_zones. Automatic M8 and manual priority cases passed. Reproduced a baseline Z peck timing failure, unified link handling and reran all eight rough peck cases successfully. Installed offline replay passed on M8 (11 diagonal exits and 34 sync segments), taper arbor and stepped shaft (both listings unchanged). Four launcher checks passed. No full suite or hardware run. Next step is operator review of the M8 playback.
