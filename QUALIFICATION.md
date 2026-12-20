# Offline alpha · release checks

Use **Review** in TRACKER.csv to mean there is repeatable evidence for a subset of a phase. Only owner review and the remaining evidence can close a phase. No feature currently has machine qualification.

## Debian bench build

On 2026-12-20 the owner narrowed this milestone to offline bench use. Application commit `bffd455`, wheel SHA-256 `db9c4ed803e7b09ff06c9594d27a818358ffa4dcc231fe6fce53b2d2fed597e7`, kit SHA-256 `776744cd5c69d8cc4d73228cf578f9bf69c9d8ff6e5336cc7df26742befbdc00`. The [bench pack](examples/bench/README.md) is a separate set of editable files at `e766ea4`.

- Verified the ZIP checksum, extracted it and ran the supplied installer under a separate home on Debian 13 x86-64. Python 3.13.5, PySide6 Essentials, Qt and Shiboken 6.12.1, OCP noVTK and proxy 8.0.1.1.0. The normal preview target stayed unchanged.
- The separate shortcut passed desktop-file-validate. Both installation and the bench launcher with `--check-display` passed with foreign Qt, Python and library paths. XCB loaded private plugins. PyQt6, hal and linuxcnc were undiscoverable in isolated Python. The Open CASCADE area check returned 1.5707963267948966 mm². Journal replay checked 33 moves, two arcs and frames 1, 14 and 33.
- For each new JSON project, round-trip with storage, generate, draft and replay using the installed wheel. All 12 passed across 586 moves with no replay limitation or measured stock area difference. This compares the draft with its plan. It does not certify drawing accuracy.
- At 125% X11 scaling, the window displayed all 12 temporary projects in a Unicode path with spaces. BOM and CRLF inputs saved to canonical project bytes and retained mode 0640. The catalog loaded in the window. Additive transfer accepted all 22 entries, allowed a remap and refused an occupied number.
- Follow up on a distinct install name and icon option, opening external templates as untitled copies, and playback latency under load. The earlier 0.0002551 mm observation concerned display sampling. No geometry or post changes for this milestone. Full qualification and the interrupted archive comparison remain open.

## Linux RC audit

2026-12-20 · [Gate review](OFFLINE_RC.md) and [manual-change contract](CONTROLLER_INTERFACE.md). The [merge build](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50602937422) passed. The development base at `1cb669d` contains the same application source.

Native Debian 13 amd64, Python 3.13.5, cadquery-ocp-novtk and proxy 8.0.1.1.0, Qt/PySide6 and Shiboken 6.12.1. The user preview with source `e7cf5a8c` passed X11 journal generation with xcb plugins inside its own environment. The rollback release remains in place. The audit used a separate wheel `d82945d9fbc460eed4c7f32aa5d71ef8f98d1b4f8321aa61ae7e53d2fc8867d7`, source `692ddadc558dccd77b8aefe672ae4aae51d0952cb63f4243aa4963ae6394011d`. It passed the offscreen desktop check and generated all 60 cases with 4,638 moves and 1,552 stock checkpoints. Maximum path bound was below 7.05e-11 mm and diameter bound below 1.39e-7 mm. Eight thread and tap cases retain nominal limitations. All 60 listing hashes diverged from the pre-header-change reference. No other template identity field differed.

Using that installed wheel, 73 tests passed across transfers, roughing, static import and short callback archive replay. A further 46 passed across offsets, accuracy, geometry, compound stock, counted contour consent and the legacy correction editor. Six new mirrored two-hole checks compare staged and direct uniform growth at 0.9999, 1 and 1.0001 mm. They check area, hole count, point classification and two-way boundary agreement before and after clipping at a fixed limit. This evidence does not support expanding a fixed zone limit or automatically reassigning an authored zone. The transfer checks require no implicit M0 and verify the ordered T1, T2, T3 sequence in both units. No controller response was tested.

### Reference reconciliation

The old references at `eacf04b` preceded the approved post change. Before updating each digest, restore only the old review heading and opening M2 in memory and strip the generated `; SIM ` prefix from simulation lines. All 60 template and 32 saved-example listings reproduced the previous hashes exactly. Ordinary listings had the current unit header, setup reminder and single terminal M2 after M5. Eight rows in each set were comments only. No legacy text was written as an executable program.

Ten of the 16 saved JSON files had historical CRLF digests in both unit rows. Converting the repository LF bytes to CRLF in memory reproduced every one of those 20 old input hashes. The refreshed reference uses the actual LF checkout under `.gitattributes`. No examples changed. Keep exact input identity and all numeric gates intact. The 32 saved rows retained 2,098 movements, 686 stock checkpoints and their limitations.

