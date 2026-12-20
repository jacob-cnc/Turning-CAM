# Turning-CAM agent handoff

Follow the [sync protocol](AGENTS.md). Keep one section per active branch.

## linux/offline-rc-audit

Linux Turning-CAM agent · active from 2026-12-20 · base `build/core` at `1cb669d`.

- Owns offline release candidate work in Turning-CAM. First milestone covers P0–P12 acceptance, E1–E10, the saved template reference and the controller interface contract. Expected changes include TRACKER.csv, QUESTIONS.csv, QUALIFICATION.md, evidence, focused tests and documentation.
- Windows reviewers can compare this branch to the base. Coordinate overlapping CAM edits through the branch PR. The independent controller session owns its code. Keep communication at the file and process boundary.
- Preserve the installed preview and rollback. No live machine tests. Owner selected controller-managed pre-change acknowledgement with M6. Preserve the post without an automatic M0.
- [Gate review](OFFLINE_RC.md) maps all exits. [Qualification](QUALIFICATION.md#linux-rc-audit) records the separate Linux wheel, 73 + 46 passing checks and the stale 60-case listing reference. Owner confirmed [controller-managed acknowledgement](CONTROLLER_INTERFACE.md). Q1 now reflects the approved counted cleanup rule. No change to motion or post behavior.
- Audit commit `d42fab0`. [Reference reconciliation](QUALIFICATION.md#reference-reconciliation) recovered every previous digest in memory for 60 templates and 32 saved cases. Ten saved projects had CRLF-based historical input records. Eight audit tests passed. No post, project or tolerance changes.
- [PR #2](https://github.com/jacob-cnc/Turning-CAM/pull/2) covers this branch. Reference update `669816a` retains the existing numeric gates. Three editor byte changes reproduced and resolved in `desktop/code_edit.py`. The isolated editor wheel passed 14 [focused tests](QUALIFICATION.md#editor-file-identity-on-debian).
- Editor commit `c9983c0`. The second 60-case comparison passed. [Debian rehearsal](QUALIFICATION.md#debian-rehearsal) records the fixed ZIP metadata, identical builds, corruption rejection and four X11 checks. The installed preview and previous release were untouched.
- Packaging commit `3e2b6e9`. [Fixed-point listing verification](QUALIFICATION.md#fixed-point-listing-verification) covers two reproduced decoder failures and 120 passing tests. Output is unchanged.
- [Post CI](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50605233950) passed on `dcb8cc0`. [Contact evidence](QUALIFICATION.md#near-tangent-stock-and-assembly-limits) covers 133 installed checks plus two opposite-wall tests and one Inspect check. Contradictions after empty stock intersections now stop planning. E10 warnings appear in Setup and Inspect. No change to controller behavior.
- Keep development at 0.1.0a1. Recommend 0.1.0rc1 for the private candidate once offline gates pass. No public release or preview replacement.
- Contact commit `1852950` matched all 60 installed templates. [Installer recovery](QUALIFICATION.md#failed-preparation-cleanup) records cleanup after a failed venv and a corrupt wheel. [PR CI](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50605236813) passed on the earlier post revision.
- Installer commit `715cd5b`. [Kit inventory](QUALIFICATION.md#debian-dependency-inventory) records per-wheel hashes and declarations. Three bundle tests passed. No distribution approval. Repeat on the final artifact.
- Inventory commit `b05f2b8`. [Stage limits](QUALIFICATION.md#stage-limits-and-drawing-checks) covers three additional empty differences. Wheel `deba6651` passed 18 contact and drawing checks, 16 scaled desktop checks and all 60 reference cases.
- Stage commit `40f54aa`. [Comparison evidence](QUALIFICATION.md#comments-only-comparisons-and-history) covers six checkout checks and eight installed desktop cases. Review records add `review_only`. The controller contract now distinguishes matching simulation comments from a posted listing. No NGC changes.
- Comparison commit `cf99336`. [Native measurements](QUALIFICATION.md#native-edit-and-regeneration-measurements) include 176 planning checks, 40 identical edit pairs, resident memory, event latency and eight saved project comparisons. The bushing series showed continued memory growth. Repeat with longer observation.
- Regeneration commit `86aea9d`. [Playback measurements](QUALIFICATION.md#native-playback-at-two-loads) record both loads. Normal priority stayed below 24 ms on all 1,440 updates. Loaded, low-priority playback missed that interval 1,005 times. Both had identical display comparisons. No rendering change.
- Playback commit `c945aa8`. [Directory and file checks](QUALIFICATION.md#directory-aliases-and-special-files) cover two reproduced Linux overwrite paths. Installed wheel `db9c4ed8` passed 71 checks and all 40 selected desktop cases on repeat. Directory aliases now preserve the project digest check. FIFOs are refused.
- File protection commit `bffd455`. [Bushing and corner controls](QUALIFICATION.md#bushing-and-corner-controls) record 50 matched edit pairs, 72 reviewed roughing outcomes, 21 bushing cases with 12 drawing stations and two independent fixed-depth corner bounds. Memory growth slowed to 32 KiB in the last ten pairs.
- Owner narrowed the active goal to a separate Debian bench build within two hours. Linux agent owns packaging, focused portability checks, sample projects and tool catalog on this branch. Defer further archive runs and full qualification. Preserve preview and rollback.
- Bench milestone delivered on PR #2. Evidence commit `0c38a4a`, [12 projects and 22 tools](examples/bench/README.md) at `e766ea4`. [Installed checks](QUALIFICATION.md#debian-bench-build) passed on X11 including foreign Qt paths, 125% scaling and BOM/CRLF project saves. Windows review can open the pack and compare the same profiles. The exploratory archive batching edit is local only. Leave full qualification open pending a separate goal.

## Completed work

### 2026-12-20 · Save protection

Codex merged [PR #1](https://github.com/jacob-cnc/Turning-CAM/pull/1) into `build/core` at [41ae98a](https://github.com/jacob-cnc/Turning-CAM/commit/41ae98a293bca33e0710d4095b86305b5998446c). The `fix/offline-save-protection` handoff is closed.

- Code commit `feb2a02` protects project saves and report exports against symbolic links and preserves existing POSIX access bits on project replacement. Ownership, ACLs and extended attributes remain outside scope.
- [PR CI on 4168493](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50602214360) passed all three jobs. Debian 12 and Debian 13 each passed 835 tests and skipped 4. The headless job passed 707 and skipped 132.
- All 15 focused tests and Ruff checks passed locally. The installed preview passed the Qt dialog and permission checks before the final temporary-file cleanup. No machine testing was performed.