Run `python -I -m pytest -q tests/test_audit.py` against the installed wheel. Eight checks passed including saved input bytes and generated ordinary and simulated references in both units. For the full comparison use [installed offline comparison](BUILD.md#installed-offline-comparison). To reproduce saved records use `python -I research/boundaries.py` and compare via `turning.audit.differences` with `evidence/stock-boundaries.json`. Never accept a replacement baseline based solely on the output under test.

### Editor file identity on Debian

The installed baseline reproduced three byte changes after typing, undoing and saving. Mixed CRLF/LF and CR-only endings were normalized and Qt replaced nonbreaking spaces. The revised wheel `d33d25aaf1c1c940ff237935a14d29987317a325ebc0d01696eac19075f6ed8b` passed its desktop probe and 14 selected desktop checks. They cover byte-preserving Save and Save as, UTF-8 BOM, line insertions, switching to generated text, changed files, linked reports and protection of older NGC for unposted work. Run the selection below in the test environment with the wheel installed.

```sh
python -I -m pytest tests/test_desktop.py -k 'unchanged_program or editor_new_lines or code_editor_isolation or edit_program_destination or save_paired_review or unposted_steps or export_refuses or stale_project or compare_saved_review'
```

### Debian rehearsal

The second installed comparison of all 60 templates against the reconciled reference reported zero differences. Both native records had identical template fields.

Two clean exports of `c9983c0` on Debian 13 produced identical wheels but different ZIPs with the original packager. With normalized ZIP metadata both archives matched byte for byte. Python 3.13.5, pip 25.1.1, setuptools 84.2.1 and SOURCE_DATE_EPOCH=1797756833 reproduced the application wheel again without an index or build isolation in a separate private builder. The dependency wheels came from the previously verified kit inputs.

| Input or output | SHA-256 |
| --- | --- |
| Installed application source | `448c99f5031d3134a57b1b7fd04b2ccc70943c6b65feb9ef728805e3460ff6fa` |
| Application wheel | `926d1101eb0eddc4c8cc249f6a179ca657095ca95ca0309c4f7bf15c105af7e7` |
| Normalized kit | `119cc1948480dec2286f30e2bf21d82edc1f0e674dc52ef7bcb23f25c0808f43` |

[Kit rehearsal](BUILD.md#debian-13-offline-kit) passed four xcb checks with foreign overrides in a temporary home containing spaces. The initial release survived a deliberate wheel hash failure. A second installation selected a distinct release and switching back restored the original. All four checks required private plugins, matching source and zero replay area difference. Both releases used the same alpha payload. Cross-version migration, final candidate identity and distribution approval remain open.

### Fixed-point listing verification

The original decoder accepted edited coordinates containing underscores and G83 feeds containing exponent notation. Both negative checks failed before the fix. Replay now requires ASCII fixed-point numeric text in the closed dialect and carries inherited peck feed numerically. This changes verification only. Generated programs and the controller-owned pause remain unchanged.

On Debian 13 the source checkout passed all 120 tests in `test_cycles`, `test_replay`, `test_review`, `test_tapping`, `test_threads` and `test_transfers`. The regressions include an edited journal, a full-width digit, an invalid peck increment and a small valid inherited feed. No interpreter was invoked.

### Near-tangent stock and assembly limits

Debian 13 wheel `4257b073ad2467c51434baaa915521f9954e98134de180d88e2cb617c3814674`, source `76666bc98bcd8fc3a1ac9521cf54b054fbee444203d1742bc3ade8d854339e34`. With 0.0000002 mm penetration, six parallel travel fixtures returned empty OCCT intersections even though independent classification placed a boundary point inside stock. Four angled approaches exposed the same issue between the sampled endpoints, cardinal extrema and midpoints. The added normal checks cover line/arc and arc/arc tangencies. A contradictory interior point farther than the kernel epsilon from the other boundary rejects the move. The 0.001 mm search band filters candidate supports after an empty Boolean. It does not authorize removal. Finite probes cannot prove absence of all tiny contacts or establish general first ownership.

The installed wheel passed 133 checks in stock, stock entrance, compound stock, button, advisory, cycles, review, tapping and three desktop cases covering verified exports, rejected park and inspection recovery. Two further off-axis and reflected bar cases passed. All 12 near-contact cases in `tests/test_stock.py` distinguish tangent and clear positions from penetration. A further desktop check confirmed negative contact X diameter and Z in both units. The Setup sheet and full review now state the modeled tool section and the omitted holder and workholding checks. Inspect distinguishes an axial tool from an insert and shows simplified bars on rejection. Recheck old reports with their matching build. A source change during the first checkout run correctly invalidated regeneration. The fixed wheel passed the same comparison.

Filtering remote supports reduced one instrumented 206-move bushing run from 2.51 to 0.93 process CPU seconds inside the new guard across 547 calls. Both runs retained the same draft hash. This measurement excludes display performance and is not a timing guarantee.

### Failed preparation cleanup

The stock-contact wheel above matched all 60 installed cases against the reconciled reference with 4,638 moves and 1,552 checkpoints. No listing or numerical gate changed. With the revised installer the same wheel produced kit SHA-256 `c20273c0dd8066bf8642585e9b4ded78affe46fb07d1220284eed82cdaa43611`. Its application wheel used the earlier fixed epoch 1797756833.

The installer previously left a partial release on a failed virtual environment creation. The new test reproduced the orphan and checks that the previous symlink and content survive. Both `tests/test_bundle.py` checks passed. The disposable kit rehearsal verified the directory inventory across a real pip hash rejection and passed the four xcb checks including rollback. This covers handled preparation failures. Interruption or power loss may still require inspection of an incomplete staging directory.

### Debian dependency inventory

[Kit c20273c0](evidence/debian13-kit-c20273c0.json) records all five wheels and 363 ELF files, including helpers without library extensions. The wheel metadata declares Apache-2.0 for cadquery-ocp-novtk and its proxy. PySide6 Essentials and Shiboken declare LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only. The CAM wheel has no license field. The filename scan found no separate matching license or notice paths. The 77 OCP, 284 Qt and 2 Shiboken ELF files include bundled libraries whose terms need separate review. The count excludes Debian system libraries. This inventory cannot establish redistribution rights or completeness of attribution.

Three bundle tests passed, including an extensionless ELF helper, an embedded notice path, a changed payload and an extra unlisted wheel. Follow [the build procedure](BUILD.md#debian-13-offline-kit) to regenerate the inventory from the final candidate. Record any distribution decision separately in the [reuse ledger](REUSE.csv).

### Stage limits and drawing checks

Debian 13 application wheel `deba6651f0ca8979183e7d0786f55e72eef9ff59c5b93721c3943670ee94670d` with source `379ebd1afe3617029bd55c3032ea3a7f2fe068f044d969efdd489884fcdd158a`. All 60 installed cases matched, including exact draft hashes, 4,638 moves and 1,552 stock checkpoints. The largest internal path and diameter bounds stayed below 7.05e-11 and 1.39e-7 mm respectively.

The previous wheel accepted 0.0000002 mm cuts past a flat limit during drilling and turning, and into a protected round island away from the endpoints and midpoint. Each difference was empty. The revised coverage check looks for a removed boundary point outside permission or a permission boundary strictly inside removal. It uses the same near-contact band and kernel distance check. All three regressions reject penetration and retain exact tangency. The 18 installed checks include the twelve travel cases and three independent Q2 drawing cases in `test_accuracy.py`. These read posted X, Z, F, I and K without the application decoder and measure the final section as two rectangles plus a square less a quarter circle. The 0.375 inch blank, 0.25 inch journal and 0.5 inch length were exercised in both units with 0.4, 0.8 and 1.2 mm noses, including zero leave, save/load and deterministic listing equality. This covers that drawing and mounting only.

Sixteen installed offscreen cases passed at QT_SCALE_FACTOR=1.5. A division merge during a blocked geometry operation discarded the worker, kept exports disabled until regeneration and cleared the review again on undo. Other cases covered compact toolbar visibility, keyboard use, blank-to-journal entry, stale files, manual scope confirmation and playback focus. These timings and assertions cannot establish physical monitor readability.

### Comments-only comparisons and history

The prior CLI and desktop confirmed byte equality without identifying a matching simulation file in the comparison message. Three negative tests reproduced this for a custom block, thread and tap. Six focused checkout tests passed after labeling simulation matches and recording `review_only` separately from `setup_only`. This adds context to comparisons. No program words or automatic pauses changed.

Debian 13 wheel `66d4eae2dc80faa38e12561a7bd7caeaea6426d1abd817d24a53bc8a2aa844d5`, source `68a39103a53995d5afa8e0c4c359feaa01f5439524c4344d256a8148bb230313`. Eight installed desktop cases passed. Both tap and thread saves preserved the older NGC, reported a mismatch and kept NGC export disabled even when a synthetic comments-only match was supplied manually. Inserting an opaque M100 ahead of the journal invalidated both exports. Undo and regeneration reproduced the original listing. Redo again refused planning until the stock, position and modes could be established. Other cases covered cross-file append conflicts, stale saves, inactive block units and saved reviews. The custom block was data only.

### Native edit and regeneration measurements

The broader planning selection for `40f54aa` passed 176 tests covering stock, cycles, roughing, finish, recesses, planning prefix reuse, stock entrances, compound cuts and buttons. The separate [Debian run](evidence/debian13-regeneration-379ebd1a.json) used the installed `379ebd1a` source with `python -I research/regeneration.py --memory --samples 20`. Both projects ran in one process under shared load with other geometry checks. Each project had one initial generation and twenty pairs of alternating fresh and resumed runs. All 40 pairs matched on listing, mapping, setup, replay evidence, strokes and motion. The greatest stock boundary difference was 2.14e-14 mm or less.

| Project | Method | Median ms | p95 ms | Worst event gap ms |
| --- | --- | ---: | ---: | ---: |
| Center work, 21 moves | Fresh | 466 | 735 | 58 |
| Center work | Reuse 2 of 3 | 298 | 484 | 53 |
| Manual changes, 206 moves | Fresh | 8,445 | 12,215 | 144 |
| Manual changes | Reuse 10 of 11 | 4,671 | 6,903 | 161 |

Peak resident memory was 352,180 KiB. After the initial bushing pair it rose from 348,296 to 352,180 KiB across 19 further pairs. The increase slowed but continued. Distinguish retained history, allocator behavior and potential leaks with a longer run before sign-off.

The saved review harness on `cf99336` used a synthetic INI copy, project-specific defaults and the installed `66d4eae2` wheel for Journal, Manual changes, Blind tapped hole and Twin start in both units. Eight report and companion comparisons passed across 630 moves. All four synchronized cases were marked review-only. The four rate warnings reflect deliberately restricted synthetic limits. No installed configuration was used.

### Native playback at two loads

[Playback comparison](evidence/debian13-playback-379ebd1a.json) on the installed `379ebd1a` build, Qt 6.12.1 offscreen. Run `python -I research/playback.py` for 240 slider updates on each of six projects. The repeat also records GUI-thread CPU via `thread_time`. The two runs changed both scheduling priority and concurrent load. Their difference does not isolate any single cause.

| Conditions | Wall median range ms | Worst p95 ms | Worst update ms | Over 24 ms |
| --- | ---: | ---: | ---: | ---: |
| Nice 8, several concurrent geometry jobs | 16.89–55.14 | 104.77 | 153.69 | 1,005 of 1,440 |
| Normal priority, lighter shared load | 4.76–7.09 | 10.98 | 17.56 | 0 of 1,440 |

Normal-priority GUI thread CPU peaked at 12.37 ms. The slowest individual wall update and the CPU peak need not refer to the same sample. Neither series measures the compositor, actual screen refresh or end-to-end input delay. Do not promise uninterrupted playback under saturation.

Across all 519 moves both runs agreed on tool midpoints. Moving and paused display containment differed at the same 32 of 155,648 sampled positions on 152 cutting moves. Twenty were within 1e-7 mm of a kernel edge. The farthest disputed point was 0.0002551 mm from an edge. This describes the sampled display comparison only. It cannot establish a maximum machining error. The separate `--midpoints` run included an ID relief and produced six differences in 54,272 samples. No rendering or geometry change was needed for these observations.

### Directory aliases and special files

On Debian the previous wheel overwrote an externally edited JSON project when Save as used a symlink to its directory. It also replaced a FIFO at the intended project path. Both failures reproduced in temporary directories. The desktop now resolves the parent before checking revision identity and keeps the final path component available for link refusal. Project and review destinations reject special files. Project, editor, companion and review reads check the descriptor as well as the path and request nonblocking open where available. A separate test swapped a file for a FIFO during open. These checks do not provide locking against concurrent writers.

The installed wheel `db9c4ed803e7b09ff06c9594d27a818358ffa4dcc231fe6fce53b2d2fed597e7`, source `036911a9c508e494cace3cdbb21bd561b9d948fcb875c8d1b52e00a323c65327`, passed the desktop journal probe, 71 domain, review, catalog, manual operation and bundle checks and 40 desktop checks. The first desktop process ended on SIGTERM. The repeat ran the complete selection below.

```sh
python -I -m pytest -q tests/test_desktop.py -k 'save or export or compare or editor or project or stale or companion or fifo or unposted or history or paired or replacement'
```

### Bushing and corner controls

[Long bushing run](evidence/debian13-bushing-68a39103.json) on the `68a39103` wheel used `python -I research/regeneration.py --case bushing --samples 50 --memory` in one process. All 50 fresh versus resumed pairs matched. The largest compared boundary separation was below 2.14e-14 mm. Median generation times were 6.11 s fresh and 3.08 s resumed under varying shared load. The longest observed UI timer gap was 195 ms. Resident memory grew from 347,028 KiB after pair 1 to 354,076 after pair 40 and 354,108 after pair 50. Only 32 KiB of growth occurred in the last ten pairs. This is a finite workload with undo history retained.

On the same installed application `python -I -m pytest -q -s research/compare_pilot.py` matched all 72 reference outcomes. All 57 completed routes retained the reference metrics within the supplied bounds, zero excess and missing overlap metrics as asserted by the harness, and matching planned and posted arc counts. Three floor variants encountered bar interference. Nine undercut attempts hit nonproductive edges and three lacked a verified entry and exit. These 15 expected rejections are specific to those strategies and assumptions. No automatic short exit or real timing decision follows.

On the `036911a9` build all 21 bushing checks passed, including 12 independent drawing sections between Z −0.5 and −43 mm. The checks distinguish the R1 lips, counterbore, ID and OD grooves, relief, kerf, blind drilling and the discarded tail. Five additional section checks cover the changes at Z −8 mm through Outside, Pilot, Through and Counterbore and the intact stock across the future kerf. The existing alternate order and supplied-motion checks still pass.

Two journal tests in `tests/test_roughing.py` bound fixed-depth contour removal independently of the kernel offset operation. The ideal section is a union of cylinders. Distance to it increases monotonically with Z and radius within the blank, so a maximum over a removed face occurs on its boundary. A midpoint distance plus half the traveled edge length bounds every point on each interval. Subdivision until the entire boundary passes checks the actual removals at 0.5 and 0.75 mm depth, including the corrective layers. Both runs reject an uncorrected first pass and expose points beyond the band. This reasoning is specific to that section. Counted levels retain their advisory behavior.

## Program output change · e532d956

This release supersedes older instructions about an opening M2. New posted programs can initiate spindle and axis commands. One final M2 follows M5. The unit comment and setup reminder precede the modal line. ASSUME remains a comment, not a move. The post does not set the actual starting position or qualify a machine. Previously saved files are unchanged.

In a network-disabled Debian 13 guest the standalone rs274 interpreter read the unmodified inch and metric journal listings with a synthetic zero-offset T1 table. Each reached 33 motion callbacks including two arcs before PROGRAM_END and exited successfully. This checks interpretation, not real tool changes, starting coordinates, spindle feedback, offsets or physical clearance. Threading, tapping and custom blocks still require a machine-specific post. Their simulated listings contain comments only, and project save leaves the existing NGC untouched.

## Debian 13 desktop kit and cleanup exits

Source `fc5b0d9d` ran in a network-disabled QEMU guest built from Debian 13 amd64 packages. Python 3.13.5 installed the supplied wheels as an unprivileged desktop user. With foreign Python, virtual environment, library and Qt paths, QT_API set to pyqt6 and an invalid inherited platform, the installer selected xcb on Xvfb and reported Qt 6.12.1 plugins inside the new private environment. The journal rendered at moves 1, 14 and 33 of 33 with two arcs and zero replay area difference. The minimal guest warned about the C locale. Physical display, keyboard, LinuxCNC coexistence under load and real machine operation remain unqualified. No controller or HAL session was started.

The same CAM wheel passed 19 targeted Windows Python 3.13 checks. Optional Z cleanup exit trimming shortened the journal nominal motion from 77.03 to 66.97 seconds. This is a motion estimate, not a cycle-time measurement. See `tests/test_roughing.py` for the unchanged section, decoded replay and blocked-exit fallback. The setting defaults off and is omitted from saved JSON when off. Older software will not understand the newly enabled field.

## Routine cuts and Inspect recovery

Windows Python 3.13.18, installed stock engine from `574402cc`, unchanged in desktop `b70280e7`. Compared against the previous installed stock implementation from `9567d0c4` on the same runtime, alternating the segment calculation during generation and decoded replay. Eight jobs covered axial, contour, radial and pecked boring, a faced OD, a stepped bushing, a blended bore and a profiled groove. All listings matched byte for byte. Across 557 move endpoints the largest measured two-way boundary bound was below 0.000001 mm. The 0.001 mm gate is unchanged.

Example combined planning and replay times in seconds were 6.13 → 1.81 for radial roughing, 3.08 → 1.43 for contour roughing and 0.78 → 0.73 for the simple OD. Timing varies with host load. One blended bore run slowed from 3.47 to 3.80 s, then improved on two reversed-order repeats. These are observations, not timing gates.

- The insert and bar each have conservative bounds against each wall. Only separated boxes skip a sweep. For bar overlaps on the working side, project along the dominant axis and include the entire transverse range of the motion, including arc extrema, in the insert clearance proof. Keep subdivision when uncertain. See `tests/test_stock.py`.
- Inspect offers the affected toolpath and tool when identified. A native desktop check canceled tool review without changing zoom, then changed the rejected radial pass count in Rough and regenerated successfully. Saving remains separate.
- The shoulder explanation requires two selected surface contacts and a matching quarter-circle with the correct square corner and finish radius. The amber section stays visible. See `tests/test_remaining.py` and `tests/test_desktop.py`.

## Axial boring bar clearance

Windows Python 3.13.18 installed source `9567d0c4` generated and replayed a straight bore with entrance blends and a shoulder in 1.91 s versus 14.77 s with subdivision forced on the same installation. This is a single local comparison, not a performance threshold. Posted text matched exactly. All 26 move boundaries matched within 0.001 mm with equal section areas.

For negative Z feeds at constant radius, a chord strictly inside the convex insert must sweep the entire stock overlap ahead of the bar. The 0.001 mm proof margin makes acceptance harder. No stock is discarded for clearance. Unproven cases retain subdivision, and opposite-wall and productive edge checks remain active. Run `tests/test_stock.py` to compare a synthetic cut to subdivision and check a wider bar and a leading bar.

## Quick Move removal in Inspect and Setup

Windows Python 3.13.18 installed source `d8307eb0` used the per-move stock records for the fixed group. Green shows removal, and a dashed boundary shows cutting permission when a cutting feed exists. A pure rapid or required air feed has no cutting permission. No completion target is inferred. Row 1 is Start and each group restarts its numbering. Setup includes all cutting rows even when Inspect shortens a long list.

Run `python -I research/detach.py` on the installed wheel. The current 15 jobs converted 28 eligible toolpaths and contained 1,059 decoded movements. The 45 fixed groups contained 401 cutting rows. Every row matched a cutting feed and its removed section lay inside permission. The largest absolute difference between the sum of removed sections and the decrease in group stock area was below 1.72e-12 mm². All original versus converted final stock area differences were zero at kernel resolution. Maximum path deviation was below 8.76e-13 mm.

A separate pecked journal test used automatic station travel, park and a handwritten call with retained incoming stock. The reported roughing rows were 4–7, 12–19, 23–30 and 38. Finishing rows were 4–8. Only the modeled moves were measured. No behavior of the handwritten call was assumed verified.

A follow-up changed the journal diameter after detaching both groups. The authored moves remained fixed and the first group was rejected outside the edited machining area.

## Review scope after a profile edit

[Hosted checks for 7c001e7](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50577862851) passed on Debian 12, Debian 13 and the headless job.

Windows Python 3.13.18 installed source `8826bf8e` passed 152 desktop, geometry, prefix and remaining-stock tests. At 900 × 620 and 720 × 520 the journal comparison showed the original selection beside the edited one. The test clicks the maps, checks Fit both and verifies that the original remains unchanged. A changed edge on a verified region opens Finish extent directly for whole and explicitly selected zones. The dialog names the affected toolpath and uses the original edge caption.

For each of OD, ID and face paired grooves and divided OD and ID recesses, remove each divider separately in both unit masks. All 20 edits opened review with the two original zones marked and no edited zone selected. Selecting only the unchanged pocket generated and replayed in all 20 cases. No selection was inferred across the merged land. A separate two-toolpath test covers canceling the second decision and undoing the complete accepted edit.

## Regeneration after a last toolpath edit

[Hosted checks for 24111db](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50576814339) passed on Debian 12, Debian 13 and the headless job, including the extended template comparison.

Two installed wheels on Windows 11, Python 3.13.18, Qt 6.12.1. [Baseline 2cfa46bf](evidence/regeneration-313.json) and [revised 3bbbda41](evidence/regeneration-air-313.json) each used 20 finish rpm edits per job. [Run the comparison](BUILD.md#edit-and-generate-timing) on the target PC before making conclusions about its performance. The baseline overlapped some other local checks. Timing comparisons are observations under ordinary desktop load.

| Job | Planning | Baseline median ms | Revised median ms | Revised p95 ms |
| --- | --- | ---: | ---: | ---: |
| Spot, drill and ream | Full | 246 | 234 | 244 |
| Spot, drill and ream | Reuse 2 of 3 | 167 | 160 | 164 |
| Manual changes bushing | Full | 4,646 | 4,266 | 4,527 |
| Manual changes bushing | Reuse 10 of 11 | 2,447 | 2,214 | 2,351 |

In each build all 40 fresh versus resumed pairs agreed on posted text and map, setup, replay evidence, strokes and motion. No before, removed or after stock boundary differed by more than 2.14e-14 mm in the physical section. The revised run's largest timer gap was 171 ms during a fresh bushing job. Publication took a median 27 ms for that job. The offscreen test includes the worker and the preview grab but cannot verify display smoothness at the lathe.

The change removes self-subtraction only after a checked movement leaves the identical stock object in place. A regression checks that a rapid into material still fails, a real cut still computes the removed region, and unchanged records carry independent valid empty sections. Another test checks that each distinct consecutive planned state is measured in replay.

The revised Windows wheel matched all 60 stored template identities and replay counts. Across 4,638 moves and 1,552 checkpoints the maximum path bound was below 7.05e-11 mm and the maximum stock bound on diameter below 1.39e-7 mm. These are internal comparison bounds.

Windows wheel `8244afd71549ec2a65ca2add0159a8aebae63ad0c3e0d7ad6d7f85567fcd7b71` also repeated all 192 archived interpreter fixtures through `tests/native_stock.py` in 502.80 seconds. The installed desktop copy matched the wheel and repeated the 206-move manual changes case. The archive covers synthetic inputs and confers no machine qualification.

## Saved project evidence

[Hosted checks for 7b26fa9](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50575578629) passed on Debian 12, Debian 13 and the headless job, including the extended template comparison on Debian 13.

The Windows Python 3.13.18 installation identified by source `2cfa46bf` and wheel `c9bf81fc25102b9d1490c535c30eff83735d5a7cd60e9fd2506499cbd1f39274` checked 30 templates in both masks. Each job used an inch INI with synthetic X, Z, path and spindle limits. Each case saved the job and machine defaults, generated a guarded draft and either a full review or a setup sheet, then verified them through a second generation in the installed package. [Reproduction instructions](BUILD.md#saved-project-evidence) use temporary files.

Each mask produced 2,319 moves across 56 toolpaths. These included 24 profiles, 15 grooves, four drills, four reliefs, three threads, two parting cuts, two spot drills, a reamer, a tap and a quick move. All had generated strokes. Each run recorded 21 rate warnings under the synthetic limits. Four cases per mask retained nominal stock limitations for thread or tap intent. The tap is an offline example outside the manual spindle chooser. The desktop installation repeated the inch Manual changes case with 206 moves and one rate warning.

Separate tests cover changed machine identity, park position, rate, INI bytes and project bytes during verification. The catalog and opaque block test keeps the limitation, omits handwritten content and identifies the block as having no generated strokes. Existing records are protected. None of these checks discovers the controller version, verifies real settings or grants machine capability.

On the same installed wheel, `python -I -m pytest -q -s tests/native_stock.py` completed all 192 archived fixtures in 505.79 seconds. The check matched input hashes, interpreted paths, removal counts, checkpoint counts and stock bounds against the stored 2.9.10 results. This is a repeat of the archived synthetic comparisons, independent of the 60 saved-project checks. It does not attach native evidence to a new user project.

## Edited program recovery

[Hosted offline checks for 33576c9](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50574452631) passed in both Debian environments and the headless job, including the preceding tool change recovery changes.

Windows Python 3.13.18 installed source `717c48a3` passed 20 focused desktop checks. A hidden native window saved an extensionless selection as rough.ngc. A second writer then changed the destination after staging and before the final comparison. The editor kept its modified buffer and the other writer's bytes were preserved. Additional cases cover declining replacement, selecting Text, refusing a linked destination and paired project saves. This final comparison narrows the race window but does not lock out other writers.

## Reordered tool changes

Windows Python 3.13.18 installed source `d8bed297` passed 191 targeted tests. All four station cases (steps and pecks in both units) also matched the archived LinuxCNC callbacks on replay.

With early face finishing enabled the synthetic job changed T1 to T2, T2 to T1, then T1 to T2. Changes 1 and 3 had individual positions. Turning off early face finishing left only change 1. The hidden desktop check identified change 3, retained change 1 and regenerated 41 moves after correction. Tests also cover reopen, cancel, undo, park retention and the difference between an unknown sequence and a verified empty sequence. No machine was connected.

## Wall checks in Inspect and Setup

[Hosted offline checks for 962f983](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50573382624) passed on Debian 12 and 13 and in the headless job.

Windows Python 3.13.18 installed source `a6cff00e` passed 184 tests. A hidden native window verified setup exports in both cut orders at 1150 × 700 and focused on the 3 mm contour with an empty target residual.

Both views now consume the same comparison of consecutive modeled stock states. The setup sheet lists earlier contour lengths and combined X diameter and Z bounds at the toolpath that removed them. Bounds include intermediate arc extrema. Separate spans can have gaps. Only a change in the number of connected sections adds the wall flag. This is an advisory, with no inference about part separation, minimum wall thickness or workholding.

The opposing relief fixture changed one section into two in both orders. With OD first, the following cut removed 3 mm along XØ14 from Z−9 to −6. With ID first it removed 2.6 mm along XØ17 from Z−8.8 to −6.2. The setup-only exports retained those measurements. The test also covers an arc whose maximum diameter is between the two endpoints, explicit selection, focus when only a pink span remains, retained notices when inspecting one residual and reset after invalidation.

A traversal of 60 template and unit combinations on the reporting build checked 114 toolpaths. Of those, 38 affected earlier contours and none changed the number of connected sections. All draft hashes matched the recorded template outputs and all setup sheets matched regeneration. The subsequent desktop changes affect focus and status text only.

## Stock replay from LinuxCNC motion callbacks

[Hosted checks for ab68e22](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50572427588) passed headless and on Debian 12 and 13, including the short archive comparisons.

[Hosted offline checks for 51f2dd7](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50570824824) passed headless and on Debian 12 and 13. The following check adds a separate native geometry input to the stock comparison.

A fresh run against source `e999661d` in a networkless Debian 13 guest matched all 192 synthetic inputs and previously recorded results for LinuxCNC 2.9.10. The guest's rs274 executable, interpreter library and Python gcode binding matched the 2.9.10 package identified below byte for byte. Both G20 and G21 are represented. The 15,808 callbacks included 15,550 planned moves with 778 arcs. The remaining callbacks set synthetic initial positions or represented same-position cycle traverses.

Replaying the interpreted curves on the Windows Python 3.13.18 wheel yielded 5,672 material-removing moves and 5,864 stock checkpoints. The largest controlled-path bound was below 7.05e-11 mm. The largest two-sided stock boundary bound on diameter was below 1.39e-7 mm on the metric paired ID grooves. No move switched between air and material removal. Neither final stock difference contained a face in any case. Windows Python 3.11 independently regenerated the fixtures and replayed all 192 archived callback arrays in batches, matching the counts and boundary checks. The decompressed arrays matched the final archive byte for byte.

The [archived callback data](evidence/debian13-motion-2.9.10.json.gz) is gzip-compressed JSON. Each key identifies a fixed synthetic test and each value contains the numeric motion array emitted by the LinuxCNC Python binding. The [stock report](evidence/debian13-stock-2.9.10.json) associates each array with its input digest, removal count, checkpoint count and maximum two-sided boundary bound expressed on diameter. The [standalone interpreter report](evidence/debian13-rs274-2.9.10.json) covers tool calls, feeds, spindle words, stationary pauses and the canonical sequence separately.

To replay the archive on the installed wheel, install the dev extra and run `python -I -m pytest -q -s tests/native_stock.py` at the repository root. This regenerates the fixed inputs and checks their hashes. It does not need a LinuxCNC installation. The regular tests check archive consistency and replay journal arcs and a G83 cycle in both units. The longer check repeats the stock comparison for every fixture. To collect fresh geometry instead, follow the isolated interpreter procedure below for `tests/test_native.py`.

The comparison reconstructs the actual line and arc endpoints, centers and turns from the interpreter callback stream in inches. It checks the synthetic initial pose and same-position G83 traversal separately. Each real move uses its selected tool, reconstructed from the job, with the control-point shift removed. The check starts from the initial stock and sweeps each interpreted path in time order. It checks removal versus air on every move, both directions of the boundary comparison at each distinct stock state and both final stock differences. A shortened facing cut and a cut shortened into air are independent negative controls.

These checks use the same Open CASCADE stock engine, tool definitions and stage permissions as planning. They test the interpreter handoff. They do not independently certify the physical insert, holder, compensation, real offsets, stock, spindle tracking or setup. The geometry probe excludes tool-change and offset commands. The synthetic starting poses have no travel qualification. Synchronized cutting and custom-block recovery are outside this matrix.

## Machine defaults and velocity warnings

Installed Windows Python 3.13.18 source `e999661d` passed 178 desktop, machine, playback, review, rates, environment and research tests. In a hidden native window the two-start example using `examples/rate-review.ini` flagged synchronized X travel at move 23 while also reporting changed machine defaults. Reloading changed the comparison without changing the project or invalidating its review. Tests also cover removal, unreadable data, formatting changes, explicit application, undo, simultaneous chuck and feed warnings, and removal of stale tab warnings. The paired review save, six ID links and pecked cleanup were checked on that desktop install.

With the same synthetic limits, full review text for the journal, two-start thread, ID thread and ID recess matched source `44c65261` after normalizing only the application source digest. The desktop displays the existing configured-rate comparison. It does not measure following error, observe spindle feedback or authorize machine execution.

## Four roughing strategies with linked passes

[Hosted offline checks for 7d192f2](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50569947030) passed headless and on Debian 12 and 13, including the short research tests.

The [comparative pilot](research/README.md) measures the emitted routes from the current planner. The earlier benchmark assumed a complete return after every stroke, causing 21 audit errors on the two ID fixtures. It now verifies continuity and the last return across the measured stage. A missing position, intermediate pass or final return fails the audit. Only planning failures receive rejection rows.

Windows Python 3.11 and the installed Python 3.13.18 wheel from source `44c65261` agreed on all 72 outcomes. There were 57 successful comparisons and 15 planner rejections. Three floor contours contacted the modeled bar. Nine undercut cases contacted a nonproductive edge and three could not establish a permitted entry and exit. The successful paths matched the previous protected-section, residual, engaged length, end pose and replay measurements. With direct links, five floor passes needed one full return and 39.72 mm less rapid travel. The experimental short exit remains disabled by default.

## Rapid timing from machine limits

[Hosted offline checks for f9b97c8](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50568836903) passed headless and on Debian 12 and 13.

Windows Python 3.13.18 installed source `44c65261` passed 171 tests covering rates, playback, rough pecks, desktop, review, prefix reuse and environment identity. On the installed desktop a hidden window opened a five-level pecked ID recess with `examples/rate-review.ini`. Setup and playback agreed on the rates. Six links mapped to the correct source lines and paired JSON and review NGC saving preserved the displayed listing.

For each entry in `template_choices()` and both unit masks, set the target to Demo and import the synthetic rate-review INI. Generate and compare the draft digest with `evidence/template-boundaries.json`. All 60 matched across 4,638 movements. For each of 2,496 rapids, subtract the previous movement end time from arrival before any pause. The difference agreed within 1e-9 seconds with the longest of straight distance / 12.7, absolute radial travel / 6.35 and absolute axial travel / 25.4 in mm and seconds. Total time matched across units for every pair.

A separate inch fixture with coordinated, X and Z speeds of 0.5, 1.8 and 0.75 in/s changed the journal estimate from 77.0302 to 80.5057 seconds. No machine was contacted. The clock excludes acceleration, overrides and operator delays. Timing does not verify rapid tracking or modify feed, speed or the path.

## Direct travel between recess cuts

[Hosted offline checks for eacf04b](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50567905664) passed headless and on Debian 12 and 13, including the installed Debian 13 template comparison.

Windows preview `76595344` on CPython 3.13.18 used wheel SHA256 `07179302bef9353a6a789fa546727cadc3f02e69e51146a77b8b269a04540fc0`. Four installed comparisons covered internal and external recesses, each with five Z levels or 25 X stations, cleanup and 3 mm peck spacing. Each selected direct axial rapid left stock unchanged. Forced rejection of every link restored the unshortened listing, including identical feeds and chip pauses. In a separate timing comparison with pecking off, the 25-station ID example went from 246.57 to 212.46 estimated seconds and the OD example from 264.29 to 237.80. These estimates use the nominal rapid rate. The hidden desktop check verified each of six link highlights on an ID Z example and matched the saved NGC with the displayed draft.

All 60 template cases retained the same input hashes and 1,552 stock checkpoints. Eight listings lost 136 movements in aggregate. Maximum template diameter bound was below 1.4e-7 mm. Four of the 32 file-based cases changed, removing 64 movements. Of 192 fixed interpreter inputs, 166 retained matching hashes and move counts and 26 changed. Both isolated LinuxCNC 2.9.10 comparisons passed on those 26. The maximum path bound across the record remained below 7.1e-11 mm.

The preceding [import advisory build](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50564862311) passed all three hosted offline jobs. Physical machine and operator review remain open.

## Import advisories and editable pause retention

Windows preview `d7d5a510` on CPython 3.13.18 was built as wheel SHA256 `e9ca8dc527ee50813ec1f543cc8d9b2ef7ccb18dc00d9a4ac70cecbd21c298c9`. The installed import, catalog, manual, prefix and focused desktop selection passed 67 tests. A separate desktop test edited a detached peck in both unit modes. After saving and reopening, removing one pause changed the clock by exactly the corresponding programmed dwell within the test tolerance. The guarded journal save matched the listing. The desktop scan flagged conflicting units, an edited T call and a changed snapshot together while preserving the generated draft and loaded snapshot.

On the installed build, tests/native_record.py regenerated and matched all 192 fixed interpreter inputs against the recorded evidence without invoking LinuxCNC. This establishes input consistency only.

For all 30 synthetic templates, generate once, post in each unit mode, and compare with the 60 hashes in evidence/template-boundaries.json. All matched and none produced import warnings against their own definitions. Replacing each literal T selection on the M6 blocks with a different number in memory produced 96 tool conflicts, one per changed block. This checks the association of nearby structured comments with literal selections, without inferring controller state or actual tool geometry. Dynamic T expressions and ambiguous selections adjacent to a signed comment require manual review. No metadata is mandatory.

## Chip breaking during profile cleanup

[Hosted run 50563792889](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50563792889) at d204631 passed on Debian 12 and 13 with 781 passed and four skipped each. The 3.13 Debian 13 job also passed the installed template comparison in both units. Headless passed 668 checks with 117 skipped. These results apply to the cleanup build, before the import advisory changes.

Windows preview `8b08db82` on Python 3.13.18 uses rough peck spacing for contour corrections and cleanup, including the last counted Z level and restricted recess traces. Feed distance carries across line and arc joins and resets after a pull-away. The editor, dwell stepping, posted replay, finish and spring exclusions, Quick Moves and pocket checks passed in an 18-test installed selection. The guarded desktop preview and paired save matched.

The preceding build matched all 188 synthetic interpreter inputs against their records. The cleanup change affects the X and Z peck examples in both units. Reran those four cases plus four new OD and ID pocket cases in isolated LinuxCNC 2.9.10. Both contour peck inputs matched their previous hashes. Across the ten peck records the largest path bound was below 6e-11 mm. The combined record now covers 192 cases.

## Counted Z cleanup and profile travel

Windows preview source `21f8acf6` on CPython 3.13.18 used wheel SHA256 `537627d41c7419137d55a035e678e9ac9d4f79ed98263e109783ef9957515f93`. The hidden desktop check generated a two-level Z profile with chip breaking enabled, checked the cleanup label and sequence, and compared the paired NGC save to the reviewed listing. Round button tests check clipped entries against the intended wall and residual area. A short local entry cut can clear stock between the previous level and the button sweep. The requested count governs profile levels, with independent facing and split pocket strokes.

The travel and count changes were audited incrementally before the final button entry refinement. The 32 stock and 60 template inputs retained their original hashes. Two and eight listings changed respectively. The largest template diameter bound was below 0.00000014 mm. The 21 count comparisons include interrupted profiles and deliberate button spacing rejections. See research/README.md. These are offline comparisons within the model.

The synthetic LinuxCNC 2.9.10 record covers 176 cases. Matching fixture hashes retained earlier interpreter records. Changed inputs were replayed in isolated Debian with both canonical motion and geometry checks. Six fixtures changed again for counted Z cleanup. Maximum reported path bound was below 7.1e-11 mm. A further 12 synthetic programs on source `21f8acf6` bring the [combined record](evidence/debian13-rs274-2.9.10.json) to 188 cases. These cover both unit modes for clipped button entries on OD and ID, interrupted OD and ID recesses, a two-level blended bore with a straight-sided insert, and a single-level journal. All 590 moves including 40 arcs passed the canonical and geometric comparisons. The maximum path bound for this group was below 5.8e-11 mm. Windows tests separately verify that each extra button entry removes material, retracts along the short cleared path and shifts on the approach plane. The full-precision callback comparison now enforces the same 0.0001 mm path limit as posted replay. All 188 recorded bounds meet it. All 12 new traces were also compared again after tightening the gate. The standalone text output rounds positions to four decimals and cannot certify that limit by itself. Injected drift of 0.00011 mm in either radial or axial position fails the geometry check. These records do not qualify a physical machine or spindle tracking.

## Reproduce the Windows check

Use Python 3.11 x64. Build and install in independent environments. Run pytest from the repository root. Choose a fresh destination for each report.

```powershell
python -m pip wheel --no-deps . --wheel-dir dist
python -m venv .venv-clean
.venv-clean/Scripts/python -m pip install "dist/turning_cam-0.1.0a1-py3-none-any.whl[desktop,dev]"
.venv-clean/Scripts/python -m pip check
.venv-clean/Scripts/python -I -m turning.environment --desktop --wheel dist/turning_cam-0.1.0a1-py3-none-any.whl
.venv-clean/Scripts/python -I -m turning.report examples/stepped.json bushing.txt
.venv-clean/Scripts/python -I -m pytest -q
```

The wheel contains project sources. The installer resolves external wheels independently. Preserve the dependency pins. Recheck OCCT, Qt, font rendering and native library availability after a system change. The Qt offscreen plugin on Windows may require QT_QPA_FONTDIR pointing at the system Fonts directory. A real operator display remains a separate acceptance test.

## Desktop runtime comparison

[Recorded measurements](evidence/desktop-runtime.json) identify one wheel by SHA-256. Windows used pip in a clean virtual environment. The Debian checks used minimal x86-64 QEMU guests, each booted with a distribution kernel and a RAM filesystem containing matching Debian packages, Python, the unpacked application wheel and the pinned platform wheels. Networking was disabled. The guest invoked the same command entry point under isolated Python. Reproduce the application check with `turning-check --desktop` on an installed desktop environment.

The probe checks a semicircle Boolean, opens the journal in the real window, runs generation in the worker, checks the setup text, leading M2 guard and resweep, and renders the preview at 0%, 43% and 100% of nominal motion time. A draft hash covers the text displayed in the review pane, including comments. Replay measures serialization and geometry consistency for this one fixture. It cannot establish a general accuracy bound.

The cross-platform wheel (`105b0344…`) preceded the editor precision fix. Its clean Windows suite passed 220 tests. The subsequent Windows build (`fa21983b…`) adds the editor fix, round-trip checks across the 15 saved jobs, two blind-hole tests and an overlapping profile test. The latter confirms that independently drawn rough and finish regions share remaining stock and that repeated roughing produces no new cuts. The updated clean Windows installation passed 225 tests. Two native LinuxCNC tests skipped because the standalone interpreter and Python binding were absent there.

The current wheel (`28ae5dd5…`) ran on Windows Python 3.11.9, Debian 12 Python 3.11.2 and Debian 13 Python 3.13.5. All three produced identical draft hashes and the same preview midpoint counts. All 12 journal stock checkpoints passed. Both Linux guests measured a maximum boundary bound of 1.34260555e-11 mm, versus 1.34259280e-11 mm on Windows. The other replay fields matched exactly. Each retained two arcs in 33 moves and showed moves 1, 14 and 33. The symmetric difference was zero at kernel resolution. The largest recorded shape tolerance was about 1.01e-7 mm or less.

Linux also loaded libqxcb.so with the dynamic loader. No display server was running. Both minimal images reported a non-UTF-8 locale warning and the offscreen plugin warned about size hints. Verify a UTF-8 locale, fonts, window layout, keyboard and mouse on the intended desktop. Linux package installation, desktop interaction and native controller integration require separate checks.

## Playback checks

Use `python -I research/playback.py` from the root with the installed desktop extra. It sends 240 equally spaced time positions through the real slider for each fixture and processes Qt events after each update. It reports elapsed update costs, including scheduled repaints, excluding generation. This is an offscreen workload. It cannot measure actual display refresh or prove every short move was drawn.

The player uses a fractional clock between slider positions. A delayed tick advances by at most 60 ms of wall time before the multiplier. Each frame starts from that move's accepted stock, even after a seek. The moving mask uses the insert's linear hull, or endpoint silhouettes, flat-edge ribbons and swept corner disks on true arcs. Axial drills use their axial sweep. Qt clips the mask to the recorded section at paint time. A rapid or a move that removed nothing keeps the recorded stock. This mask can have display artifacts. Pausing recomputes the partial kernel sweep at the same fraction. A failed reconstruction hides the frame. Neither mask nor preview result is available as planner input.

[Windows frame measurements](evidence/playback.json) use the wheel identified in the report. A Debian guest was running on the host during sampling.

| Fixture | Moves | Median ms | 95th percentile ms | Worst ms | Updates above 24 ms |
|---|---:|---:|---:|---:|---:|
| Journal | 33 | 4.39 | 5.49 | 14.85 | 0 |
| Stepped bushing | 191 | 5.10 | 6.65 | 8.88 | 0 |
| Twin start | 56 | 4.46 | 5.24 | 8.51 | 0 |
| OD profile groove | 82 | 4.31 | 5.75 | 6.23 | 0 |
| ID profile groove | 82 | 3.97 | 5.61 | 15.35 | 0 |
| Face profile groove | 82 | 3.96 | 4.97 | 5.59 | 0 |

The separate midpoint pass verified tool translation on all 526 movements. For the 152 moves with recorded removal, it compared the moving mask with the paused kernel section rendered by Qt on a 32 × 32 grid across each removal bounding box. There were 71 differences out of 155,648 samples. Thread stock stays nominal. These comparisons cannot establish dimensional accuracy or clearance.

Run `python -I research/playback.py --midpoints` for the smaller cross-platform comparison. On Windows and both Debian guests the moving and paused masks differed at 2 of 11,264 samples on the journal, 1 of 14,336 on the ID relief and 16 of 28,672 on the OD profile groove. All three systems reported the same counts, including the maximum per cut.

A previous display-only Qt subtraction misclassified every sample on two overlapping OD plunges. The revised item paints the cut clipped to the prior section. The pixel regression renders both plunges and a floor blend to offscreen images, comparing moving and paused fills. Pausing always asks the kernel for the actual partial section.

## Blind hole sequence

The Windows test for [Spot, drill and ream](examples/center.json) replays 21 moves in both unit systems. It checks cumulative section area against the spot cone, the pilot cylinder and point, and a further 4.5 mm² removed by the reamer. It checks five peck depths, feed withdrawal, zero residual zones, zero kernel replay difference and rejection of reaming without the pilot. The expanded native matrix below includes this job with explicit pecks, G83 and a detached pilot.

## What to inspect

|Area|Repeatable offline example|Remaining work|
|---|---|---|
|Section|Journal divisions, shared shoulder, .0001 mm strip, analytic fillets, measured edges and reflected obstacles|Prove topology edits through more complex splits, multiple holes and narrow offsets. Conservative rejection remains possible on compound contacts.|
|Planning|Face-first journal, annular face and bore, early face finish, OD and ID Z/X, independent profile windows and contour levels|Extend isolated pockets, arbitrary contour subsets, heavy cleanup recovery and interrupted re-entry. Operation and routed transfer rejections retain earlier completed stock views. An opaque transition, stale override or replay failure may still discard the whole candidate.|
|Bushing|Compare supplied-motion matrix with the generated stepped bushing and ID groove first. Inspect the kerf and the discarded floor deviation in BUILD.md.|Qualify alternate tools and entry variants. Preserve both full-stock and part-only comparisons.|
|Center and blade|Centerline spot, drill, explicit peck, flat ream, nominal rigid tapping, rectangular and profiled ID/OD and face grooves, independent finish paths, side-cutting traverse, terminal cutoff|Check inaccessible undercuts and qualify tapping reversal distances independently. Verify chip breaks and G83 on the intended setup.|
|Thread|Phase intent at common Z, tapered lead correction and flat-root section preview|Unverified target phase, form standards, cutter fit, start acceleration and pullout. SYNC is an annotation only. No clearance credit from thread valleys.|
|Manual|Editable Quick Moves, detach and regenerate, typed stops and coolant events, repeated routine recovery, input-unit check, append, tool signatures|Reaming, tapping, parting and threads cannot be detached. Freeform text remains opaque. Live controller integration is outstanding.|
|Inspection|Chronological residuals, conflict area with XØ/Z bounds, failed segment and mounted insert, noncutting edge when known, stage and T reference|Review scale and visibility on the actual operator display. A rejected alternative is diagnostic only. No guaranteed exact contact instant or physical interference assessment.|
|Playback|Feed, RPM, lead and assumed rapid timing, interpolated insert and progressive section. Exact kernel reconstruction on pause|Measure actual frame time under operator hardware and large jobs. Ghost shows only modeled bars. The optional chuck reminder is axial only. Jaws, toolpost and machine travel are absent.|
|Output|Review dialect reparse in both units, arc sense, feed, full-curve error bounds, explicit pecks and reswept stock|Offline native replay includes changes and park with synthetic origins. Physical swaps and offset motion remain unqualified. The motion decoder does not model arbitrary programs. A passing area or point check cannot certify a global .001 mm bound.|

## Computational checks

The optional offline G83 mode uses an R-referenced explicit plan. The decoder independently expands the formatted G17 G98 cycle and maps all child moves back to its line. An incompatible expansion falls back to the explicit path. Confirm the [LinuxCNC cycle implementation](https://github.com/LinuxCNC/linuxcnc/blob/2.9/src/emc/rs274ngc/interp_cycles.cc) and [rapid re-entry constant](https://github.com/LinuxCNC/linuxcnc/blob/2.9/src/emc/rs274ngc/interp_internal.hh) against the actual installation. No automatic conversion of stock-front pecks is performed.

The offline listing uses 12 fractional places. At nine places a formatted inch bushing produced a high OCCT tolerance on motion 68 despite a small coordinate deviation. The resweep now decodes the actual formatted coordinates, subtracts the mounted control translation, repeats the stock transactions and compares the final faces in both directions. A change in air versus material contact also fails the check. Blocks and synchronization return a visible limitation.

The line bound covers every point by convexity. For arcs the bound includes center displacement, starting radial vector displacement, maximum radius times sweep error and endpoint closure. Motion deviations above .0001 mm and recorded OCCT entity tolerances above .0001 mm are rejected. The latter measures topology metadata. It cannot certify physical accuracy or numerical error accumulation across all stages. Keep the .001 mm end-to-end requirement open pending independent evidence.

The rounded convex tool sweep first sweeps its polygonal core over true arcs of at most a quarter turn and then applies a circular dilation. The operation distributes over the union of those patches. This reduced the largest recorded tolerance of the semicircle case from about .000102 mm to about .0000001 mm. The display and output continue to use the original whole arc.

## Before target qualification

1. Record OS, Python, OCCT, GUI and LinuxCNC versions and the machine configuration revision. Run the offline checks on the intended Debian installation. Compare with the [offline CI runs](https://github.com/jacob-cnc/Turning-CAM/actions/workflows/offline.yml) and record any local differences.
2. Review program unit handling, diameter X and radius I, direct T numbers, tool touch datum, active offsets, park, spindle direction, feed mode, path control and coordinate limits with the operator. Preserve the software boundary against offset writes.
3. Compare replay from the native interpreter with the intended controlled path and physical swept tool. Include arc extrema, tiny moves, transitions, modal changes and every expanded cycle. Resolve every discrepancy exceeding .001 mm before marking the family eligible.
4. Require spindle-correlated evidence for threading, including index, phase at the part, lead on taper, entry, pullout and actual fault attribution. Keep optional modes unavailable without evidence.
5. Attach the recorded build, setup, family evidence, release notes and operator acceptance before enabling production exports. Keep test artifacts separate from executable machine files.

## Controller references

The Q translation follows [LinuxCNC interpreter source](https://github.com/LinuxCNC/linuxcnc/blob/master/src/emc/rs274ngc/interp_queue.cc). Review [lathe arcs and diameter mode](https://linuxcnc.org/docs/stable/html/lathe/lathe-user.html) and [G33 drive-line synchronization](https://linuxcnc.org/docs/stable/html/gcode/g-code.html#gcode:g33) against the actual target version. These references describe baseline conventions only.

## Debian 13 offline interpreter baseline

[Case metrics](evidence/debian13-rs274-2.9.4.json) cover journal, stepped bushing, face groove, internal and external recesses, and two bushing drill depths per peck (5 and 6 mm). Each ran with both G20 and G21. Windows generated the fixtures and compared the traces. A networkless QEMU x86_64 guest with Debian 13 packages ran the two interpreters. Linux 6.12.117+deb13-cloud-amd64, Python 3.13.5, linuxcnc-uspace 1:2.9.4-2+deb13u1. No HAL, machine configuration, physical offsets or motion hardware.

To check whether the stored interpreter results still refer to the current synthetic inputs, run `python -I -m pytest -q -s tests/native_record.py` with the installed desktop wheel and development dependencies. This separate check regenerates both unit modes without invoking LinuxCNC. It compares case membership, exact interpreter input hashes, motion and arc counts, dwell counts and duration, and checks the presence of trace digests and the reported path limit. It cannot revalidate a stored trace or detect changes to the interpreter itself. Re-run the isolated interpreter for changed inputs, controller versions or changes to how paths are measured.

To repeat with a matching LinuxCNC installation and the project dev dependencies, run **python -m pytest -q tests/test_native.py -rs**. The Python interpreter must see the distribution's LinuxCNC gcode extension. A missing binding or rs274 executable skips its own test. Skipped cases provide no evidence. Run only in an isolated test environment. The test never reads operator programs. Temporary fixtures replace assumed starting poses with synthetic rapids, omit the initial review stop and use zero offsets. These transfers have no setup or clearance qualification. The application's guarded listing stays unchanged.

- The [standalone interpreter](https://linuxcnc.org/docs/stable/html/man/man1/rs274.1.html) ran in batch error-stop mode in fresh working directories with dummy T1 through T10. All 14 cases ended normally. Its 1,014 canonical movements include 24 synthetic poses and four same-position G83 XY traverses. All 986 programmed movements matched in order and mode, including 32 G18 arcs. Checks include line association, tool number, speed setting, feed, endpoints, centers and direction. A separate negative control rejected a G95 feed without spindle speed. Hashes use LF fixture bytes and standalone output with CR removed.
- The standalone text rounds to four decimal places. Half a printed increment in inches is 0.00127 mm. For a separate full precision comparison the Python gcode binding reported inches via callbacks. The test reconstructs every line and arc and bounds displacement against the original controlled path over the full parameter interval. Worst bound across both units was below 4.56e-11 mm. All G83 initial positioning calls had exactly zero displacement. A test injecting 0.002 mm error fails comparison as expected.
- A preliminary Python callback probe segfaulted during synthetic tool selection. The cause remains open. The geometry-only callback fixtures omit T/M6 and G43 and use anonymous zero-offset coordinates. The standalone interpreter exercised those blocks. The disposable guest also reported a missing previous parameter file when creating scratch parameters. No persistent parameter file was loaded.

This establishes a fixture-level result for command geometry on 2.9.4. Repeat with the intended machine configuration. Interpreter results alone cannot establish stock topology, removal accuracy, tool-change travel, timing, servo behavior, threading or actual part accuracy. Keep the review guard.

### Target interpreter repeat

Repeated the standalone and geometry-only runs with [LinuxCNC's Trixie amd64 distribution](https://linuxcnc.org/dists/trixie/2.9-uspace/binary-amd64/) in the same ephemeral guest environment. Replaced the Debian linuxcnc-uspace package entirely with linuxcnc-uspace_2.9.10_amd64.deb. SHA256 8c71102765ca0df4d4e7b0a342848195f51f2d713e434500ff09c1a324f9d771 matched the distribution Packages index. The [2.9.10 case report](evidence/debian13-rs274-2.9.10.json) contains the same 14 baseline results as the 2.9.4 report. All 14 full precision callback arrays were identical across versions too. This repeat retained the geometry-only exclusions and did not reproduce the preliminary M6 probe or G95 negative control. No machine INI, remaps, controller, live tool table or connected drives were involved.

### Blade spacing and chip withdrawals

Extended the 2.9.10 run to 18 cases, including the face groove and stepped bushing with chip withdrawals in both units. All 1,572 planned movements including 44 arcs passed both comparisons. The 1,614 canonical movements include synthetic poses and stationary G83 positioning. The original 14 fixture results were unchanged. The four additions have only been replayed on 2.9.10. The maximum full-precision path bound remained below 4.56e-11 mm. The earlier Python callback limitation still applies.

### Parting datums

Added six 2.9.10 cases for a 2 mm wide blade in a 3 mm kerf with a Ø12 stop over a Ø10 pilot. Q1, Q2 and Q6 each ran in G20 and G21 with dummy zero offsets. Independent tests assert the controlled Z at −32, −34 and −33 mm respectively for the same +Z edge at −32. All 24 cases passed both interpreter comparisons. The 1,608 planned movements include 44 arcs. There were 1,656 canonical movements including synthetic poses and same-position traverses. Results for the earlier 18 cases stayed identical. This verifies coordinate conversion for the stated touch conventions. Verify real tool touch and active offsets separately.

### Shared profile and partial facing

Added a full-cap operation followed by a land-only profile, plus an explicit partial cap finish in isolation. Both ran in G20 and G21 on 2.9.10. All 28 fixtures passed both comparisons, covering 1,686 planned movements including 44 arcs and 1,738 canonical moves in total. Earlier results remained unchanged. See tests/test_finish.py for the separate negative control where a partial cap obstructs a later operation.

### X roughing across recessed profiles

The two templates now also run with X stationing in both units. The 2.9.10 report covers 32 cases, 2,418 planned movements including 60 arcs and 2,474 canonical calls involving movement. The 28 previous metrics are unchanged. Both strategies yielded the same kernel section for each example. Tests include tangency, a .0001 mm land, a disconnected interval behind a wall, equal station count, fixed DOC remainder, missing pilot and oversized boring bar. No result certifies suitability of the opening engagement or actual chip evacuation.

### Recess contour levels

Both recesses now run with contour roughing in G20 and G21. Each new program retains 18 arcs. All 36 fixtures passed both comparisons in LinuxCNC 2.9.10, with 2,978 planned movements, 132 arcs and 3,038 canonical movements including fixture positioning. Maximum whole-path comparison bound was below 5.13e-11 mm. The 32 previous case metrics stayed unchanged. Numeric replay concerns the commanded geometry only. The native contour fixtures use fixed DOC. The count-mode permission and rollback checks run in the planner suite.

### Separated pockets

The 2.9.10 interpreter and callback checks passed 40 fixtures with 3,538 planned moves including 132 arcs and 3,602 canonical movement calls. All 36 prior entries were unchanged. The four additions cover separated OD and ID pockets with contour roughing in both units. The new cuts use straight walls and floors and do not blend across the skipped central land. Maximum commanded-path comparison bound stayed below 5.13e-11 mm. The installed Windows wheel passed 153 tests with the two native checks skipped locally and exercised separately in Debian. This evidence does not establish physical machine performance.

### One-level exit and contour audit

44 interpreter fixtures passed LinuxCNC 2.9.10 with 3,622 planned moves, 144 arcs and 3,690 canonical movements. All 40 prior rows stayed unchanged. The new OD and ID quarter blends each preserve three clipped arcs in inch and metric programs. The largest commanded-path bound across fixtures remained below 5.13e-11 mm. After sharing the contour band logic, regeneration reproduced the same fixture bytes and passed comparison against the recorded interpreter traces.

The installed Windows wheel passed 162 tests with two native checks skipped locally. The separate contact measurement checks cover five travel directions. The [research report](research/README.md) records 57 replayed paths and 15 planner rejections. No lathe, spindle, physical mount or runtime trajectory was tested.

### Independent groove finish paths

The [2.9.10 report](evidence/debian13-rs274-2.9.10.json) covered 58 interpreter fixtures at this stage. The five new finish paths ran on the face groove in both G20 and G21. OD and ID relief used different roughing and finishing blades, split passes, two finish layers and one spring pass. These 14 new cases contributed 664 movements. All 44 earlier rows were identical. The combined results cover 4,286 planned moves, 144 arcs and 4,372 canonical movements. The largest callback path bound was below 5.13e-11 mm.

Independent section checks probed both walls and the floor. With a 5 mm wide by 4 mm deep face groove and a .2 mm blade radius, the two uncut corner fillets total about .01716815 mm². Walls only retains another .635 mm² on the floor. Floor only retains another 1.016 mm² on the walls. Both use .127 mm physical leave. The OD and ID spring repeats removed no additional area at kernel resolution. A non-lateral finishing tool was rejected for split travel. Additional inch draft checks decoded the controlled point at each blade edge, the common center handoff and feed withdrawal. Both Q1 and Q2 OD and Q3 and Q4 ID matched the hand-calculated Z and physical radius targets within 1e-9 mm. These edge checks used the internal decoder. The native relief fixtures use Q6 and Q8 center datums. These tests address commanded geometry in the selected section and synthetic interpreter state. Workholding, blade side clearance, actual load and controller behavior remain unqualified.

### Profiled groove geometry and blade cleanup

The [2.9.10 results](evidence/debian13-rs274-2.9.10.json) include OD, ID and face examples with cleanup disabled and enabled, each in both units. Six plunge-and-finish cases preserved six arcs each. Six cleanup cases preserved twelve each. The 70 fixtures had 5,168 planned movements, 252 arcs and 5,266 canonical movements. The largest callback bound was below 7.05e-11 mm. Regenerating the fixtures after extracting the shared arc geometry matched the recorded inputs and both native traces. The 58 earlier results were unchanged.

For the example, the 6 × 4 mm central cut plus two 1 × 1 mm triangular entrance cuts less two R1 fillet remnants gives 24.57079633 mm². The 2 mm blade has .2 mm corners. The R1 floor blends become R.673 anchors on cleanup with .127 mm normal leave and R.8 on finish. The 45° chamfer, wall and floor each passed probes .001 mm either side of the expected rough boundary. The three orientation tests compare the whole intermediate section to a separate uniform offset of the retained part. Before cleanup each had over 3.9 mm² of excess section. The rough and final comparisons after cleanup were each below 1e-7 mm² symmetric difference. These area checks alone cannot prove a distance bound.

The negative cases cover a missing ID pilot, an overwide blade, insufficient reach, disabled lateral cutting, excessive cleanup engagement and a wide blade that leaves the floor untouched. A re-entrant part with a 4 mm opening and 8 mm base retained the two 2 × 4 mm undercut triangles plus both tool corner remnants. The planner gives no removal credit for these regions. Verify reach, blade relief and real workholding separately.

### P11 detached moves

The Windows wheel `37182f303ea7ff386152edf7ed9c0e47d1d826746c5c589a1d880932668a5a67` passed 238 tests across two disjoint runs of 96 and 142 passes. The two LinuxCNC tests skipped on Windows. The installed package collected 240 tests in total.

The [78-case report](evidence/debian13-rs274-2.9.10.json) includes eight additional LinuxCNC 2.9.10 interpreter runs. Each unit system covers the blind hole in three forms and the detached ID blade path. The center jobs kept 21 reference movements each. G83 generated one extra same-position canonical event compared with explicit pecks. The ID groove kept 12 arcs in 82 movements per unit. All 70 earlier inputs were regenerated and compared to their stored traces after the hull correction. The aggregate is 5,458 planned moves, 276 arcs and 5,578 canonical movements. The maximum callback path bound stayed below 7.05e-11 mm for these cases.

During ID groove conversion a roughly 2e-15 mm axial difference between the ends of a radial stroke interleaved the bar corners in sorted order. Applying a distance tolerance while building the two hull halves could discard a true extremum. The revised algorithm first orders the convex boundary by turn direction, then simplifies nearly collinear points and checks every source point against every retained supporting line. Forward and reverse bar sweeps are tested at zero perturbation and at ±2e-15 and ±2e-6 mm. The tests compare swept area with the rounded-rectangle formula and check both endpoint footprints.

Windows regressions compare tool number, spindle speed, feed, controlled geometry, arc direction and final section before and after a saved conversion. They also cover air-only feed rejection, centerline and reach violations, selecting a partial land with a neighboring cap, stale results, confirmation, cancellation, undo and redo. A passing comparison applies to the unchanged conversion. The operator must inspect any subsequent edits.

Use `python -I research/detach.py` with an installed wheel for the broader conversion check. It loads all saved jobs with eligible operations and both divided recess templates. After each replacement it saves and reloads the job in memory and regenerates the plan before converting the next operation. It compares the original and final decoded sequences and full remaining sections, then independently replays the new listing. This run requires assertions enabled. On Windows the 14 jobs contained 26 eligible operations and 1,121 movements in total. All final section comparisons and replay differences were zero at kernel resolution. The largest computed path deviation between original and converted listings was below 8.76e-13 mm. These comparisons measure consistency on the sampled jobs.

The Bushing section template previously requested 1.27 mm DOC on a Ø0.8 mm button and attempted to bore without a pilot. The revised section uses 0.6 mm DOC and a pre-existing Ø10 mm through pilot. Stepped bushing retains a solid blank and a separate pilot operation. The template menu was exercised offscreen for both bushings and the spot, drill and ream sequence. All three matched their saved projects.

### P11 offline exchange and launch

The Windows installed-package run passed 168 tests with the two native interpreter tests skipped. After routing Check NGC through the selected reference and adding two cases, a rebuilt wheel passed all 24 desktop, catalog and manual workflow tests. The isolated installed entry point opened examples/stepped.json with examples/tools.json, 11 operations, five reference tools and no generation worker. Verified occupied-slot rejection, skip, batch undo/redo, fresh-file protection, unchanged handwritten T words, failed reload recovery, missing metadata and advisory mismatch handling. The four-tool example reports T1 and T2 as different, T3 as absent and T4 as matching. No live controller, offset transfer, automatic Git sync or machine qualification is implied.

### Setup and manual event checks

The corrected Windows wheel `ce41b4b2e73bac48da9fed7ea8fd866b2ff076f579df8c7a44fd4bc342ac2cc1` passed dependency checks and the journal desktop probe, including the original 33-move draft hash. The full run passed 250 tests with two native LinuxCNC tests skipped on Windows. An earlier build had reused the zone selector variable for a restored Z coordinate. Reinstalling the corrected wheel over that build passed all 29 desktop tests. Regenerating the 78 native fixtures on the corrected installation matched the earlier inputs and stored traces. No new controller run is implied.

The optional chuck test uses a journal with a rearmost insert Z of −.500 in. Faces at −.626 and −.625 in do not flag, −.624 in and zero do. All four produce exactly the same guarded listing as a job with no chuck location. Additional cases cover a bar projecting behind an insert, a drill tip, short and long arcs in both directions, rapid motion, opaque exclusions and the destination setup on append. Clearing the field hides the guides. Switching units preserves the same physical face. Distant guides do not shrink the part. See the [default-size Windows capture](examples/chuck.png).

The custom block tests exercise five structured event types, a repeated coolant request, a mismatched event payload, raw M8, a final unknown routine, two consecutive removal-only declarations between journal stages, missing incoming material, mismatched entry, active comments and inactive units. Recovery consumes no credit for unverified cuts. The [editor capture](examples/event.png) shows the position fields before confirmation can be applied. Offscreen tests exercise insertion, cancellation, duplication, text changes, undo and unit reconfirmation. The review post does not activate any of these commands on hardware.

### P10 rigid tapping

Windows wheel `634bf815471911610727fc99c560ac9ad2d3a2db33ee4e6fb362514468ef8f8d` passed 264 tests with three LinuxCNC-only tests skipped. All 12 additional translated-depth tests passed on that installation, for 276 distinct passing tests. The 78 ordinary fixture inputs regenerated unchanged and matched the stored interpreter traces. The project conversion check now covers 15 jobs, 28 detached operations and 1,141 movements. All 15 final nominal sections matched. The new job converts the preceding spot and pilot while keeping tapping synchronized and treating physical thread removal as unverified.

The [four fixed probes](evidence/debian13-rigid-tap-2.9.10.json) used LinuxCNC 2.9.10 in the networkless Debian 13 guest. Both the standalone interpreter and the geometry callback probe ran each combination of G20/G21 and M3/M4 in a separate temporary directory. See `tap_probes`, `compare_tap` and `test_native_tap` in [the native tests](tests/test_native.py). These are separate from the 78 ordinary fixture replays. The probes use fixed numbers independent of the project and never enable tapping in the application post.

The standalone interpreter reported the selected spindle direction, speed-feed synchronization at the expected printed precision, one RIGID_TAP and synchronization cancellation. The geometry callback used inches in both modes. Converted to mm, the tap endpoint was Z−16 from X0 Z1.27. An incremental +2.54 mm traverse finished at Z3.81. This checks the interpreter's logical return point. The largest observed coordinate difference was below 1.22e-11 mm. The Python binding also logged a variable-file link warning in the fresh directories. All four probes returned success. The callback exposes neither the reversal excursion nor instantaneous tracking. Printed canonical numbers do not prove submicron lead accuracy.

The Windows tests use a separate generated 20-move spot, pilot and tap example, both thread hands and both units. They check pitch-driven timing, unchanged stock, guarded two-move mapping, tool signatures, nominal full form, advisory reach, and rejection of altered hand, RPM, pitch, reserve, reversal Z or off-center entry. Negative geometry cases include a pilot .002 mm below or above nominal, .001 mm short of the reserved depth, a shortened tool and a mismatched region. An exact bottom and through exit are also exercised. An additional 36 combinations tested faces at −40.173, 0 and +6.35 mm in both hands and both display units. At each location the pilot .001 mm short failed. Exact depth and .001 mm extra passed with the return at the original clearance position. Across the 24 accepted combinations the maximum decoded path bound was below 1.23e-11 mm. An arbitrary numerical reserve cannot establish machine feasibility. Require target data on both directions of reversal, actual tool form, pilot preparation, depth margin, pitch tracking, synchronization inputs and fault handling.

### Thread replay and setup

Three saved projects matched their corresponding template constructors in the isolated Windows installation. Each replayed in millimeters and inches. Metric ID had 12 synchronized segments per listing, tapered OD had 14 and twin start had 28. Across these six listings the largest formatted path bound was below 8.05e-12 mm and the largest phase or drive-distance rounding discrepancy expressed along Z was below 1.22e-10 mm. These figures compare the serialized intent to the nominal reference. They do not measure attainable machine accuracy.

The six-form tests use three starts and a spring pass in both units. They include left-hand ID and right-hand tapered OD geometry. Negative tests cover an invalid pitch diameter, oversized internal insert, missing or excess crest material, insufficient zone, false phase that agrees with a faulty internal command and fictitious thread clearance after a subsequent move. A separate manual recovery test keeps one tool call while restating the supplied position.

The prior 44 non-threaded native cases regenerated byte-for-byte and passed comparison to the recorded interpreter traces. Synchronized lines remain inert annotations. No native phase, tapping, encoder or axis tracking evidence is claimed.

The isolated Windows wheel passed 184 tests with two native interpreter checks skipped. After the final thread summary wording change, a rebuilt wheel passed the 20 focused thread and editor checks.


### Static import review

Windows wheel `3cad936272a686f454dceb1b421f471137ecdd201bccfeb79ac1bcf697515d5d` passed 82 focused tests across import, manual operations, desktop, transfers and catalog. Each of the 16 saved jobs generated literal units and signatures and returned no conflict against its own tools and mode. The installed `turning-import` command identified metric units at line 3 of the stepped draft, prompted for a switch from inches and reported T1 through T5. [Import tests](tests/test_import_check.py) cover an unchanged file pair, signature conflicts, spaced words, comments, ambiguous sync lines and explicit tracking evidence. These tests exercise caller-supplied inputs only. They provide no live event or machine qualification.

### Thread sizing and section comparison

Windows wheel `980f2e92e66bdec369159ee6c42132b9e46bb0d9b95ef1c7d1044e975a5082a9` passed 159 focused tests. [Geometry cases](tests/test_thread_form.py) cover all six families on both sides, signed taper transfer, major diameter entry, axial flats, shallow nose-only contact and independent tangent-line calculations. Desktop checks include cancel, edit after calculation, unit conversion, taper reset and invalid inputs. The [calculator capture](examples/thread-size.png) uses the unmodified tapered OD fixture.

In the existing twin-start job, the 0.1 mm nose at the specified depth spans 0.02500336 in axially at pitch diameter. The ideal opening is 0.03125 in. The measured difference of −0.00624664 in is a section-width difference, not a recommended infeed adjustment. The regression verifies that editing pitch diameter alone leaves commanded paths unchanged. These are geometry and interface checks only. Actual insert qualification, threading phase, helix, gauge fit and controller behavior remain open.

### Stock boundaries throughout replay

Windows wheel `28ae5dd531b18fd26d7ccf85c36381a5290697a047f60ca766ec167d2f3732db` passed 389 tests with three native skips. The expanded 11-test accuracy suite passed separately on the same installation, including seven later cases. The prior 106-case LinuxCNC run is historical evidence on a different wheel.

Run `python -I research/boundaries.py` with the wheel installed. The [32 results](evidence/stock-boundaries.json) use the same mm geometry for each saved project and independently post and decode in each unit system. The tool snapshot is excluded. Input and draft hashes identify each comparison. Across 2,190 replayed movements and 686 stock checkpoints, the maximum diameter bound was 1.203e-10 mm or less, in the inch face profile groove. The maximum path formatting bound was below 7.05e-11 mm. Taps and thread fixtures report their respective limitations.

[Adversarial tests](tests/test_accuracy.py) include a transient error with unchanged final stock, a 0.0007 mm deep notch with under 2e-7 mm² removed, a bulging arc with unchanged endpoints, reversed and subdivided loops, shifted circle seams, missing components and reassigned holes. Correspondence can conservatively reject equivalent loops if alignment fails. These results measure decoded output against planned stock. Separate dimensions and tool-contact oracles remain necessary to identify shared planning errors.

### Annular face and bore

Windows wheel `590e125f248cc036291c0b0d13b24db3f20c8f9fd4e9757dbe71dc82e72b621b` passed 138 focused tests across three runs. Three native tests skipped on Windows. The [combined ID tests](tests/test_faced_bore.py) verify both face sequences in Z, X and contour roughing. They measure the cap before boring, check the compensated quarter circle, verify the exact expected residual of (1 − π/4) × 0.4² mm² and compare replay stock. Separate stages, equal count, zero leave, repeated finish and tool changes are covered. That build rejected a missing pilot, missing authored face or wall, partial finish and bar interference. See the later selected annular finish tests for the expanded scope.

Eight new [LinuxCNC 2.9.10 fixtures](evidence/debian13-rs274-2.9.10.json) cover standard Z, early face finish, X and contour in both units. They have 102, 106, 240 and 228 movements respectively. Contour retained 24 arcs per case, the others two each. Across 106 ordinary cases there are 8,714 movements, 476 arcs and 8,878 canonical movements. Maximum callback bound is below 7.40e-11 mm. These are offline checks with zero machine offsets.

### Tapers from the face

Windows wheel `314b7481137fdd010d837feae5cff5bc50044613789dc20350e0e87f41b274f7` passed 374 tests with three native skips. [Roughing checks](tests/test_roughing.py) compare the last radial level to the normal projection on a 0.23 slope. They cover an interior arc extremum, a consumed wall, a rejected Z approach on the reverse taper and an accepted X approach with a button insert.

All 98 program byte streams matched the saved inputs. The four new LinuxCNC cases each retained two arcs, with 48 moves on the widening taper and 113 on the reverse. All 94 earlier input and interpreter trace hashes stayed identical. Recomputing the bound against unrounded planner geometry changed four OD contour and split results by less than 3e-15 mm. The [report](evidence/debian13-rs274-2.9.10.json) records the recomputed values. The largest bound remains below 7.05e-11 mm.

### Interrupted groove traverses

Windows wheel `20f0e073d4dda85f25fd0052562ff6c540dfff93ddd00b4082defc3db73dab06` passed 103 focused tests with three native skips. [Section and stock checks](tests/test_interrupted.py) resolve one interval at the protected shelf and 0.0001 mm above it, and two separate intervals 0.0001 mm below it. The inner endpoints match the analytic corner intersection within 0.0000001 mm. OD, ID and face examples each retain the 0.127 mm rough allowance on the land, remove it during finishing and leave the predicted square-corner residual. These are local geometric checks, not a general accuracy guarantee.

The six new [Debian 13 LinuxCNC 2.9.10 cases](evidence/debian13-rs274-2.9.10.json) include inch and metric output in all three orientations. Each has 94 moves with 12 arcs. The 94 ordinary fixtures total 7,040 planned movements, 408 arcs and 7,192 canonical movements. The maximum recorded callback bound is below 7.05e-11 mm. This measures agreement with the offline interpreter and says nothing about machine tracking error.

### Paired groove openings

Windows wheel `6245cb50716365d1e6827cefa11ce098e3af2cffa5dd0c33c1240f44145e89c0` passed 106 focused tests with three native skips and three additional desktop checks. The [paired groove cases](tests/test_paired_grooves.py) exercised separate OD, ID and face openings, reversed selection order, a protected 5 mm land, previously cleared stock, separate tools, spring passes and blocked access. Each matched the predicted area from 6 and 8 mm wide by 3 mm deep windows with two R1 blends and two .2 mm blade corners. The square floor retained about .01716815 mm². Selecting only the square opening hides profiled cleanup.

The Debian 13 guest ran both LinuxCNC 2.9.10 probes on all six new inch and metric fixtures. Each recorded 87 moves including eight arcs. The installed wheel regenerated all 88 ordinary inputs and matched the [recorded comparisons](evidence/debian13-rs274-2.9.10.json), including the unchanged prior 82. The total is 6,476 moves including 336 arcs. These use synthetic origins and zero offsets. No physical blade setup was tested.

### Live profile section

Windows wheel `78b3548f3c02387750792987297a7971e42bf199d10f244bd9e2b285de2d6b72` passed 75 focused desktop, geometry, transfer and machine-default tests. A repeat of the expanded [saved-job test](tests/test_desktop.py) checked 33 profiles across 16 jobs. Each matched kernel zone keys, rendered with the stock and IDs hidden and retained the authored job. The [journal editor](examples/profileedit.png) shows the selected land. Offscreen checks cover a crowded click, direct label selection, two accepted divisions, an invalid adjacent edge, cancellation, incomplete rows, stale zone invalidation and deferred operation review after a fillet. Real display scaling and operator acceptance remain open.

### Blank job through review

Windows wheel `0863a38ba091b6c9b0b29a38c1f5e3437fca9042966fafc3239b88dcbea3806` passed 93 focused tests across desktop, machine defaults, geometry, manual operations, transfers and catalog. The [desktop tests](tests/test_desktop.py) drove the editor forms with scripted dialog acceptance. Starting from an empty job, the [nine-row example](README.md#draw-a-journal-from-a-blank-job) resolved three zones and produced 33 movements with zero replay difference at kernel resolution. Four undo steps restored the previous job. Checks also covered 13 tool examples, operation starting choices, cancellation, protected references, removing unused items, unoccupied tool numbering and inserting before part-off. Offscreen inspection covered the navigator, blank table and operation chooser. Physical operator acceptance remains open.

### Editable designation and mounted view

Windows wheel `d1a3002e29280289571c3ed0c1afda2401b0b3ed7312b9b6f23d1d102c836805` passed 96 focused tests covering [designation recognition](tests/test_designations.py), desktop, machine defaults, buttons, catalogs, import and stock. Both unit systems retained the published dimensions for all nine entries. The [offscreen editor](examples/insert.png) accepted keyboard entry, editable overrides and direct selection of both straight productive edges. Tests checked persistence, unchanged mounting inputs and clearing the drawing for excessive length. Tool placement on the actual lathe remains unverified.

### Round insert and curved contact

Windows wheel `5d1ae467c80ea7603cb0aeb6d7328ca7527f6052e225878838a8261b3095ad12` passed 333 tests with three LinuxCNC-only skips. Five additional tests passed in the expanded 13-test button suite on the same installation. The wheel regenerated all 82 ordinary inputs and matched their stored LinuxCNC traces. The [button tests](tests/test_button.py) cover all 15 nonempty selections for OD and ID, unchanged physical envelopes, catalog exchange, signed definition comparison, a fully cleared repeat and a limited journal program. The [offscreen editor](examples/button.png) accepted mouse clicks on all quadrants. The 38-move journal with a .4 mm radius button and .5 mm depth of cut retained the default stock result with only the two negative-Z arcs productive. Disabling either of those arcs rejected the cut with the limiting edge identified.

Across 120 circular feeds the sum of productive patch areas agreed within 1e-7 mm² with the integral of positive normal velocity around the disk, twice the insert radius times travel. Overlap is counted per traversal. Additional tests exercised unequal corner spans for 35°, 55° and 80° inserts in both directions. An independent circle-intersection calculation classified 1,302 points by leading quadrant or no contact, including radii smaller than, equal to and larger than the insert. Every classification matched. These finite cases establish neither a global error bound nor physical reach of a particular holder.

### Shared profile edit checks

Windows wheel `8f9b87f8e06a39d4334bf5f9da623c9d1d39d0cfeab7940e22805d611424c60f` passed 72 focused geometry, desktop, transfer and manual tests. [Geometry cases](tests/test_geometry.py) split each of two selected journal lines and a .4 mm corner arc at 30 percent. Each before and after pair had zero symmetric area difference at kernel resolution, and each draft replay returned zero difference. The arc children remained circular. Additional tests split across the closing edge twice, reversed boundary order, changed surface role and rejected a moved finish endpoint or incompatible zone.

The [offscreen transaction](tests/test_desktop.py) merged two independently assigned zones, rejected a finish selection outside permission and canceled the second operation without committing the first. Accepting both selections and undoing restored the original job. See the [review dialog](examples/reselect.png). These fixtures cover authored edits only. They cannot establish edge ancestry after external file manipulation.

### Review identity and placed comments

Windows wheel `6aa6641616c8e4609fe40282399148b2a77ef73eaf2676ff7b84599e219fee3f` passed 167 focused tests. Regenerating the 106 ordinary fixtures matched the saved inputs byte for byte and reproduced the report from both sets of recorded LinuxCNC 2.9.10 traces. This comparison reused the recorded interpreter output. It did not run a controller.

After a report wording adjustment and clearing cached review data on revision changes, wheel `1edaa3b9bea122806ea4c1a6159377b5fb83a90095ccd5be196181016f895a27` passed 34 focused checks. The installed CLI generated and rechecked the journal with one assumed start and 33 movements. [Review tests](tests/test_review.py) reject misplaced blocks, edited terminal notes, invalid synchronization syntax, changed setup text, omitted catalog and stale revisions. The desktop export test regenerates the saved review even after replacing the displayed text. G83 and explicit output tests count only cycles that appear in the draft.

### Configured velocity comparison

Windows wheel `c32e5a1262eb98dc8ee4933b7d05a175bb35a65817ac441497aed6dd5ae7d722` passed 139 focused tests. [Rate checks](tests/test_rates.py) cover native units, missing values, spindle direction, axial lead, peak arc tangents, pullout and reversal. The installed `turning-machine` entry point read the [synthetic INI](examples/rate-review.ini). With those defaults applied to the saved twin-start fixture, `turning-review` identified move 23 at S200. X requested 7.2333333 mm/s against 6.35 and coordinated travel requested 12.81905 mm/s against 12.7. Z requested 10.583333 mm/s against 25.4. The review guard remained present. A comparison test verifies identical motion with and without limits. No actual machine data was used.

### Reusable machine defaults

Windows wheel `a3475b8184258c9b81082baeaddd067ff8ba09a5038b9d62e4eb5a84500c295b` passed 87 focused tests across machine defaults, desktop, transfers, import and manual operations. [Machine tests](tests/test_machine.py) check mm diameter exchange with an inch job, strict input, named setup output, deliberate clearing of positions, preservation of overrides and new-file writes. The [offscreen workflow](tests/test_desktop.py) includes startup arguments, opening a job while attached, accepting and declining defaults, template use, undo, failed replacement, project save protection, disconnect and clearing the target name. The installed command exposed both file options. No actual machine positions were supplied or qualified.

### Manual changes and park

Windows wheel `fb9de44b650a055a6b79a63ed3452adf4392570251009fc1a9a7b57e1baa8375` reproduced all 82 [recorded ordinary cases](evidence/debian13-rs274-2.9.10.json). The clean Windows installation passed 287 tests with three native LinuxCNC skips. An additional repeated-pair regression passed in the 11-test transfer suite on the same installation. The four additions ran in both Debian 13 LinuxCNC 2.9.10 probes. In each unit system the stationed bushing had 215 moves including six arcs and the center-work case had 33 moves. The latter includes explicit travel around the peck operation. The original 78 cases retained their traces. The four fixed tapping probes remain separate.

[Transfer checks](tests/test_transfers.py) cover both axis orders, blocked travel, stock on the opposite wall, repeated T1 to T2 changes within an early face finish operation, stale overrides, custom state and final park. A separate development run applied X diameter 70 Z20 and park X72 Z24 mm to 16 saved jobs. Replay retained nominal stock in all 16. This gives no material-removal credit for threading or tapping.

The native fixture substitutes positioning for assumed starts, uses zero offsets and has no physical M6. It cannot establish a safe tool change, an actual starting pose, clearance from fixtures or machine limits. Blank change positions imply no verified travel across that boundary.

## Tangent arcs and curved corner breaks

Windows wheel `06d4e3001a8990846eb648d35aad27d1267bab7e974e0b473b4b925934afd7f4` passed 126 focused checks, including the offscreen thumbnail selection, journal replay, curved trims and research contact suite. [Example selector](examples/tangency.png) shows the two distinct solutions. The separate journal case replaces a 0.4 mm setback chamfer with a single arc tangent to both sides. The resolved region matches a 0.4 mm corner round.

The new inch and metric journal fixtures each retained two arcs in 33 moves in the isolated Debian 13 LinuxCNC 2.9.10 probes. The installed wheel regenerated all 108 ordinary inputs byte for byte and reproduced [the report](evidence/debian13-rs274-2.9.10.json) from recorded standalone and geometry traces. The preceding 106 records were unchanged. These synthetic probes bypass the review stop in the fixture harness only. They do not exercise drives or determine machining accuracy.

## Division on circular edges and offset collapse

The [geometry suite](tests/test_geometry.py) splits an R2 disc at two interpolated arc vertices. A chord bounds a segment of area π − 2 mm². Reversing the divider preserved the zone and both directed finish segments. Selecting a neighboring arc outside the zone and merging away the selected segment required reselection.

A 3 × 1 mm rectangle inset 0.5 mm reproduced a zero-area face accepted by OCCT. The adapter rejects that result and over-trimming while retaining a 0.0001 mm strip at a 0.49995 mm inset. No minimum area filter was added. The development geometry and tangent suites passed 24 tests after the correction.

## Undercut reporting and individual section focus

The Windows installation of wheel `698fbdc0227e568296565906c3936dbe34d86726e7b47bb0fdbdf1fdf15f4a48` passed 106 focused checks. The [measurement tests](tests/test_remaining.py) compare an OD, ID and face groove against two triangles of 4 mm² each plus the R0.2 corner stock. Each residual measured 4.00858407 mm² and reached 2 mm beyond the opening. The [desktop test](tests/test_desktop.py) checks zoom and reset. Compare [both sections](examples/undercut.png) with [one flank](examples/flank.png). Paired windows and a wide blade leaving corner stock without overhang are separate cases.

Six new isolated LinuxCNC 2.9.10 cases cover those three narrow openings in both units. Each retained 47 movements including two arcs. The installed wheel reproduced all 114 ordinary inputs byte for byte and matched the [recorded results](evidence/debian13-rs274-2.9.10.json) from standalone and geometry traces, including all 108 previous records. This demonstrates the review of deliberately retained material. No side-reaching cut was added.

## Effective clearance and strict planner input

In the journal reproducer, a direct 2 mm radial clearance override changed the draft but the old result retained 1.27 mm. Regenerating that result's job changed the listing. The [domain regression](tests/test_domain.py) now saves and reloads the effective 2 mm job, compares listings byte for byte and rejects its replay evidence against the 1.27 mm original. It also checks that invalid in-memory fields cannot reach blank construction.

Windows wheel `027e942de572c0eed732b967df931f12d8ada19e709af3f0d5c912fc593c97d9` passed 479 tests. The three native interpreter and binding tests skipped on Windows. Five additional contact research tests passed against the development checkout. This run precedes the template browser update.

## Searchable template review

Windows wheel `ac895bc75477509a5a4608a9f9b638780d678a6c7703cd79554298b5b76abafe` passed 83 desktop, environment and domain tests. [Desktop checks](tests/test_desktop.py) open every one of the 29 examples, validate persistence and draw all 56 operations without planning. They cover name and tool matching, keyboard browsing, no match, cancel, use, machine defaults and undo. The [offscreen preview](examples/templates.png) shows the paired groove case. A separate 680 × 410 layout check showed the ID groove for the search “bushing groove”. Operator display review remains open.

## Template stock comparison

The desktop wheel `ac895bc7…` ran [29 templates in both units](evidence/template-boundaries.json) through persistence, independent planning and replay using `python -I research/boundaries.py --templates`. The 58 listings covered 4,638 movements and 1,474 stock checkpoints. Motion and checkpoint counts matched across all paired runs. The worst diameter bound was 1.390 × 10⁻⁷ mm rounded up, on the metric ID paired grooves. The largest path formatting bound was 7.049 × 10⁻¹¹ mm rounded up, on the inch OD profile groove.

All 16 previously saved example jobs matched an authored template. For those 32 listings, draft hashes, movements, checkpoint counts, stock and path bounds and stated limitations matched [the saved example report](evidence/stock-boundaries.json). Input digests can differ because file inputs hash original bytes and template inputs hash canonical serialization. These checks establish consistency on the listed examples. They do not independently certify the drawing, tool model, spindle synchronization or machine.

## Hosted offline checks

[GitHub Actions run 50519220463](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50519220463) completed successfully on 585e5f1. Each Debian desktop job ran the journal probe, full suite, lint and format checks. The headless job ran the environment probe and full suite with the desktop dependency omitted.

|Environment|Passed|Skipped|Excluded coverage|
|---|---:|---:|---|
|[Bookworm 3.11](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50519220463/job/155880566682)|481|3|Native LinuxCNC|
|[Trixie 3.13](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50519220463/job/155880566471)|481|3|Native LinuxCNC|
|[Headless 3.11](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50519220463/job/155880566671)|427|57|Desktop and native LinuxCNC|

These container and hosted-runner results cover offline behavior. Repeat the display and controller checks on the target PC before release.

## Selected annular finish

Windows wheel `e426e35f19375b3522949bc504fa6380f91b462413e66363af5590900a690824` passed 112 focused tests and the additional [desktop selection test](tests/test_desktop.py). The [picker](examples/face-scope.png) selected face and bore while leaving the floor unchecked. [Planner tests](tests/test_faced_bore.py) check all seven nonempty combinations of those three surfaces against mid-surface stock samples, plus contact ownership of the transition arc, separated strokes and replay. Early finishing covers Z, X and contour roughing, distinct tools, split edges, repeated finish and spring passes. An attempt through the untouched cap rejects with a witness. A prior roughing operation admits the same wall-only finish.

The [six new offline LinuxCNC 2.9.10 cases](evidence/debian13-rs274-2.9.10.json) exercise face plus floor without the bore (105 movements, one arc), joined face plus bore (101, two arcs) and the early sequence (104, two arcs) in each unit system. The installed build regenerated 120 ordinary inputs byte for byte and matched the recorded standalone and geometry traces. The previous 114 records were unchanged. This covers a complete annular target with a straight entrance wall and selected finishing spans. Compound entrances and machine access require separate verification.

## Early OD finish and common pass scheduling

[CI run 50520921822](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50520921822) on 0ff0912 passed 495 tests with three LinuxCNC skips per Debian desktop job. Headless Python passed 440 with 58 desktop and native skips. This is the preceding annular build.

Windows wheel `ff3d26996eec5fedc96cf3e8f3104b11aa9b37786f8733c09c53916b1cacf14` passed 108 focused planner tests. [Finish cases](tests/test_finish.py) exercise Z, X and contour roughing, separate tools, two disjoint spans, splitting a face, stock probes on both sides of a selection and a wall-only job with identical early and late motion. For two finish passes and one spring, both complete OD and ID faces had 0.0635 mm then zero then zero remaining programmed leave. The final repeat was retained and removed no material. The previous whole-face early schedule used a single cut regardless of those settings.

Ten new [LinuxCNC 2.9.10 cases](evidence/debian13-rs274-2.9.10.json) cover both unit systems. Adjacent and separated journal spans had 35 moves each with two and one arc respectively. The reverse taper had 115 moves and two arcs. Repeated outside and inside jobs had 54 and 134 moves respectively. The installed wheel reproduced all 130 ordinary inputs and reports against the recorded interpreter traces. All 120 earlier records were unchanged. These remain isolated interpreter checks.

## Editor checkbox visibility

Windows wheel `9e1a181a5b1ccc93ad1daf77942386794907603a4af4e354f2718c04c952a447` passed 57 desktop and environment checks. The [scope editor](examples/face-scope.png) shows contrasting indicators. [Desktop tests](tests/test_desktop.py) cover label clicks, keyboard toggles, disabled input, caption updates and the drawing selection. The offscreen check also showed a gold keyboard focus border and a muted disabled state. Check on the operator's monitor before acceptance.

## Compound ID entrances and tangent Z passes

[CI run 50521929573](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50521929573) on the preceding 2cdbb63 passed 503 tests with three native skips on each Debian desktop and 447 with 59 skips headless.

[Entrance checks](tests/test_bore_entry.py) compare round and chamfered bores with independent section areas, test early and joined finishing, isolate two blends and their intervening line, and reject concave or unauthorized transitions. With 0.25 mm radial DOC, zero leave and no cleanup or finish, pass 16 now reaches the tool center at Z−11.6 R8.6 on all three entrances. Previously the sharp example stopped at Z0. On that example the residual section fell from 2.967235 to 0.034336 mm², the expected R0.4 floor remnant.

The [template replay](evidence/template-boundaries.json) covers 30 examples in both units, 4,898 movements and 1,552 checkpoints. The largest diameter bound rounded up was 1.390 × 10⁻⁷ mm for metric ID paired grooves. The largest path bound rounded up was 7.049 × 10⁻¹¹ mm for the inch OD profile groove. Both units of all 16 [saved examples](evidence/stock-boundaries.json) reproduced their previous results. Threads and taps still use nominal stock.

Windows wheel `84e273318cd2388fadf8a20a13dd31950a7e40ff73fa74103defca4ee855fea6` generated 138 [interpreter cases](evidence/debian13-rs274-2.9.10.json). The isolated Debian 13 LinuxCNC 2.9.10 guest ran both probes on eight new and twelve changed cases. The other 118 inputs were byte identical and matched the retained traces. Totals were 11,596 planned moves including 542 arcs and 11,792 canonical movements. Maximum path bound rounded up was 7.391 × 10⁻¹¹ mm. In both units the early annular job dropped from 106 moves to 98 and the repeated inside job from 134 to 126 because a redundant cleanup disappeared. The ordinary annular Z case still has 102 moves but its last roughing level now reaches programmed Z−11.873 mm. These checks do not establish physical bar clearance or controller tracking.

The final Windows wheel `1fa1aafdbaf264f090f0a04c2fd9df4bbdc2403d47ea373d786f7c182ef51600` passed 114 focused tests, including desktop, geometry, bore entrances and roughing. [Desktop tests](tests/test_desktop.py) exercise [four closely spaced vertex labels](examples/bore-entrance.png), row selection and long identifiers shared with Finish extent. [Cleanup tests](tests/test_roughing.py) cover discarded over-band strokes and an interruption after a corrective level committed. Both stock and the controlled pose required after a custom block must be restored on rollback. The guest results above predate this rollback refactor and the last label changes.

## Setup sheet and operation order

[CI run 50523854699](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50523854699) on 78058bf passed 518 tests with three interpreter skips on each Debian desktop and 460 with 61 skips headless. The final 1fa1aafd Windows bore build also regenerated all 138 inputs against the archived traces and reproduced the complete [interpreter report](evidence/debian13-rs274-2.9.10.json).

The first setup sheet wheel (84581bfd) passed 108 focused tests. After adding declared work positions and replacement envelopes, Windows wheel `cf1efcb83a0fe3bbc258718e2ff70461d5e127f0ecff6eea203e1973584ef01b` passed 26 focused tests. Its installed turning-review command saved and independently regenerated a setup-only stepped bushing sheet without a listing. [Report tests](tests/test_review.py) distinguish blind, solid and through stock, verify actual tool order with a spare, exclude transfers from stroke counts, and exercise repeated tool sequences. [Desktop export](tests/test_desktop.py) compares the sheet with the full review using a live catalog advisory and stale display text. [Recovery tests](tests/test_manual.py) distinguish replacement stock from removal-only declarations. Handwritten tool calls still require manual inspection. Earlier reports can differ when checked with this build.

## Installed build identity

Windows Python 3.11.9 wheel `5ec96897ca83fbcc40ab55ec502724536ce51017eb81b406af645202ec18dde4` matched Get-FileHash and the installed application modules, metadata and command declarations. The checkout and wheel shared source digest `08749196ea556b0b46f0a1ab228d4fc42d116bfd67f8204250f5f278fe030912`. The isolated desktop probe reported Qt 6.12.1, two journal arcs and frames 1, 14 and 33 of 33. Pip reported no broken requirements. The installed run passed 29 focused tests and collected 527 cases. [Environment tests](tests/test_environment.py) exercise changed paths, stale files, edited commands and different versions. The CLI rejected a non-archive input. This verifies the application comparison and journal example only. The exact interpreter, native libraries and controller setup still need separate evidence for the target.

## Thread depth and tapping replay

[CI run 50524622401](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50524622401) on c96114a passed 521 tests with three native skips on each Debian desktop and 463 with 61 skips headless. That run predates the changes to wheel checks and synchronized replay.

Windows Python 3.11.9 wheel `6a87dd381e709cb872614445cfa29121fe2b85e187d1598b8020ff5e988a38fd` reported source digest `d4d8e39c7d135b541c09814359e77511d53ec4284f5ee238b01e894869c2fa75`, matched its installation, rendered the journal and passed 138 focused tests. Replay previously accepted a two-start first pass made 0.02 mm too shallow, with consistent adjacent moves and draft. It now rejects that example on line 11. [Thread regressions](tests/test_threads.py) cover one-end changes, spring passes, wrong RPM and insert, range ownership, and all six thread forms in both units. [Tap regressions](tests/test_tapping.py) include an internally consistent but short reversal and substituted hand, pitch and reserve.

In a separate installed check, generate bore_thread, tapered_thread and twin_start with one spring pass each. For both equal_depth values replay each result in both unit systems. Across 12 reviews and 112 drive strokes, the greatest radial depth error rounded up was 5.501 × 10⁻¹² mm and greatest axial-equivalent phase error was 1.215 × 10⁻¹⁰ mm. Both occurred on inch output of the bore example. These are draft discrepancies only. The guard, nominal stock policy and restrictions on physical synchronization remain unchanged.

## Face blade entry limits

[CI run 50525673317](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50525673317) on 0973655 passed 535 tests with three native skips on each Debian desktop and 477 with 61 skips headless. All three isolated wheel installations returned the same source digest as the d4d8e39c Windows build. Both Qt 6.12.1 desktop checks rendered frames 1, 14 and 33 of 33 on Python 3.11.18 Bookworm and 3.13.18 Trixie. This run predates face blade entry limits.

Windows wheel `dcc23dab54732cb7558da92d92edd74b8b72cf3908a5cba768b3c4fb3f59fbdd` passed 153 focused tests and the separate pilot widening regression. [Entry tests](tests/test_face_entry.py) measure the first rough cut at center Ø14.254 mm for Q2, Q3 and Q7. A fresh finishing blade first engages at Ø14. The two-opening case measures Ø38.254 and Ø12.254 in sequence. A second operation widening a pilot skips the air plunge and checks the entire first engaged side feed from Ø14 to Ø20. [The editor](examples/face-tool.png) shows the corresponding edge diameters. The [desktop test](tests/test_desktop.py) enters and clears inch limits and verifies metric storage.

All 30 template project digests matched the existing [template evidence](evidence/template-boundaries.json). Regenerating the four face-groove templates in each unit system with the limits absent reproduced all eight original draft digests. The optional limits do not model the physical shank.

## Rest facing and OD roughing

On Windows 3.11.9 the planner changes passed 109 focused checks before the final report caption edit. The rebuilt wheel (SHA-256 41abea0a6ead3e0e06f300a897744b11882300b06e1ba4aabb550b277113ff48, source 75143b902130abd8dc247028467c07c2a17d65b3237a2ec206774c5ad16f63c0) passed 24 focused checks including the terminal blend, rest facing, review, environment and desktop export. Ruff checks and formatting passed.

With 0.20 mm left on the face and 0.05 mm requested, a 0.12 mm DOC produced Z 0.08 then 0.05 on OD and ID. Eight levels gave 0.01875 mm each. The OD radial example from 3.81 to 3.175 mm produced 3.56, 3.31 and 3.175 at 0.25 mm DOC. An X plunge schedule now includes the 0.127 mm face stock when spacing stations. Terminal shoulders follow the contiguous wall to the supported tangency, including the R1.15 blend.

The 60 template runs across both units covered 4,908 moves and 1,552 stock checkpoints. Maximum diameter discrepancy bound was below 1.40e-7 mm. Only Reverse taper changed draft motion, from 113 to 118 moves in each unit. All 32 saved example results were identical across 2,190 moves and 686 checkpoints.

Debian 13 LinuxCNC 2.9.10 offline replay matched all 150 cases. Both probes reran for 12 additions and four changed drafts (cone_reverse and timing_taper in both units). The other 134 fixtures reused byte-identical input traces. Eight of those comparison records changed only in floating-point path bounds. Across 13,360 planned movements including 570 arcs and 13,568 canonical movements the maximum path bound was below 7.40e-11 mm. This measures agreement with the synthetic interpreter fixture only. Machine qualification remains open.

## Inspect earlier operations after rejection

Windows Python 3.11.9 installed wheel 3463b11597f89a92f68feaba6d58dda0646036b71ea121be6223a9d4c066245b (source c88fba1d2f681e458b72a86ce8685f35a0bbde04a4b6a87d7e3a0a3c69a908dc) passed 77 desktop, transfer and environment checks. The desktop regression switches between a rejected land and the prior cap, checks the original witness on return, verifies disabled playback and export, and clears the views on undo. Injected late failures after committed motion in operations two and three retained only earlier snapshots, with stock and residual compared to the complete run. A bad change station in the earlier set suppressed those views without replacing the original rejection. No additional posting or execution path was introduced.

## Earlier contours and wall review

Installed Windows 3.11.9 wheel 5a5c0535dc4dcda613c31f597bd995b83a6e8aaebb9278be05d258effd0d6355 (source 52b39284e433034e815c7226ab898a08729c2645603ba3381ae5ddf8e98ce253) passed 76 overlap, desktop, residual and environment checks. In opposite cutting orders two overlapping ID and OD reliefs each changed one section into two. The affected OD floor measured 3 mm. In reverse order the earlier ID floor between R0.2 corners measured 2.6 mm. Circular hole support retained arc length. Isolated tangency gave no span. A pause preserved comparison while a stock declaration reset it. The desktop test switched from ID groove to parting without retaining the earlier annotation.

A separate Windows checkout traversal in default template units completed 30 jobs with 57 operations. 19 operations changed tracked contours, none triggered a face count change or unavailable comparison. The largest observed comparison time in this one traversal was 0.090 s. No target speed or minimum wall claim follows from this observation.

## Hosted verification of overlap and partial inspection

[Run 50529024405](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50529024405) for 10ecefc passed installed-wheel checks on Debian 12 Python 3.11.18 and Debian 13 Python 3.13.18 with Qt 6.12.1. Each passed 563 checks with three native interpreter skips. Headless passed 503 with 63 skips including the desktop checks. The source digest matched the Windows overlap build on all three hosts. The older Bookworm run on 9202286 was superseded during pytest and supplies no pass result.

## Rest boring with circular inserts

Windows Python 3.11.9 installed wheel e6e17cd1d9666a32237cc2949f67cbad88240b0234fa6e03522ad4dbef6d435c (source 2c935cd99945093db200d50c8d886ed0bd5a1461cc5e249c58c6ee5a225a1015) passed 33 targeted checks, three LinuxCNC skips and a separate analytic rounded entrance regression. A repeated R0.4 button left the same corner area, retained the finish stroke and avoided a redundant tool change. An R0.2 replacement reached the corner with a one-level request in both directions. Section areas matched (1 − π/4) times radius squared. Injected dilation failure attempted the ordinary validated Z stroke and reported no geometric skip. On an R1 entrance at Z0 with 0.127 mm allowance the last radial station is 10 − sqrt(1.127² − 1) mm after twelve 0.35 mm cuts. All 60 template and 32 saved example boundary records matched the archived results, including 2,238 stock checkpoints.

Debian 13 LinuxCNC 2.9.10 compared 156 offline programs. Both guest probes ran on six new button examples and the two changed entrance_round inputs. 148 byte-identical inputs reused previous probes. Two comparisons for annulus_x changed only in floating-point bounds. Across 14,208 planned moves including 602 arcs and 14,426 canonical moves the maximum comparison bound was under 7.40e-11 mm. No machine configuration was connected.

## Rest plunges in previously cut recesses

Windows 3.11.9 wheel afecbfb08b3456a32dd6da56b997cbc59aa471219e9201e441b7e05f7397dc3b (source ed6aaf6af60765c076fa61608f565a90e4329df0b907e6c79c7657e788966ff7) passed 45 recess, rest and environment checks plus one separate button reach regression. Formerly an X repeat failed with no accessible plunge on both OD and ID pockets when only four tool-radius corners were left. Each same-radius test now keeps the single requested finish without calling the unused rough tool. R0.2 cuts reduce the four R0.4 corners from 0.1373451754 to 0.0343362939 mm² total in section. Each program passed draft replay. The shortcut requires previous removal in the selected roughing mask. On the OD fixture R0.401 and R0.4 were excluded, while R0.399, R0.3995 and R0.3999 all remained eligible for ordinary validation. This last test checks reach classification only. The 156 native results above predate this recess-specific extension.

## Hosted verification of rest boring and recesses

[Run 50530313862](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50530313862) on 4a18591 passed 574 desktop checks on each of Python 3.11.18 Bookworm and Python 3.13.18 Trixie with three native interpreter skips. Headless passed 514 with 63 skips. All three source identities matched the corresponding Windows recess wheel.

## Windows Python migration probes

The normal Windows 3.13.18 desktop wheel f068ad438bf613bf2dc70bcbd7a452b241de28b312c63fba0532bfade3f2cf0f and a temporary 3.14.11 trial wheel f6906af834daacb8cc8a4b035789345c83b224138f85d7d004569853388cda72 had identical module digest dfc5651755d7144e413fc8453c30ea51e5cbb4109b78fda53d5a132f5ddc61ff. The temporary project copy widened only the upper Python bound. Dependency checks passed on both with OCCT bindings 8.0.1.1.0 and PySide6 Essentials 6.12.1. Each produced the same journal draft, 33 movements, two arcs, three sampled playback frames and zero replay area difference. The 3.14 trial passed 68 selected desktop, environment and recess checks. A separate user-local install of the 3.13 wheel opened a responsive offline Journal window. No changes to system Python, controller settings or the supported version range.

Keep Python 3.13 on Debian 13 as the primary deployment target with Python 3.11 as the earlier Debian fallback. Before widening support to 3.14, add a full Debian desktop CI job, run the source and installed-wheel comparisons and check the native integration boundary separately. The Windows trial alone cannot establish the controller binding ABI.

## Overhanging rear walls

Windows Python 3.13.18 installed preview passed 34 environment, recess and native-comparator checks with three interpreter skips, plus a separate forced full-retrace test. With the rear rim moved to Z−19 and the floor retained at Z−22, five Z levels in each of the OD and ID examples needed a return along the cut. All ten used zero-removal feed motion to Z−18.219 before the radial withdrawal. Neither part of these exits removed material. The expected station uses 0.4 mm button radius, 0.127 mm rough allowance and 0.254 mm cushion. Both finished jobs preserved the protected section. An injected rejection of both alternate exits retained the original withdrawal diagnostic and left all three attempts at the same unmodified initial state.

Debian 13 LinuxCNC 2.9.10 offline comparisons matched all 168 cases. Twelve additions covered both units and both sides for the sloping rear wall and two button sizes on repeated recesses. Both guest probes ran on the additions, with saved traces for 156 byte-identical programs. The 15,464 planned moves contained 674 arcs. The comparison covered 15,698 canonical moves with maximum path bound below 7.40e-11 mm. The result covers synthetic interpreter data only.

## Sloped and circular pocket entrances

Windows 3.13.18 installed wheel a1102cf44391fce8ef4fe2d1a5071fdb641a42a863cb4abf9fe390f7cbe94e52 passed 18 selected checks. Twelve combinations used an OD or ID recess, a 1.5 by 3 mm taper or R3 tangent front wall, and Z, X or contour roughing. Each preserved material outside the selected zone, matched the independently calculated three square corners plus any tapered corner remnant, and passed draft replay. The R3 feature persisted as a circular boundary. Selecting the reverse side did not identify a matching front wall. A divided journal with a shared front vertex retained its previous behavior. These are draft and geometry checks, separate from the 168-case interpreter run.

## Axial review

Windows Python 3.13.18 installed wheel 3f0595de2af480f8bb231d369e0fd17cd10961161431e60fae2ddf4099849bf3 passed 95 desktop, axial depth, cycle, report and environment checks. Both units, flat and pointed tools, explicit and G83 first depths, changes between stages, and point-only versus full-diameter rear breakthrough are covered. With an existing Ø9.5 pilot to Z−11, three of five explicit feeds removed stock and a repeat removed none. Inspect switched from pilot to spot to flat reamer and cleared annotations on reset. The new views read generated history only.

## Cooperative cancellation

Windows Python 3.13.18 installed wheel 85ff5c3b96ff3f2c487bdf87d495c2ba60de45d8b7100fbb8a6938c5e19fd60d passed 85 checks covering desktop, environment, cancellation, review and axial depth. A deterministic worker barrier held the first Boolean before execution. Direct cancellation, edit followed by undo, close and declined unsaved-close each stopped the worker before that call completed. No partial result, export or diagnostic survived. The next generate succeeded. Separate tests interrupted posting and replay, verified that a different thread continued and checked that a fresh replay still matched. No wall-time guarantee applies to a single running native call.

## Hosted verification of pocket entrances and rear exits

[Run 50531643411](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50531643411) on 2a0db94 passed 591 checks with three native skips on both Debian 12 Python 3.11.18 and Debian 13 Python 3.13.18. Headless passed 531 with 63 skips. All three Linux environments matched Windows module digest 6f65afb0bf4d091ba236e3eb4a45822857013781b13f0bfa67059df0456231d6.

## Save destination and recovery

Windows Python 3.13.18 installed wheel 27656ceff1a76c9262415fda9694acb1350805eb12a16d720a6733688094609f passed 98 desktop, environment, catalog, geometry and review checks. Ctrl+S action tests covered first save, editing and saving a generated project, switching to a template, undo and redo across the switch, Save as followed by redo, external replacement and relocation of a command-line project, and recovery to a separate copy. The loaded UTF-8 BOM file was fingerprinted using its original bytes. Tested conflicts left no temporary project file.

## Installed template comparison and target record

On Windows 11, Python 3.13.18 wheel 56885a7b4aad16ed128720e19afefa8f1b74c8ac139b0fdc218606dae3a3e5b3 matched all 60 archived cases with 4,908 moves, 1,552 stock checkpoints, maximum path bound 7.049e-11 mm and maximum diameter bound 1.390e-7 mm rounded upward. The eight nominal stock thread and tap rows retained their limitations. Twelve focused environment, template and desktop checks passed. A synthetic inch INI check included its source digest, converted rate and supplied version. A changed draft, a missing row and an added row were individually identified with nonzero status. Duplicate keys and excessive bounds were rejected.

The isolated Debian 13 guest running Python 3.13.5 read the same installed modules and all 30 input digests without importing Qt first. Its separate Qt probe wrote and reread a new JSON record with the same journal digest, zero replay area difference and three sampled frames. The minimal guest lacked distribution metadata and a UTF-8 locale. Qt reported locale and offscreen sizing warnings. No real machine configuration, display or controller behavior was verified.

## Playback source review

[Run 50532676059](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50532676059) on 3c5c99f passed 608 tests on each Debian desktop runtime with three native skips and 540 headless with 71 skips. This predates the playback source changes.

Windows 11 Python 3.13.18 installed wheel baccdb93c1ada968b06345adeb004c5983abc5c85c46806fc1dc23f7e0e41f33 passed 86 desktop, environment, G83 and review checks. Playback displays the one-based draft line under Section and highlights the same block in Draft listing. Tests covered an arc, G83 child moves, both directions of nominal tapping and invalidation. Reviewed a 1090 × 660 Windows render. This is a reference into the inert draft only. It does not predict controller line numbers.

## Usable thread limits

Windows Python 3.13.18 wheel 9af07df1ca1bdf2ce60978b0d0b6e24f2e18b36433e3464d2145d8026fff281a passed 60 thread, review, editor and environment checks. For the OD taper example a 1 inch usable span adds .0625 inch to each diameter. An opposite ID taper from Z2 to Z-14 mm removes 1 mm from each diameter. The calculator also recovered the end diameters from a pitch measurement between limits. These values describe the requested form, independent of insert fit and synchronization.

## Transfer rejection review

Windows 11 Python 3.13.18 wheel c2695e39c03606c62c2aedbca1ed08c7c1623c314a5473cd2d4b67caf21f445a passed 143 desktop, transfer, environment, review and threading checks. In the three-operation center-work job, blocked outbound travel retained the spot snapshot. An inaccessible incoming reamer retained spot and pilot. A rejected park retained all three. The test checked the translated off-center tool drawing at the rejected segment start and confirmed the absence of playback and export. The collision check still uses the conservative cylindrical transfer envelope.

## Debian template comparison and generation progress

[Run 50533561003](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50533561003) on e2261ba passed 613 tests and skipped three native checks on each desktop runtime. The headless suite passed 545 and skipped 71. The Debian 13 Python 3.13.18 installed wheel 759304ec6c7893dac470215aabe0d1d4aff9e7853d52ea97464c29a2728b15e9 matched all 60 Windows baseline cases with 4,908 moves and 1,552 stock checkpoints. Maximum path and X diameter bounds were 7.049e-11 and 1.390e-7 mm rounded up. Eight nominal thread and tap cases retained their limitations. The machine was not involved.

Windows Python 3.13.18 wheel 77cbaee8cfd470d535e82fcf88bb6c1279effa7e34f5ab19db07c9909e4515c1 passed 116 checks including progress by operation and replay stroke, cancellation with queued messages, transfer rejection and stock accuracy. A 10,000-stroke progress test issued 101 updates. Counts reflect work units and do not predict duration.

## Compact desktop and source display cost

On Windows 11 Python 3.13.18, wheel ad1839b479e0f24c6b582eda7295c9ae1378b829baf017f23e17327ad627a6d4 passed seven focused checks. A hidden Windows window at 1024 × 630 kept Save, Generate and Report visible. The last action may move to the toolbar overflow menu. The offscreen playback script sampled 240 positions for each of six jobs. No update exceeded 24 ms. The 95th percentiles ranged from 5.77 to 6.50 ms. All 526 midpoint placements matched. The moving and paused display masks still differed at 71 of 155,648 sampled points. These are display measures only.

## Drawing partial arcs

[Windows 3.13.18 playback results](evidence/playback-313.json) cover the same six jobs after replacing Qt arcTo in the drawing layer with endpoint-anchored tangent cubics spanning at most 15°. Neither machining curves nor stock calculations use the drawing. The installed desktop wheel passed 89 checks including clockwise, short and long arcs at 500 mm radius.

The 1,440 timed updates stayed below 24 ms. Each tool midpoint matched. Moving versus paused Qt containment differed at 33 of 155,648 samples. Open CASCADE measured 21 at or within 1e-7 mm of an edge and the farthest at 0.000256 mm or less. These distances apply only to the sampled points. The 32 × 32 grid follows the rendered bounding box, so a change to arc rendering can move the grid. A separate experiment holding the previous sampling grid fixed found 20 mismatches versus the prior 71.

## Help and selection

[Run 50534878653](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50534878653) on 0fdb139 passed 622 checks with three native skips on each Debian desktop runtime. The headless job passed 549 with 76 skips. This run predates the arc drawing change and guide.

Windows Python 3.13.18 installed wheel e106cda6936310e292f2cd9f428bdef9c45c62fbe9761754d900e34e95faf69e passed 91 desktop, environment and review checks. Context help covered 57 operations across all 30 templates. A keyboard test opened help on a twin start, searched without opening the operation editor, recovered from an unsuccessful search and switched to mounted tool help without generating a plan.

## Indexed entry and spindle hand

[Twenty synthetic G33 cases](evidence/debian13-g33.json) ran in the isolated Debian 13 guest. Standalone rs274 and the gcode geometry callback processed each case in separate temporary directories. Both tools returned success for all cases. The callback environment warned about updating the missing variable file in a fresh directory. No user programs or machine data were provided. Checked the interpreter executable, librs274 and Python binding in the guest image against the 2.9.10 target package above.

The [experiment](BUILD.md#indexed-entry-experiment) included both units and both spindle directions. The largest ideal axial registration error calculated from formatted K and geometry was below 2.28e-11 mm. This is arithmetic on interpreted endpoints. The guest supplied no spindle angle measurements. Reassigning an index, substituting axial lead for the taper drive word and introducing an extra turn into pullout all failed the comparison even with matching canonical words. The guest exercised fixed inputs only. No G33 conversion is available in the application.

Windows Python 3.13.18 installed wheel c3c676bc833c9621558e1b09599678239115bade9066a3ec35ccf6338542f307 passed 106 focused tests with one native skip. A separate Windows check passed 30 native-comparator and thread checks with four interpreter skips. The draft now agrees with the assumed direction in the speed advisory. All 32 saved-project results matched prior evidence except the two bore_thread draft digests. Reverting exactly six S180 M4 lines to S180 M3 reproduced each previous digest.

The installed 60-case template audit also matched every prior value except the two Metric ID thread draft hashes. Both references now reflect the hand correction. All 4,908 movements and 1,552 stock checkpoints were retained.

[Run 50535768975](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50535768975) on 69a2d4d, before these spindle changes, verified the help and arc display updates. Both Debian desktop jobs passed 629 with three native skips. Headless passed 549 with 83 skips.

## Operator view and local failure records

[Run 50538660853](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50538660853) on 32c3d43 passed 638 tests with four skips on each Debian desktop and 555 with 87 skips headless. Windows 3.13.18 passed 87 desktop and environment tests. The installed shortcut environment followed 41 journal slider positions. The midpoint probe sampled 53 journal, internal relief and profile groove cuts. The largest distance from a differing display sample to the kernel boundary was 0.000256 mm rounded up. This sampled comparison cannot certify the whole preview. The manual spindle chooser now exposes 29 templates with 54 operations. The tapping example remains only in offline regression data and previously saved jobs.

Windows 3.13.18 wheel 44f177cb5eeda55b4e689970131a3d9e7c4e68870bea00022dd704980400b9e6 passed 114 tests across environment, reproduction, replay, manual operations and desktop. A fresh CLI process reproduced a saved partial face finish followed by a land cut outside its permission. The reduced case retained two of three operations, including the prior stock change, and identified T1 at the first Z level. A second process checked the exact saved failure. Replay rejection and boundary mismatch tests inject faults. These exercise reporting only. No controller was involved.

## CCGT insert suggestions

Windows 3.13.18 installed wheel ed71cc7deb4cce14458ece9a647343cfba3f90a7e258523fd7f340cea5d410ea passed 131 tests across designation, desktop, environment, manual operation, replay and failure reproduction. A separate desktop install loaded all five CCGT entries from the picker in each unit system. The 060204 fixture rejected the previous 6 mm lengths. Entering measured 5 mm sides restored the mounted preview. The tests also override nose radius and retain Q and mounting angle. The lengths used here are test inputs only.

## Verified operation reuse

Windows Python 3.13.18 wheel 792a016778708be73586c21769a958d303859a47ca66c5a00cfb76c18cd9f218 passed 139 focused tests on environment, desktop, saved failures, transfers, manual operations, replay and reuse. Two more tests against the same installed wheel checked changed face permission and reordered stops. The first rejected land cut retained the same anchor, incoming material and conflict after an earlier partial face. A simulated replay failure and an edit followed by undo and redo during generation could not publish new cached motion.

[Manual changes](evidence/resume-313.json) compared complete regeneration against reusing ten of eleven operations after the final kerf changed from 650 to 660 RPM. All 215 paths, the line map, the new listing, setup and replay evidence matched. The maximum two-sided physical bound across 487 nonempty input, output or removal sections was below 2.14e-14 mm. One run measured 5.33 seconds fresh and 2.57 seconds with reuse including replay. This compares two planning paths on one host, without measuring controller execution or establishing a timing guarantee.

[Run 50539717024](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50539717024) on 059a20e, before prefix reuse, passed both Debian desktop jobs with 651 tests and four skips each. Headless passed 565 with 90 skips. The Debian 13 installed template comparison passed. The operator illustrations in README were refreshed from the Windows wheel used for the prefix comparison, including the X-down view, stage controls and Edit tab.

### Operator coordinates, camera and counted corrections

The Windows 3.13.18 wheel with source ac3dfd83 passed 27 focused checks for profiles, angular choices, bounds and roughing defaults. The preceding build passed 142 checks before a thumbnail resizing fix. [Endpoint tests](tests/test_bounded.py) cover both sweep directions, unequal extents, shallow arcs, adjacent breaks and invalid geometry. [Editor tests](tests/test_desktop.py) cover explicit closure repair, editing the theoretical point, saving and reopening a division attached to a trimmed endpoint, and restoring a sharp corner. Existing explicit vertices are left alone.

Source 00615d71 passed 148 desktop, bounds, recess and review tests. The final Windows preview wheel 9757435d85c1b114e86e355bfb01ed1d513ae0735d39f2b1d4d616f665f14c5d with source f832ea5b passed 19 focused tests including both CCGT popup workflows after the title and designation hint changes. The native Qt viewport moved by the requested 90 pixels left and 50 down from Fit and on six consecutive drags at 8 percent of fitted scale. The axis checks cover both grid states. Operator readability still needs confirmation.

On the installed f832ea5b preview the OD recess example with contour strategy and five requested roughing levels produced 139 moves. The status bar and Setup agreed on six additional corrective strokes. Those are individual strokes across the openings, not six additional global levels. Setup reported the X diameter and Z range for each extra removal. This exercise used offline replay only.

### Draft wires and near-axis arcs

The Windows Python 3.13.18 wheel cc502284d2fb887042050527f4479659166e330eea9e268b6864b0ad535640bc passed 159 checks across desktop, geometry, stock, engagement, accuracy, bounded arcs and tangency. The native preview reproduced closure, undo and redo of a five-point wire and chamfer size 0.12499 in on an edge with 0.125 in available. Two more cases against that wheel covered a concave L with and without a division. Both ten-millimeter edges allow only 1.9999 mm at the proposed corner before the chamfer meets a third edge. Max tests the adjacent limit first and brackets a feasible smaller size if needed. This does not prove a global optimum for disconnected size intervals. Open wires defer region and division checks until closure.

[Stock checks](tests/test_stock.py) exercise a 0.4 mm radius disk on two reversed, reflected near-axis paths. The old parent-circle minimum rejected both despite the actual center remaining at radius 0.12 mm or above. Independent probes check both sides of the calculated outside arc at four Z stations. The negative control reaches radius −0.33849 mm between two endpoints at positive radius 0.15 mm and still rejects the 0.01 mm² opposite-wall witness. This verifies the traveled-arc test on synthetic geometry only.

[The previous run](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50543433310) passed both Debian desktop jobs. The headless checkout could not connect to GitHub before testing.

### Entrances across the stock face

[Stock entrance tests](tests/test_stock_entrance.py) cover ID and OD with a 1 mm chamfer or radius on a theoretical corner at Z0, Z+0.35 or Z+1.5 relative to a Z0 blank. The break begins at the face, crosses it or lies entirely in air. Independent radial probes on both sides of the expected contour check the entrance and wall. Each case checks the residual against the area left by a round nose in the rear corner. Where the break cuts material, the finish retains circular motion at the expected center. Two additional ID cases cover X roughing through a clipped entrance. An explicit facing request still requires an authored face and cannot silently turn into a bore alone.

Windows Python 3.13.18 wheel d54c5dc5e49d30e2118b293c1de506a1b6c74cb8cd855c920f5aea3cc4789938 passed 192 desktop, profile, face, finish and entrance tests plus the two additional X roughing cases. These are offline checks for a single front-accessible entrance followed by an axial land. Multi-opening contours and arbitrary undercuts are outside this evidence.

### Stock contact along profile finish edges

Windows Python 3.13.18 wheel a4a228f9be5b76c8d4b9a4925c2c4e298fae2baa611363e23d65f37170d75c90 passed 121 desktop, residual, overlap and review cases plus an additional divided journal contact test. [Measurements](tests/test_remaining.py) use actual residual section boundaries at the operation end. A 0.254 mm corner on the journal leaves 0.546 mm contact on each adjoining edge with the 0.8 mm nose. Chamfer and radius contacts match 0.254 times √2 and π/2 respectively. A point at a divider adds no length. Rough-only operations omit these finish measurements. A failed boundary query reports measurement unavailable. The same installed wheel generated all 12 bundled templates with a profile finish. Inspection and setup measurements agreed on 60 edge contacts across 37 remaining sections. This comparison checks reporting consistency. The synthetic corner tests check lengths independently. This is inspection evidence only, without a change to the motion or material model.

### Playback and fixed-point word display

Windows Python 3.13.18 wheel 48d92a9944bd88789e20e5aff605e0ce1003864c3548dc8d8f0bdc2e267a9792 passed 203 review, cycle, thread, transfer, desktop, playback, import and replay tests. The display and generated draft share fixed-point formatting without redundant fractional zeros. Path values still round at twelve decimal places and sync phase at nine. [Replay tests](tests/test_replay.py) cover signed zero, small and whole numbers, and both units. [Desktop tests](tests/test_desktop.py) exercise source endpoints, one-line peck cycles, pause, manual focus and clearing the result. The visible estimate uses the nominal feed, RPM, lead and assumed rapid clock in [playback](src/turning/playback.py).

### Same-tool bore links

Windows Python 3.13.18 wheel 508556f2d4f6caa0fe633faa10eb39f60293d2305ab2e4020da57924ad12ec55 passed 108 profile, transfer, trial, prefix and face checks in the first run. The manual changes fixture still expected 215 moves. After checking the seven deleted returns and five preserved changes, the revised 208-move check passed individually. An additional seven-pass X counterbore test verified shared radial clearance, full axial returns and replay. See [entry](tests/test_stock_entrance.py), [transfer](tests/test_transfers.py) and [X pass](tests/test_longitudinal.py) tests.

For all seven bundled templates containing ID profiling, a separate comparison disabled the link change and checked feed geometry, tools, cutting settings and final section. Face and bore fell from 102 to 87 moves, blended entrance from 130 to 111, stepped bushing from 191 to 184, manual changes from 215 to 208 and bushing section from 118 to 111. The two ID recess templates stayed at 93 and 90. All seven retained identical feed records by path, label and settings and zero symmetric section difference. The largest reported replay boundary bound was below 2e-12 mm. Same-operation radial rapids only. No inferred clearance at another Z, across a tool change or inside a bore.

The full Debian desktop checks on cab39f1 caught a test that searched for a trailing decimal point on integer words. The annotation tampering test now replaces whole compact words including a space delimiter. All 29 tapping tests plus the X counterbore case passed on Windows after this correction. Tapping remains outside the manual spindle desktop choices.

### Operator comments, feed carry and ID station travel

Windows Python 3.13.18 wheel 3fd7face70af4379889a8200aba1de877cd60162fd24be86a7bdb2f9c82a3d40 passed 242 installed-package tests. [Bore travel checks](tests/test_stock_entrance.py) vary the station and park independently. The specified end uses an axis-ordered transfer checked against actual stock and the mounted tool. The unspecified end retains its entry or return. Both transfers on the ID tool bring the manual changes example to 206 moves with the same five changes. A second probe stepped through all motion lines on the installed Windows desktop and checked the initial and terminal work positions, the two feed values and zero section difference.

The [replay references](evidence/template-boundaries.json) and [saved examples](evidence/stock-boundaries.json) were regenerated with wheel 95884c2ed94e0d8c12b70d3220cb178b56a717b3b0cb2e68a694497434574ebe before the final change to reject missing stroke ownership with an explicit diagnostic. Compared to bdd4ec1 the template set changed from 4,798 to 4,794 moves across both units. Only the manual changes pair changed count. Relative to the earlier repository references, the 60 template runs and 32 saved runs changed all draft hashes but no project digest, stock checkpoint count, limitation, diameter or path bound. The saved jobs total 2,162 movements and 686 checkpoints. The templates total 1,552 checkpoints. Earlier totals elsewhere in this log refer to their named builds.

The ordinary feed word is modal. The decoder rejects an unset feed, reestablishes the requirement after changes, synchronized motion and custom events, and checks movement comments and operation ranges. [Peck checks](tests/test_g83.py) include adjacent canned cycles with a shared rate. The guarded review draft remains offline only.

### Independent interpreter replay after the post and station changes

[Offline gates for 7fa6901](https://github.com/jacob-cnc/Turning-CAM/actions/runs/50549287027) passed 720 checks on each Debian desktop installation (4 skipped each) and 618 headless checks (106 skipped). The Debian 13 installed source digest matched the Windows preview, 5366504df5dceb4908e2b63cf60223eb01c213c97043caa2831cf2a58ba42dcb. All 60 template comparisons agreed with the updated reference including project hashes, draft hashes, counts and limitations. The observed maximum diameter bound was below 1.39e-7 mm.

All 168 [fixed interpreter inputs](evidence/debian13-rs274-2.9.10.json) changed. Both offline guest probes ran again in four batches of 42, using the fixed test fixtures and no operator files. Standalone rs274 checked tool, spindle, effective feed and motion sequence. The separate geometry probe compared full paths. All cases passed with 14,498 planned moves, 14,732 canonical movements, all 674 arcs retained and maximum path bound below 7.40e-11 mm. Each case kept its arc count and the canonical and planned counts decreased by matching amounts. This evidence covers only synthetic review motions, without machine offsets, real spindle tracking, or physical setup qualification.

### Project column, timing and workspace tabs

Windows Python 3.13.18 wheel 8f8cbf7bbfaa93b8aa311c7dee1c35d90416971f2125fdf9b326139b397d4e42 passed 114 playback, report and desktop checks. After reordering workspace tabs, wheel f43d54cbf6e72f06479ec5ef97e197045404fd1155d0d886ec6e10ce3ca494fd passed eight targeted checks. A hidden Windows Qt window repeated Play, resize, F11 and pause at five widths from 1050 to 1250 pixels with the code pane shown. A 340 pixel project column returned at 340 each time. Dragging to the left limit stopped at 239 on this display. The automated test also forces a zero-width pane and recovers it with Focus.

Setup now uses the same timeline as playback. The estimated total includes modeled travel to tool stations and park once, with operation durations excluding those transfers. The estimate excludes operator waits and unmodeled motion.

### Toolpaths, narrow project column and draft comments

Windows Python 3.13 wheel 3fed77c6127d52a1411c921bbb0a5f274ae1ab69a94dc918f6a26c3c4366b43d passed 191 focused checks and five audit tests. A hidden Windows Qt window accepted a mouse drag from 272 to 12 pixels, kept a 9 pixel divider across Focus, and expanded to 352 with all buttons restored. Check NGC displayed both source lines for a literal G95 feed after M5. This offline advisory reads no live signals.

The first comment names INCH or METRIC. The decoder rejects a mismatch with G20 or G21. The second line remains M2. Across the 32 example and 60 template cases, only the listing hashes changed. All input hashes, motion counts, checkpoint counts, error bounds and limitations matched the previous records.

The offline Debian 13 LinuxCNC 2.9.10 run reproduced all 168 synthetic cases with 14,498 moves and 674 arcs. The interpreter echoes the new comments, changing the trace hashes. The 24,734 numbered non-comment records matched the previous run, as did every recorded path bound. This checks offline interpretation only.

The subsequent Windows desktop build 8f2602d6 changes project row painting only. All four groups accepted selection at the left margin and retained working disclosure arrows. Four focused UI tests passed, including the narrow column and playback recovery checks.

### Independent compound-cut checks

Five tests in tests/test_compound_stock.py compare a button cut to the analytic swept tube area at partial and full progress in both directions, check repeated removal, and compare inside and outside insert sweeps to a separate point classifier. The classifier uses a convex core separating plane with a continuous interval error bound. It probes a grid and points 0.0004 mm to either side of returned edges. The blended bore example checks half and full progress on engaged arcs. These are sampled witnesses, not a global proof. All five passed from the Windows Python 3.13 wheel.

### Front-accessible contour roughing

Windows Python 3.13 wheel bbe3bec8647356624ca521528ccc58fcdc5ce6889a9ed6480cf0dfda15e1b904 passed 105 focused tests. The synthetic ID and OD crossing cases use a 0.32 mm cushion. They compare pre-finish stock with and without front trimming and check for rapid contact. Combined face cases check the axial approach from the remaining face and skip a cleared radial traverse. Stock checks still reject an obstructed bar.

Regenerated 170 fixed native inputs. Carried forward 166 records with identical interpreter input hashes and motion counts. Rechecked annulus_contour and journal_contour in both units using standalone LinuxCNC 2.9.10 and its offline geometry interpreter. All four matched, including 58 arcs across 486 motions, with maximum path bound below 0.000001 mm. No controller or machine involved.

### Usable straight edge contact

Windows Python 3.13 wheel 80407cc1255b1f4006cc0b2805df6e7180053892d0ba7c27365f8ef25e37e5f9 passed 62 focused tests. For a straight feed, projection normal to travel recovers the distance along a straight insert side from nose tangency. The farthest point of the rejected witness determines the drawn position on that segment. Tests compare primary and secondary contact against independently calculated projections, a disabled edge, an ID mount against semicircular stock, and inch and metric inspection messages. Curved feeds, missing witnesses and near-parallel directions omit the inferred reach. The value covers only the reported conflict. It cannot qualify an edge or define its physical usable length. Existing geometry checks are unchanged.

### Saved review comparison

Windows Python 3.13 wheel 2b954290f5cdcaa751799616fbaeb29e46e44c3bc85d58c8fa5c42dc67261b99 passed 152 focused tests. A hidden installed window exported a full review from a generated journal using the main Save setup button. The adjacent menu checked it against the open generation and saved project, then identified a changed plane on draft line 3. Automated cases include setup-only CRLF text, external changes to project and snapshot, incomplete content, binding to the replayed revision and preserving the prior file after a failed commit. The check compares generated text. It does not evaluate Edit buffers or authorize machine output.

### Counted roughing and paired draft checks

Windows Python 3.13.18, source `c5ab687111305fb9ec92269f5c7d084e850280fc68e8f8cb3930041bfcb21fb4`, wheel `e0870524054ac03cdfdf8e0fda759e0b0ec56640967a2f8551fada90478f79d7`. The installed wheel passed 166 tests across test_review, test_desktop, test_manual and test_import_check, plus eight research tests. See [paired rough stock](research/README.md#counted-roughing-study) for 36 generated plans and six rejected spacing controls.

A separate clean desktop environment saved JSON, a same-name review NGC and full report under a temporary directory. The desktop report check and fresh CLI regeneration with `--check --check-ngc` agreed. Replacing the leading M2 with M0 in the temporary companion identified G-code line 2 in both checks, leaving the edited bytes untouched. The report itself still matched. Changing the report listing from G18 to G17 then identified line 3. All checks used inert files. There was no controller or machine connection.

### Profile peck roughing

Preview 8aef7a85 passed 170 Windows tests with three native tests skipped. The separate isolated Debian 13 interpreter and geometry callback checked [six peck fixtures](evidence/debian13-peck-8aef7a85.json) in both units. The canonical trace checks the G4 location immediately after feed, count and duration. The geometry callback checks the surrounding moves and arc centers. The largest path bound was below 6e-11 mm. This evidence predates later link revisions. Chip behavior and actual spindle speed require operator review.
