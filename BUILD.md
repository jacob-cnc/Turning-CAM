# Offline development

Windows, Python 3.11 x64. From the checkout run the following in PowerShell.

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install -e ".[desktop,dev]"
.venv/Scripts/python -I -m turning.environment --desktop
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m ruff check src tests
```

On Debian 12 or 13, install the runtime libraries from the Qt dependency step in [the offline workflow](.github/workflows/offline.yml) and python3-venv. Use `python3 -m venv .venv`, then `.venv/bin/python`. Minimal systems need libatomic1 even when the OCCT check already passes. Use the distribution's GLib package (libglib2.0-0 on Bookworm and libglib2.0-0t64 on Trixie).

Run `python -I -m turning.environment --desktop` in the installed environment to exercise the journal offscreen. This prints JSON and writes no program. Use `--qt` for a faster Qt label check or omit the desktop extra and both flags for a kernel-only check.

For a wheel install, add `--wheel path/to/turning_cam-0.1.0a1-py3-none-any.whl` to that command. Run it in a fresh process after each update. It checks the installed Python module set and exact bytes, distribution metadata, wheel metadata and console entry point declarations against the archive. A changed or extra module rejects the check. It does not verify the native dependency binaries, generated launchers or authenticity of the archive. Use a trusted build. Compare the emitted wheel SHA-256 with the original artifact digest and retain the result alongside the target version and test output. A source checkout can use the ordinary probe without `--wheel`.

The setup sheet and runtime probe share a source SHA-256. It covers relative paths and contents of Python modules under `turning`, normalized to LF. Rebuilding the same source can produce a different wheel digest. Source identity alone cannot establish equivalent Python, Qt, OCCT or controller behavior. Restart the app before comparing reports after an installation change.

[GitHub Actions](https://github.com/jacob-cnc/Turning-CAM/actions/workflows/offline.yml) builds a wheel per job, checks it in a fresh virtual environment, compares installed modules with the checkout and exercises a headless install and offscreen desktop installs on Python 3.11 Bookworm and 3.13 Trixie. Pull requests and pushes touching source, tests, examples, package settings or the workflow trigger the suite. Inspect skips for dependencies unavailable in the runner. Native interpreter and target checks require separate evidence. Do not add a sibling project to PYTHONPATH. The initial desktop choice is PySide6 Essentials to keep a small Qt 6 dependency and allow a clean frontend port. Existing PyQt bindings are outside the boundary. Record native and Qt redistribution terms before packaging installers.

Launch with `.venv/Scripts/python -m turning.desktop.app` or `turning-cam` after installing the desktop extra. The full test suite uses that extra. F5 generates a journal review. Right-click a tree item to duplicate or modify it. Playback uses nominal motion time. Feed moves follow feed per revolution and RPM. Thread moves use axial lead and RPM. Preview rapids use the imported coordinated speed (1500 mm/min fallback) and any configured axis limits. Use 0.25× to 10× for review. Timing excludes acceleration, overrides, spindle ramp-up, waiting, tool changes and freeform blocks. Cancel discards an in-progress result when the kernel returns. The draft listing is for inspection only.

## Gate evidence

P0 Windows x64 Python 3.11.9, cadquery-ocp-novtk 8.0.1.1.0, Qt 6.12.1 offscreen. Semicircle area 1.5707963267948966 mm² and package import in an isolated subprocess. The proposed independent container jobs target Debian Bookworm/Python 3.11 and Trixie/Python 3.13. They do not establish which OS, LinuxCNC version, INI or remaps are installed on the lathe PC. Machine qualification remains unverified. Do not execute research output on machinery.

No application modules have been imported from predecessor repositories. See REUSE.csv before considering any source transfers.

P1 · 15 local tests including Windows/Qt smoke and strict schema round trips for the journal and bushing profile subset. Fixtures are operator inputs only. Headless and desktop clients share physical mm records. Existing stock and bushing studies have no runtime role.

P2 · 21 tests pass locally. Run python -m turning.inspect --file examples/journal.json --svg section.svg with a new output name. Geometry only. Equal-setback breaks are explicit edits on straight neighbors. Curved-neighbor edits, revision-aware remapping beyond equivalent coverage and guide overlays remain to be qualified.

P3 · 27 tests passing on Windows. CNMG contact at Z -17.2 R10.8 limited by the nose. Direct physical placements checked against reflected obstacles for shoulder, semicircles and signed bore. Trapped pocket and opposite wall checked. Q translations follow latheorigin_x and latheorigin_z in LinuxCNC src/emc/rs274ngc/interp_queue.cc. Bar starts at anchor Z and extends positive Z for measured length. Projection is radial setback from tip. Custom edge editing remains open.

P4 · 49 tests pass. All 19 supplied bushing cases match reference section areas and stock differences within 1e-7 mm². Tests supply unlinked moves, pilot sections and bar guards. They do not establish generated machining. Convex leading ribbons, conservative corner disks on arcs and bounded chronological refinement reject unresolved interference. The journal regression will exercise links. Reversal, edge lengths, rollback, unknown stock and partial frames tested.

P5 · 56 tests pass. P5 generates centerline face to OD shoulder, retains a G3 transition, reports 0.1373451754 mm² sharp-corner residual, skips air cleanup, and decodes both unit systems. See LinuxCNC stable Lathe User Information section 6 for diameter X and radius I. M2 precedes all draft motion. Initial poses and machine tool changes are assumptions. The decoder checks only our review dialect. Current Z strategy assumes one land and shoulder. Additional families, DOC correction, contour subsets, and changing stock datums are open.

P6 · 58 tests including Windows Qt offscreen rendering, form round trips, duplicate, reorder, undo, cancellation and stale review invalidation. Verified the section display at 1180 by 750 using local fonts. The preview recomputes partial chronological sweeps, showing the insert silhouette. Full interaction and machine PC performance still need review.

P7 · 64 tests pass. Independent OD and ID Z and X cases, smaller and missing pilot, spacing warnings, separate face and land equivalence, zone overrun. Supports front-accessible longitudinal windows. Separated pockets and general escape search remain open. Q1 count spacing violations request a higher count. No implicit tool assignment.

P8 · 68 tests pass. Same .137 inch radial span on a shortened taper ending in a shoulder. Remaining section including leave in mm² for A 7.236568, experimental B 3.469615, C 3.466154, D 3.466154. C and D match below 1e-7 mm² symmetric difference. The one-level taper exit stays off. R6 convex trim with R2 tool verified against protected offsets. Bounded cleanup compares removed stock with normal band. See the updated counted engagement policy and six-job pilot below.

P9 · 75 tests pass. Generated stepped.json has 191 movements. Finished section 296.840973355 mm² with ten arcs and zero symmetric difference at kernel resolution against supplied stock. Whole stock 487.375309649 mm². The generated bore withdrawal removes an extra 0.053880921 mm² entirely in Z -37 to -36.8 and R5 to R5.6 outside the part. ID groove first matches. Explicit 5 and 6 mm pecks in both units pass including return coordinates. Native G83 remains disabled. Rectangular blade plunges and flat reaming only. New alpha fields require regenerated fixtures.

P10 · Nine focused thread and desktop tests passed. Twin start intent is checked at a common datum with separate entry, distance-along-drive-line lead, equal depth or square-root passes, spring and pullout. Nominal stock remains unchanged. The overlay is an ideal flat-root section from entered dimensions. It is not a standards gauge. SYNC annotations are comments only. Phase, handedness, pullout timing, tapping and live diagnostics remain unqualified. See LinuxCNC stable G33 documentation.

P11 · Six targeted manual and desktop tests pass. Includes explicit controlled-point sweeps, repeated events, unknown-state barriers, confirmed conservative recovery, inactive mixed-unit drafts, setup-compatible append with fresh IDs, collision refusal and advisory import. Freeform blocks remain review text. No controller writes. Sync diagnostic distinguishes axis tracking evidence from generic failure.

P12 · Reinstalled a rebuilt 0.1.0a1 wheel into a separate Windows Python 3.11.9 environment. Qt 6.12.1 offscreen, OCCT semicircle, 191-motion report and all 86 tests passed with isolated Python. Screenshot in examples/desktop.png. See QUALIFICATION.md for release blockers. No hardware or controller activity.

E8 follow-up. Rebuilt Windows wheel with 91 tests passing in the separate install. The stepped bushing's computed continuous formatting bound was 1.062e-14 mm in metric and 1.318e-11 mm in inches. Both formatted programs reproduced the final stock at OCCT resolution. The checks and their limitations are described in QUALIFICATION.md. Wheel availability checked on PyPI for Linux x86-64 CPython 3.11 and 3.13. Execution on Debian remains open.

## Round insert cutting permission

OD and ID buttons have four independent quarter arcs. In the Z + iR plane start at +Z and count counterclockwise. The low four bits of `cutting_arcs` identify productive sectors. Zero is invalid. The default 15 preserves the earlier fully productive button and its tool signature. A restricted mask changes the signature and is included in project and catalog comparison. The full body remains in sweep, configuration clearance, holder and opposite-wall checks. Q shifts only the control reference.

For a circular feed, translating a circular edge gives the sum of two radius vectors and their fixed centers. Fresh contact requires positive outward normal velocity. For CCW feed the leading normals lie between the path radius and its antipode, with the opposite half for CW. Intersect that moving interval with the edge span. Split at endpoint crossings. Between events a fixed edge endpoint follows the translated path, while a moving contact limit follows a concentric arc with signed radius R ± r. An equal-radius inner limit collapses to a point. The initial and final edge sections close each patch. No chord approximation is involved.

Intersect the inactive patches with incoming material. The existing chronological subdivision resolves possible earlier removal before rejecting. An unresolvable geometric patch falls back to testing the entire swept corner disk, which can reject valid travel. Other kernel failures abort generation. These patches classify contact only. Stock changes still use a single Open CASCADE sweep of the full insert.

## Starting a project

The navigator creates independent project, tool, profile and operation candidates. A new job inherits display units and starts with example stock of 25.4 mm diameter, front Z0 and rear Z−50.8 mm. Confirm stock before the blank job replaces the working copy. Loading defaults remains optional. An empty job can be saved. Generation needs an operation.

Tool examples provide editable starting dimensions and use the first available positive project number. The loaded machine catalog remains advisory. The profile editor starts with four unfilled coordinate pairs, suggests unused vertex IDs and validates the closed section before committing. The operation chooser filters starting tools by family. The full editor controls the final settings, including separate rough and finish tools. New operations go before an existing terminal part-off. Use the operation context menu to insert a custom block. Each accepted creation is one undoable revision. Canceling the editor discards the candidate.

## Draft section

The profile editor shares a drawing across the contour and division tabs. Editing a table clears the old resolved region and cancels any unfinished endpoint selection. After a short delay the drawing reads the same physical point and arc data used by Apply. Only a resolved section receives zone fill. Incomplete rows permit separate edge previews without bridging missing vertices. A graphical division must pass the kernel partition checks before insertion. ID labels use viewport space. Ambiguous hits require zoom or an explicit label. Long IDs use a row number for display and retain their complete references in the table.

Corner commands operate on a draft profile. They do not invoke operation scope review until the editor is accepted. Nothing in the viewport assigns an operation to a particular zone.

## Editing shared profiles

The profile grid and corner command use the same transaction. Whole-profile intent follows the edited geometry. Explicit zone assignments require equivalent kernel coverage in both directions plus compatible surface roles, retained vertex order and divider references. Rotating the starting row and reversing a divider preserve intent. A role change on an inserted vertex or a merged zone that adds material requires review.

An incoming edge belongs to its destination vertex. After a split that ID identifies only the final child. Walk backward to the previous original vertex, including across the closing edge. Require unchanged endpoints, consistent directed line or arc geometry and permission for every child. Retain all child IDs. If the mapping fails, the operator selects scope on the proposed geometry with prior explicit groups cleared. Each affected operation must resolve before the new project replaces the old one. Cancel discards the entire proposal.

## Tool snapshots

Right-click a program tool to save a fresh catalog file or pull one reviewed definition. The operator chooses what to put into a machine-specific Git repository and when to synchronize it. Files use physical millimeters independent of the project. Import compares direct T numbers, refuses occupied destinations and never edits offsets. To update a snapshot, preserve the original and review the difference in version control. See [sample catalog](examples/tools.json).

The [insert reference list](04-Reuse-and-evidence.md#insert-reference-data) supplies editable dimensional suggestions. Matching ignores case and spacing. Accept a unique ISO or ANSI base code or the full listed suffix. Unknown codes and variants stay manual. Keep original millimetre dimensions for unchanged fields after filling an inch form. The job persists the resulting geometry and editable tool name, with no catalog dependency. The mounted preview renders the planner's mount and maps straight productive segments back to the two measured length fields. Invalid geometry clears the preview. Verify actual mount, Q, reach, nose and usable lengths.

P6 follow-up. Picking a displayed vertex opens its row. Radius and chamfer edits populate the profile table. The radius-defined arc chooser uses the physical chord, provides the two semicircles or all four short and long alternatives and shows them at a common scale. Desktop tests cover choice count and viewport containment.

P9 follow-up. The Face groove example exercises a 2 mm blade with .2 mm corners, pecks into a 5 mm wide window and touches at Q2, Q3 or Q7. Progressive, staggered and traverse patterns give the same residual section of 0.017168147 mm² at the floor corners. Negative tests cover inadequate reach and missing side-cutting permission. The section model omits annular blade curvature and holder clearance beyond defined proxies.

P7 follow-up. Finish extent maps selected contour IDs to exact portions of the compensated chain. Tests cover a merged straight land split back at J, nonadjacent face and rear land, selected bore floor, OD step, unreachable span and continuous face connector. A shoulder lift that contacts stock can try an axial exit, diagonal escape or short retrace. Selection controls traversal. The physical nose can still contact adjacent material inside the granted zone.

P7 recessed profiles. The two recessed profile examples use a shared chronological stock and a reflected tool obstacle, including the opposite bore wall and an explicit ID button bar. Each .6 mm level is split at analytic intersections and classified interval by interval. The first cut connects both windows and levels two through five have two strokes each. OD and ID formatted replay matched. A larger boring bar blocked the move. These examples exercise Z roughing. Arbitrary trapped-pocket routing still requires further work.

Integration finding. Routing by front Z alone sent the split journal into the recess planner. A real front wall now requires a positive-length overlap between the selected boundary and an authored radial contour. The isolated installed wheel passed 105 tests including both the divided journal and the recessed profiles.

P9 cycle follow-up. Optional R-referenced G83 draft verified against all expanded pecks and returns for 5 mm and 6 mm steps in both units. A regression changing Q to 0.1969 inch reproduced accumulated drift above .005 mm and failed verification. The independent LinuxCNC replay gate remains open.

P9 · Blade spacing and chip withdrawal. For progressive or staggered stations choose automatic, maximum pitch, percentage of blade width, minimum overlap or an exact plunge count including both walls. The first four distribute the smallest sufficient station count evenly across each stage. Check actual pitch against the blade flat separately for rough and finish. An exact count has to fit both stages. The face template has a 2 mm blade with .2 mm corners. A 75% step, 1.5 mm maximum, .5 mm overlap or three stations produces the same final section.

A zero peck plunges continuously. A positive peck with zero withdrawal returns to clearance. A positive chip withdrawal must be shorter than the peck and is limited to straight plunges. The depth schedule begins at the outermost remaining stock in the rounded blade sweep. Feed through the short reversal and re-entry on the same track. The reversal has no removal authority. Always exit fully after the last peck. This is a geometric bound and may include interrupted air within the station. Traverse still uses full returns. Tests include both radial directions, relief, terminal kerf and the middle face finishing station with only floor stock remaining.

The four new operation fields require fresh alpha documents. All seven repository examples were refreshed. See QUALIFICATION.md for the 18-case 2.9.10 baseline.

P9 · Parting. The rectangular zone defines maximum permission. Its +Z wall is the retained face. A narrower external blade uses one track per stage with the center at that wall minus the stage allowance and half the actual blade width. Q1 touches the +Z edge, Q2 the rear edge and Q6 the center. A blade that cannot fit requires an explicit geometry edit. Use a groove for a multi-station slot. An optional stop diameter can shorten depth inside the window. Blank uses the inner boundary. Leave adds physical radial and axial stock for the applicable stage. The final residual refers to the intended finished track including the radiused corners. The rest of the permission window is not a demand to widen the kerf.

The setup sheet intersects the actual post-stage stock with the rectangle between centerline and stop radius under the straight blade land. A 3 mm blade with .2 mm corners stopping at Ø12 gives 2.6 mm² over a Ø10 through bore and 15.6 mm² over a solid section. This local area excludes both corners and has no separation semantics. No change in spindle behavior. The new optional part_stop field requires fresh alpha documents.

P6 · Scope maps. In the operation editor the Zones and Finish extent tabs use the same authored closed section. The first pick replaces All with the clicked cell or edge. Further picks toggle membership. At an ambiguous corner the edge picker does nothing. Zoom or choose the checkbox instead. The UI tests pick lines, reject a shared vertex and distinguish a zoomed circular edge from its chord. Divisions terminate at authored vertices, so a contour midpoint identifies the owning cell for display. The planner still checks the entire tool sweep against the selected kernel geometry. The main view uses the selected operation's zone fill and highlights its authored finish references. Gold displays intent only. Under Follow entire selected region the planner can extend beyond an authored edge, for example across a complete facing cap.

P5 · A face-only selection supports explicit contour spans through the existing restricted finish planner. In the journal example finishing only B → C stops at physical radius 3.175 mm. About .105017 mm² of stock remains in the cap with default rough leave. A subsequent land-only operation cannot cut through that material. Finishing the whole cap clears the approach for the land. The tests verify both outcomes with the active insert. Selecting the land with Include face enabled now explains which selection to change.

P4 / P6 · Inspect. Every modeled residual retains a reference to the exact stock at the end of that operation. The view displays this chronological snapshot instead of intersecting a previous zone with the final stock. It distinguishes remaining section from a rejected contact. Section bounds use analytic line and arc extrema in physical radius, displayed as X diameter and signed Z. Neither the shaded render nor area alone certifies a tolerance.

If an operation is rejected, Inspect opens on that failure. Choose an earlier Partial plan entry to inspect its stock and residual, then return to the rejection from the same list. Only completed operations with a modeled snapshot appear. Their configured change travel must validate through the last completed operation. The partial view excludes the failed operation, its incoming change, future overrides and final park. It provides no playable motion, setup sheet, listing or export. A rejection during final transfer planning or replay can still leave no partial review.

When a stock transaction raises Rejected, its diagnostic retains the uncommitted stock at the start of the innermost failed subsegment, mounted insert, attempted motion and conflict shape. A known noncutting edge is highlighted separately. In a failed search for finish entry, the displayed attempt is the first failure. The operator can inspect a rejected candidate but cannot export it. The shown insert is at segment start and does not claim a time of first contact. An operation rejected before constructing a motion shows entry stock when known. Unknown stock stays unknown. No residual is invented for operations without a modeled target.

Test the journal by finishing only B → C on the face cap and following with a land-only operation. Inspect reports residual bounds Ø.250–.375 in, Z0 to .005 after the cap. The attempted subsequent OD cut intersects a portion of that material outside the selected land. Focus area enlarges the witness. The test suite checks failed transactions, bar interference after successful subsegments, display state on undo and re-generation, and clearing the report and playback on cancel. No machine assumptions are changed by this display.

P7 · Radial roughing of bounded recesses. X stations progress toward negative Z from the incoming material limits clipped by both walls, the stage leave and nose radius. The entry plunge can engage the full insert width. Fixed physical DOC is the axial increment after that entry. Equal count includes the first and last stations. Skip air strokes without redistributing the grid. The two templates run from Z−3.527 to −21.473 with .6 mm spacing and a final .546 mm increment. The 0.4 mm button needs at least 24 stations to avoid a gap between tracks.

Classify intervals on a radial ray using the reflected mounted tool and protected stock including opposite-wall protection for ID. Query analytic arcs by a quarter turn in section coordinates. Stop at the first occupied interval and allow a verified tangent. The X return follows the same track at feed with zero removal authority. Each stroke still has to pass chronological stock checks. An air-only stage with remaining target material and no accessible plunge is rejected. The finish stage and optional bounded cleanup use the same original offset geometry as Z. This stage does not search for an indirect route behind an obstruction. Recess contour roughing remains separate work.

P8 · Recess contour passes. Both sides use a fresh offset of protected section for each depth, then a nose-center offset and a chronological check against the mounted insert, bar and stock. The current offset implementation requires a single simple protected loop. It rejects kernel topology failures. Intermediate levels can lose short authored wall spans when neighboring offsets meet. Explicit final surface references remain mandatory. Split runs at the physical reach of the insert using analytic line and circle intersections. Treat an air gap over a land as a break. Retract, verify the transfer and approach the next component separately.

On the recess templates, the first rough trajectory has two cutting spans. The second level at .6 mm DOC would remove about .10580935 mm² beyond its permitted normal band across the four corner regions. The earlier insert could not remove the corners of an ideal sharp offset. Compare actual section removed with the upper offset for this level. Reject and roll back every span of the candidate if it exceeds the band. With fixed DOC and cleanup enabled, try at most four intermediate cuts per level, each subject to the same thickness check. Unresolved cases stop. The tests verify the nominal depths, protected offsets, removal band, stroke continuity, resweep and equality of final sections against Z roughing on the two examples. This check does not predict cutting load.

Q1 · Counted profile roughing uses N equally spaced main levels. Contour includes the rough profile in its last level. Counted Z with cleanup uses the first N minus one straight passes and a final rough profile trace. With one level the trace runs alone. Facing has its own schedule. X and fixed DOC retain a separate optional cleanup trace. Excess outside a nominal contour or cleanup band is advisory. Setup lists affected sections by diameter and Z or reports an unavailable estimate. No extra corrective levels are inserted for a count, including older files with the legacy permission set. Fixed DOC retains bounded corrections. Protected stock, uncut strips, interference, motion and replay checks remain mandatory.

### Divided pockets and changes in offset topology

Open Divided OD recesses or Divided ID recesses. One operation owns two separated pockets. The unselected 5 mm land remains at stock diameter. A division bounds removal permission without creating a new finish surface. Each disconnected run gets its own checked entry and exit. For a bounded wall the planner can try an inset feed or reverse the proven route on updated stock with zero removal permission. A direct radial rough contour entry or withdrawal may remove material only inside the stage and must pass the whole-level thickness check. Finishing still restricts entry removal to the selected footprint. An explicit finish edge in an unselected zone is an error.

Fixed X depth restarts at each separated pocket. Count uses the common grid and can omit air. For the supplied examples all three strategies leave 0.340019 square mm in the selected regions, including nose corners and material beside unfinished divisions. This is a regression measurement for these inputs. The tests check the entire reserved section and replay the posted movements.

Positive offsets now support multiple components and holes. For those inputs and a simple offset that yields multiple wires, the kernel unions the original face set with circular sweeps along every boundary. Simple single-wire results still use the native offset solver. Inward offsets remain limited to simple input and output. Failed constructions stop planning. The topology checks cover a narrowing slot, merging islands, and collapsing round and square openings at the threshold and 0.0001 mm either side.

### P8 comparative pilot and normal bands

Read [the six-job pilot](research/README.md) and [per-case evidence](evidence/roughing-pilot.json). These results supersede the earlier shortened taper as the primary comparison. A longitudinal profile can now end where a blend meets original stock at the authored rear station. There is no added shoulder. Research-only short exits on standard Z cuts can follow a single selected uphill line or monotone arc of at most a quadrant. The planner tests the ordinary and changed routes on scratch stock, requires removal gain, checks the follow and retreat against one layer and keeps the original stroke if the trial fails. The default remains off.

Face, longitudinal and recessed contour plans share a normal-band check on the actual material removed by each whole level. A failed level restores its starting stock, stroke list and custom-block pose barrier. Fixed DOC with rough cleanup permits up to four bounded intermediate attempts. Counted work keeps the requested count and reports possible increased engagement. The complete .137 inch ramp needs one correction with parallel contour roughing. Its mirrored ID counterpart does too. The shortened face and shoulder fixture needs two. Disabling cleanup stops these fixed DOC plans at the failing witness.

### Round insert cutting permission

OD and ID buttons have four independent quarter arcs. In the Z + iR plane start at +Z and count counterclockwise. The low four bits of `cutting_arcs` identify productive sectors. Zero is invalid. The default 15 preserves the earlier fully productive button and its tool signature. A restricted mask changes the signature and is included in project and catalog comparison. The full body remains in sweep, configuration clearance, holder and opposite-wall checks. Q shifts only the control reference.

For a circular feed, translating a circular edge gives the sum of two radius vectors and their fixed centers. Fresh contact requires positive outward normal velocity. For CCW feed the leading normals lie between the path radius and its antipode, with the opposite half for CW. Intersect that moving interval with the edge span. Split at endpoint crossings. Between events a fixed edge endpoint follows the translated path, while a moving contact limit follows a concentric arc with signed radius R ± r. An equal-radius inner limit collapses to a point. The initial and final edge sections close each patch. No chord approximation is involved.

Intersect the inactive patches with incoming material. The existing chronological subdivision resolves possible earlier removal before rejecting. An unresolvable geometric patch falls back to testing the entire swept corner disk, which can reject valid travel. Other kernel failures abort generation. These patches classify contact only. Stock changes still use a single Open CASCADE sweep of the full insert.

## Starting a project

The navigator creates independent project, tool, profile and operation candidates. A new job inherits display units and starts with example stock of 25.4 mm diameter, front Z0 and rear Z−50.8 mm. Confirm stock before the blank job replaces the working copy. Loading defaults remains optional. An empty job can be saved. Generation needs an operation.

Tool examples provide editable starting dimensions and use the first available positive project number. The loaded machine catalog remains advisory. The profile editor starts with four unfilled coordinate pairs, suggests unused vertex IDs and validates the closed section before committing. The operation chooser filters starting tools by family. The full editor controls the final settings, including separate rough and finish tools. New operations go before an existing terminal part-off. Use the operation context menu to insert a custom block. Each accepted creation is one undoable revision. Canceling the editor discards the candidate.

## Draft section

The profile editor shares a drawing across the contour and division tabs. Editing a table clears the old resolved region and cancels any unfinished endpoint selection. After a short delay the drawing reads the same physical point and arc data used by Apply. Only a resolved section receives zone fill. Incomplete rows permit separate edge previews without bridging missing vertices. A graphical division must pass the kernel partition checks before insertion. ID labels use viewport space. Ambiguous hits require zoom or an explicit label. Long IDs use a row number for display and retain their complete references in the table.

Corner commands operate on a draft profile. They do not invoke operation scope review until the editor is accepted. Nothing in the viewport assigns an operation to a particular zone.

## Editing shared profiles

The profile grid and corner command use the same transaction. Whole-profile intent follows the edited geometry. Explicit zone assignments require equivalent kernel coverage in both directions plus compatible surface roles, retained vertex order and divider references. Rotating the starting row and reversing a divider preserve intent. A role change on an inserted vertex or a merged zone that adds material requires review.

An incoming edge belongs to its destination vertex. After a split that ID identifies only the final child. Walk backward to the previous original vertex, including across the closing edge. Require unchanged endpoints, consistent directed line or arc geometry and permission for every child. Retain all child IDs. If the mapping fails, the operator selects scope on the proposed geometry with prior explicit groups cleared. Each affected operation must resolve before the new project replaces the old one. Cancel discards the entire proposal.

## Tool snapshots and project append

A snapshot is an operator-maintained JSON file of numbered tool geometries in millimeters. It has no offsets. Use one checkout per machine if desired. Choose the specific local file to compare. Publishing, pulling, resolving Git conflicts and checking freshness remain operator actions. There is no network or reconnect behavior.

1. Start with the journal or supply a job file and optional reference via the launcher. For example, run `turning-cam examples/journal.json --catalog examples/tools.json`. The project opens without importing any definitions. A malformed project stops the launch. A failed snapshot load leaves the previous comparison intact.
2. Right-click Tools, choose Load and compare snapshot, then select a tool to inspect differences in project units. The destination column is a new direct T number. Blank skips the row. Fill free numbers copies only currently unused numbers into blank cells. Review the proposed numbers. An occupied or repeated destination disables the entire transfer. Existing program operations retain their original tools.
3. Add to project is one undo step. To send a new definition the other way, use Export additions and save a new file. It includes the old snapshot and selected additions. Save project tools as new snapshot instead starts from the project alone. Both writers refuse existing paths. The active comparison keeps the original bytes until a fresh load or disconnect.
4. The tool tree and Setup report discrepancies for tools referenced by programmed stages. Setup identifies the compared file by name and a digest of its bytes. A snapshot is a session preference across projects, separate from the saved job. The report and tree update on load and disconnect without regenerating motion. Check NGC compares structured comments against the loaded reference, falling back to project tools when disconnected. It compares units to the current job. A missing comment is allowed. Neither check assesses machine readiness.
5. Append needs matching stock, target and units. Resolve conflicts by assigning new direct numbers to the incoming tools. Rough and finish references in appended operations follow them. Existing project references stay fixed. An unoccupied number used by another incoming definition is reserved. Handwritten blocks pass through literally. Review every T word separately. New custom blocks require no dummy cutting stage. Previously saved blocks with hidden stage references can still load.

Verify a matching catalog, different nose radius, changed Q, missing tool, invalid file and a repeated destination. Cancel or undo a batch and compare the original definitions. An imported project edit clears a generated review. Changing the reference alone keeps the same listing and updates the advisory text.

### Thread preparation and nominal replay

An operation uses one Thread tool and RPM. Set pitch or enter TPI. The latter converts spacing into the current job units. Lead is pitch times starts. The editor shows common entry Z, usable limits, pullout end, lead, angular spacing and pass counts. It suggests an included angle when the form changes. Custom angle stays editable. The NPT selection suggests a positive 1 in 16 diameter change toward negative Z. Check both sign and reference diameter. These are illustrative operator dimensions without standard fit or gauge data.

- Twin start demonstrates common usable Z0 to Z?1 inch with .25 inch entry and two phases 180 degrees apart.
- Metric ID thread uses a left-hand thread on a prepared 20 mm bore. A changed bore can leave missing crest material or excess stock. An oversized internal insert can reach the opposite wall during return.
- Tapered OD thread begins with a Quick Move using a button. Inspect the prepared taper before the ideal 14 TPI axial section. The anchor offset of the threading nose includes the taper slope. All measurements use physical radius inside the planner.

The selected zone and existing material must contain the entire crest-to-root band across the declared usable span. This deliberately treats usable length as uninterrupted. Put relief and end breaks outside those limits. Excess stock on the free side of the crest must be prepared first. The complete insert and modeled bar are checked on each candidate stroke. The return must clear the original nominal material. Spring passes and later operations get no assumed clearance inside a helix. The ideal profile clips the last partial pitch and reports excessive preview size instead of silently truncating it.

The draft stores synchronized drives in comments. The replay reader derives their axial-equivalent registration error from the posted distance per revolution and phase relative to each start at the usable datum. It checks the unwrapped drift across each straight drive, including withdrawal, with a .0001 mm rejection threshold. It resweeps each decoded pass on scratch material and restores the incoming section before return. It then checks any later moves and final nominal stock. The physical thread stock difference stays unspecified. A manual recovery supplies an explicit start assumption even when retaining the same T number. Opaque text itself is never executed. These checks cannot qualify encoder phase, tracking, pullout timing, thread fit, tool orientation at the machine or tapping.


## Rigid tap planning

The tap definition travels in the project and tool catalog. Its pitch sets the synchronized distance per revolution. The editor updates dependent tapping feeds when the tool pitch changes. The four tap-specific fields affect tap signatures. Earlier non-tap signatures are unchanged. A tap cannot be used as a turning insert, a drill or a detached Quick Move.

The profile grants a rectangular band between the required pilot diameter and the major diameter. Its front is the thread entrance. Its rear is the deepest tip extent allowed by the operator. Both are absolute work Z. The operation requires an explicit positive reserve per reversal. For a front approach toward decreasing Z, the request is rear Z plus reserve. Add the measured axial tap lead-in length to obtain the nominal full-form limit. A longer reserve consumes nominal thread depth at fixed geometry. A through window may extend past the rear of the stock.

The pilot must be clear through the reserved depth. The model checks for stock throughout the full-form band within the axial stock extent. It rejects an interrupted band, an enlarged pilot or a chamfer that removes required material there. It compares the tapered axial tool envelope over both reserved travel limits with the selected region. This checks a linear lead-in from the pilot to the major diameter. It cannot prove tooth-by-tooth engagement, flute evacuation or shank clearance beyond the defined reach. The current model supports a straight, centered, single-lead axial tap with equal nominal entry and return rates. Operator-entered limits remain assumptions.

One guarded TAP annotation maps to two nominal movements. It records requested Z, lead per revolution, reversal reserve, hand and RPM. R denotes a travel reserve only in this private review notation. It is not a LinuxCNC cycle word here. Replay expands back to X0 and the original Z, checks the serialized lead and accumulated error, and checks the reserved envelope using decoded parameters. No tap valley is subtracted. A subsequent operation sees the incoming pilot unchanged. The chuck advisory includes the deepest reserved tip.

[LinuxCNC 2.9 G33.1](https://linuxcnc.org/docs/2.9/html/gcode/g-code.html#gcode:g33.1) describes continued motion beyond both reversal requests and a final unsynchronized return. The player omits the unknown reversal transients. The four fixed interpreter probes in tests/test_native.py exercise those interpreter words in isolation. No conversion from an arbitrary TAP annotation to machine output is available.

## Multiple groove openings

Groove and relief planning resolve the selected zone union before inspecting remaining stock. Enumerate its disconnected kernel faces. Their extents along the station axis must be separated by more than the geometric tolerance. Reject touching or overlapping extents rather than guessing plunge access. Adjacent merged zones remain one section. Parting still requires one rectangular kerf.

Visit openings in descending Z for OD and ID or descending physical radius for face work. For each stage, plan the entire ordered set before changing tools or reducing leave. The rectangular or profiled algorithm for each opening sees only its local permission mask and the full current stock. Return through checked travel between openings. Roughing strokes that would remove nothing are omitted. Keep requested finishing and spring traversals. Stage diagnostics identify the opening and tool. The operation has one combined residual and one undo boundary.

For a connected pocket with a raised land, intersect a straight probe at each traverse level with the allowed blade reference region. Keep coincident boundary spans and join only touching or overlapping intervals. Visit the front or outer span first. Each interval requires its own checked entry and withdrawal. Complete roughing with the compensated contour, preserving arcs. A geometric interval alone cannot establish access to an undercut. The blade must still pass the approach and chronological contact checks.

## Thread dimensions and mounted insert

Use the [basic proportions](04-Reuse-and-evidence.md#ideal-thread-section-references) only on explicit request. The calculator copies three resolved dimensions into the editable operation. The project stores those values. Reference plane and flat entries are calculator inputs, with no persistent dependency. The current dimensions determine the basic or operator label. Editing a diameter never silently alters stock or permission geometry.

The mounted insert check places the nose center at the same final radial depth and taper support used by the planner. Clip a straight probe at the specified pitch diameter against the insert. Its slope in Z,R is minus half the signed diameter taper. Report the Z span of the intersection and its difference from P/2. Include the round nose, even when the pitch line does not reach the flanks. If the tool is missing, mismatched or unresolved, do not infer a fitted width. The comparison gives no automatic depth correction or motion approval. The thread planner retains its separate cutting and interference checks.

## Review identity and controller events

The verifier checks custom block status, text, order and placement at the appropriate motion boundary, including terminal blocks. A block remains a sequence of comments. The parser rejects unclosed sync annotations and unknown commands. The report counts actual G83 words, assumed starts, thread segments and tap cycles separately. Expected units, tool transitions and drive intent are checked independently of the hashes.

Replay records a SHA-256 digest of the canonical serialized project and one of the exact generated UTF-8 listing with LF line endings. Desktop export uses the worker’s immutable listing and setup text, with a separate comparison against the attached tool snapshot. A new revision discards the prior result. Run `turning-review PROJECT.json REVIEW.txt --check` with the matching application build and optional `--catalog` to regenerate and compare the entire text, including snapshot advisories. Exact text equality can fail across versions or platforms even when numerical differences are insignificant. These digests identify inputs and output. They do not authenticate the operator or establish machine qualification.

## Replay and the 0.001 mm requirement

[Boundary comparison](src/turning/accuracy.py) measures the physical distance from the planned stock to stock swept from decoded output. Each distinct pair of states must agree within 0.0005 mm in the section. This also bounds X diameter by 0.001 mm and conservatively limits Z to 0.0005 mm. Compare directly with the planned state at each checkpoint. Never add another allowance for later passes.

* Match components one to one and match each hole inside its own component. Reject missing or ambiguous correspondence. Check that the OCCT wire traversal visited every edge.
* Align closed loops in either direction and split the comparison at the union of normalized arclength breakpoints. This covers every point of both boundaries even with unequal subdivisions. It is an upper bound using a particular correspondence. A different correspondence could be closer.
* For lines the maximum endpoint error suffices. For an arc of radius r and interval sweep θ the second derivative with respect to interval fraction has magnitude rθ². Bound separation by the larger endpoint difference plus the sum of both curvature terms divided by eight. For paired arcs also evaluate the center and rotating radius vector bound. Keep the tighter valid result and include closure error.
* Keep the final Boolean comparison and air/contact checks. An intermediate discrepancy can disappear during finishing. A tiny area can hide a deep narrow notch. Never infer agreement from area alone.
* Only nominal material is available for tapping and thread returns. Opaque block effects remain unverified. Matching the same planning and replay kernel cannot detect a shared error in the intended dimensions, tool model or stock Boolean. Use independent drawing checks and target qualification alongside replay.

## Annular face and bore

**Include face** on an ID profile requires an authored radial contour from stock OD inward, followed by an optional convex entrance and a straight axial bore. The selected region must contain the annular cap from the current pilot to OD. Keep the stock front as the safe approach reference, and start the compensated wall at the actual axial tangency. Reject a missing pilot, incomplete cap or missing entrance. The face may be split at authored vertices. Follow adjacent inward radial edges, then straight bevels and clockwise arcs that turn monotonically toward the first axial wall. Reject a reversed turn, boundary edge in the entrance or lost offset tangency. All positioning, bar, opposite-wall and contact checks still apply. The example bar limits axial facing depth even when button spacing permits the requested DOC.

1. Rough the cap from outside down to the pilot in axial levels using the roughing tool and the shared normal allowance.
2. If requested, finish the face now and return to the entrance tangency on subsequent profile traces. Otherwise join the offset face to the wall continuously during finishing.
3. Rough the bore with Z, X or contour levels. Include the compensated entrance in both station queries. Extend radial coverage to the end of the flat face. Bound X levels by the face already cut. At a Z pass coincident with the axial target, follow the contiguous straight land through split vertices and stop at its first change of support. Do not depend on cleanup to finish this pass. If a large offset consumes the pilot shoulder, end the wall at its intersection with the offset arc centered on that shoulder.
4. Use the same stock history and tool-change logic for independent stages, finish passes and repeats. Inspect the actual residual at the floor corner.

For selected edges, resolve ownership on the combined compensated chain before scheduling the face. Project contact onto each authored segment and split the compensated path at its endpoints. Include the entrance arc only if both incident edges are selected. At the default timing it connects the face and wall in one feed. With early face finish, extract only the radial prefix for each requested finish and spring pass. Keep the connector in the later wall run. An unselected face cannot change the schedule through the early option. If only a portion was finished early, retain the rough allowance datum for X passes.

The selected runs use the existing local footprint rule for feed entry and the stock validator for each attempted withdrawal. The selection specifies surface contact. The insert footprint near the endpoints can remove neighboring stock inside the zone. Do not infer that a neighboring edge was finished. Treat disjoint runs as separate strokes.

## Combined face and OD roughing depth

Measure the radial floor from the compensated wall. Exclude the radial face and its leading tangent blend. Compare both endpoints and interior radial extrema on circular supports. A straight taper needs no cylindrical lead or threshold on its angle. Report a missing wall if compensation consumed the axial span. Reversing the taper can obstruct a Z approach. Never infer access from the measured floor or silently change the requested cutting direction.

## Rectangular grooves and relief

Enable Finish and choose a finish path on the Operation tab. A separate finish tool keeps its own width, Q datum, radius, reach, feed, RPM and lateral capability. Every path uses the selected closed zone and current stock. A single shared leave is entered on diameter and applied at half that value on each surface. On a face groove, the smaller radius is the first wall. On an OD or ID groove, the more negative Z is first.

| Finish path | Blade travel |
|---|---|
| Repeat pattern | Retain the pattern, spacing and pecks with the finish tool. This remains the default for earlier saved projects. |
| Walls only | Plunge at each wall, stopping one shared leave above the nominal floor. |
| Floor only | Traverse the floor with the shared leave retained on the walls. |
| Continuous | Plunge at the first wall, traverse to the second and feed out. |
| Split at center | Plunge at each wall and feed toward the same blade-center midpoint. |
| Separate walls and floor | Plunge both walls to depth individually, then traverse from first to last. |

Independent paths are unpecked. For finish-only use, verify that the earlier operation already opened the groove. A blade removes intervening material throughout its swept width, including on wall plunges. Check Inspect for the actual residual and corner stock. A positive-width traverse requires lateral cutting capability. Exact blade fits collapse to a single track. Parting always follows one retained-edge track per stage. The software does not infer physical separation.

## Controller import boundary

`turning-import` and the desktop share `controller.inspect_import`. The controller caller owns the active file revision and current units. Pass a reviewed geometry snapshot if available. A missing snapshot means unchecked geometry. An explicitly empty one means each signed definition is absent. Warnings never edit a library or switch units. An exit status of zero means a report was produced even when warnings exist. An input error provides no review.

The `turning-advisory-1` JSON includes the supplied mode, literal unit and sync source lines, uncertain lines, tool signatures, sorted missing and mismatched numbers, catalog presence, warnings, summary and optional diagnostic. Treat it as a static scan. It follows [LinuxCNC word spacing and comments](https://linuxcnc.org/docs/2.9/html/gcode/overview.html) for the literal subset and scans all lines, including text after an M2 guard. It cannot evaluate expressions, infer modal continuation or decide which subroutines execute. A signature identifies the authored definition. It cannot detect subsequent edits to motion or an unsigned tool call.

The caller must correlate an actual tracking fault with the same source revision, line and active synchronized move before passing an axis. A unique literal G33, G33.1 or G76 on that line enables specific advice. A bare synchronization fault does not implicate an axis. Live event capture and machine qualification remain separate.

## Machine defaults

The controller shortcut or PC launcher can supply a local `--machine` file independently of `--catalog`. The closed `turning-machine-1` format stores a name, fixed mm units, and nullable change and park positions. Each position uses work X diameter and Z. The project stores physical radius and Z. Copying a profile converts diameter once and leaves job display units alone. The name selects no capabilities.

The desktop keeps one comparison snapshot in memory. Reload to pick up file changes. Only explicit approval copies the name and both defaults into the job as one undoable revision. Loading a file, opening a job, declining the template prompt and disconnecting never rewrite positions. Export uses a new path. The project remains self-contained, with the target name and copied values covered by the project digest. Later edits are project-local. Append requires matching target names and uses the destination defaults. Setup shows the actual project values. No file contains a machine-axis transformation, tool offsets or evidence of target qualification.

### LinuxCNC configuration snapshots

Machine v2 adds optional rate evidence to the project through an explicit apply step. V1 remains position-only and clears any attached snapshot when applied. A source digest identifies the original file. The desktop leaves the version unknown. The CLI records the version supplied by the operator. Neither path executes external programs or reads tool tables, offsets, HAL files or included configurations. When appending operations under the same target name, the destination project's limits govern the regenerated job.

The [INI reader](src/turning/linuxcnc.py) accepts a deliberately narrow subset of the [LinuxCNC 2.9 configuration](https://linuxcnc.org/docs/2.9/html/config/ini-config.html). Use [TRAJ] LINEAR_UNITS to convert [AXIS_X] and [AXIS_Z] MAX_VELOCITY and [TRAJ] MAX_LINEAR_VELOCITY from machine units per second to mm/s. Ignore DISPLAY jog limits. Treat [SPINDLE_0] MAX_FORWARD_VELOCITY and MAX_REVERSE_VELOCITY as rpm limits, using the forward magnitude when reverse is absent. Reject includes, continuation lines, duplicate relevant fields and nonliteral rates. Unspecified axis or path limits stay unknown.

[Peak estimates](src/turning/rates.py) use physical X radius and Z. Feed per revolution times rpm divided by 60 gives path speed. Include interior axial and radial tangent extrema on arcs. The [synchronized motion convention](https://linuxcnc.org/docs/2.9/html/gcode/g-code.html#gcode:g33) uses travel per revolution. With axial lead L and spindle speed S, |VZ| = L S / 60. Multiply by |ΔR/ΔZ| for |VX|. Compare the vector magnitude separately. Tap reversal requests both spindle directions. Right-hand forward and left-hand reverse are estimates only. Joint limits, acceleration, entry distance, tracking and overrides require independent evidence. Never infer a runtime fault from the configured values.

## Manual tool changes and park

The project stores an optional work-coordinate default, overrides and an independent final park. The editor uses diameter X and Z. The domain stores Z and radius in mm. Resolve adjacent T-number changes after planning so early face finishing can visit the same pair twice. Key overrides by receiving operation ID, change ordinal within it and both T numbers. Reject stale assignments. Preserve these references through renumbering and namespace them on append. Rebuild transfers when detaching motions.

For a configured change, route out with the old tool and back with the new one. Check both axis orders against chronological stock, preferring Z first outbound and X first inbound. Reject when neither clears. Axial tool travel checks the opposite wall as well. Include stopped-spindle travel in the same history, replay, listing and setup as cutting moves. The post verifier checks tool, speed, offset selection and assumed positions against movement boundaries. Opaque blocks break continuity. Never infer movement across a manual swap or from an unknown position to park.

## Setup reminder

The optional job-level chuck face is a signed work Z. The destination setup owns it on append. Unset is distinct from Z0. The stock rear never supplies a default. For each tool and operation, minimize anchor Z over the complete recorded path, testing the negative Z extremum on each directed arc. Add the rear axial extent of the modeled insert and bar or use the axial tip. Subtract the face location. Report signed gaps below .125 in (3.175 mm), treating differences within 1e-10 mm of the boundary as equality. This calculation uses no additional stock Booleans.

The guides do not change automatic fit. Very distant guides may be outside the scene. This axial reminder includes feeds, rapids and the nominal synchronized paths. It excludes unrecorded transitions and custom code and makes no radial distinction between an open spindle and a jaw. A warning never changes a path or inhibits generation.

## Events and block recovery

Structured pauses and coolant requests are a closed set of dimensionless events. Each event must match its exact command and cannot carry custom recovery fields. The listing records them as comments. Handwritten coolant commands retain unknown effects because [LinuxCNC coolant outputs can be wired to other functions](https://linuxcnc.org/docs/2.9/html/gcode/m-code.html). Ordinary comments and standalone M0/M1 pauses preserve stock. Python-style active comments require recovery. [LinuxCNC comment behavior](https://linuxcnc.org/docs/2.9/html/gcode/overview.html) includes active comments. The editor never runs them or expands O-words.

A raw block retains its authoring units. A unit mismatch leaves it inactive until explicit review. Editing text in the mismatched editor clears unit confirmation. Text edits clear the recovery declaration. Duplicating a routine creates an independent occurrence without a confirmed pose or stock declaration. An unknown block clears the incoming pose and material confidence. To continue, supply modes, a controlled X diameter and Z, and a conservative stock envelope. The editor defaults to the setup blank when confirming a new declaration. A previously declared envelope must lie inside the blank.

For operator-declared removal only, keep the known incoming section unchanged and require the same pose and mode confirmation. This cannot recover previously unknown stock. Subsequent checks can conservatively reject travel through material actually removed by the routine. A repeated routine does not subtract assumed material. Replay retains its own incoming envelope. The setup sheet distinguishes operator declarations from measured results.

## Detach to Quick Moves

Generation records the start and stop stroke indexes for each operation, including empty ranges. These indexes belong to that result alone. The desktop requires a current successful generation before conversion. It uses the kernel paths translated to controlled coordinates before formatting. Each contiguous run of identical T number, feed and RPM becomes one independently editable operation. The first point is a start assumption. All subsequent positions are explicit, including approach, links, return, pecks and arc centers. Air-only feeds retain their restriction. Older Quick Moves without an air-only field keep their original cutting permission.

Detaching replaces the selected operation in one undo step. It retains its profile and selected zones. The operator accepts manual cutting authority in those zones in place of automatic intermediate leave, finish edge selection and cutting schedules. The setup sheet flags fixed coordinates. Regeneration checks the revised moves against current chronological material, zone boundaries and actual tooling. Quick Moves infer no finish coverage. A shared tool number still requires continuous positions. Changing a tool, moving a group or narrowing a zone can invalidate a path.

Profile, groove, relief, spot and drill are eligible. G83 becomes its explicit reference sequence. Axial moves must remain on center, linear and within reach. Reaming retains its pilot requirement, parting retains its terminal constraint and threading and tapping retain their synchronization contracts. These operations cannot be detached. Blocks, existing Quick Moves and operations with no motion are also excluded.

## Coordinate precision in the editor

Profile and Quick Move cells keep the original coordinate alongside the displayed value. Applying an unchanged row preserves both components. Editing X parses a new diameter and leaves Z untouched. The stored values travel with the cells when earlier rows are removed. The desktop round-trip test opens every stock, tool, profile and operation editor across the saved example jobs and checks the entire project for changes.

## Profiled grooves

Use Groove or Relief with a closed nonrectangular section. The selected zone needs a single straight opening. On OD and ID the opening runs along Z. On a face groove it runs across physical radius. A return segment closes the opening. The solver constructs the permitted blade-anchor region with the reflected mounted tool against offset floors and flanks. Actual motion still has to pass the chronological insert, holder and opposite-wall checks. Parting keeps its rectangular kerf.

- **Progressive or staggered** places stations by blade spacing. Each plunge stops on the accessible compensated boundary. Full retract and chip breaks use the remaining material in that blade sweep.
- **Follow rough profile** removes steps after plunges and requires lateral capability. A positive peck also limits the thickness of the cleanup band. If exceeded, review spacing, blade selection or traverse roughing. Disabling cleanup can leave steps much thicker than the nominal finishing allowance.
- **Traverse** with a positive peck uses intermediate cross cuts before following the compensated shape. A zero peck requests one profile pass. Repeated finish patterns retain these settings.
- **Continuous** follows the reachable profile from one lip to the other. **Split** starts at both lips and divides the compensated path at the middle station, preserving arcs. **Separate** requires a distinct flat between the walls.
- **Walls only** protects the shared floor leave. **Floor only** traverses the central flat inset from both tangencies by the shared leave. The whole blade must fit. Use Inspect to review remaining blends.
- A wide blade can enter an opening without reaching the bottom. Full finish requests with residual stock are flagged in the status bar and setup. Check the section before choosing a narrower tool or another operation. Re-entrant anchor paths and ambiguous openings require separate zones or a revised setup.

### Tangent construction and curved corners

[Profile actions](src/turning/geometry.py) keep fixed-end interpolation separate from corner trimming. The [kernel adapter](src/turning/kernel.py) uses GC_MakeArcOfCircle with the directed incoming tangent or with the reversed outgoing tangent and reversed result. Preserve major arcs. Validate each choice in the closed profile including divisions before presenting it. Save the center and direction using the existing schema.

For a round against one or two circles, solve support tangencies with GccAna_Circ2d2TanRad. Reject extension contacts, reversed tangents, wrong radii and sweeps over half a turn. Require one distinct local solution. A chamfer uses arclength on the finite source edges. Geometry acceptance is separate from mounted tool access. Exercise the [construction tests](tests/test_tangency.py) and the desktop picker before changing the shared finite-curve parameter calculation.

### Measuring remaining sections

[Section measurements](src/turning/remaining.py) read the Boolean intersection of the target and the chronological stock at operation end. Sort faces from the front or outside. The index belongs only to the displayed snapshot. It grants no permission and must never be persisted as a geometry reference.

For grooves and reliefs, resolve the selected windows with the planner's frame and straight opening rule. Compare the full analytic extent of each residual face with its own aperture. Show the greatest extension and direction and report the other side when both are present. This is a projection. An extension does not prove inaccessibility to all tools, and zero extension cannot establish completion. Full-finish warnings continue to use actual remaining faces. Inspection also covers intentional stock left between operations.

### Effective project revision

Pass a complete immutable job to the planner. A caller using the optional clearance argument gets a new job snapshot on the result. Save and hash that snapshot to reproduce the review. The original stays unchanged. The builder derives clearances from the result's job alone.

The project writer and planner share the closed field and domain checks. Validate before blank construction to catch mutable collections, fractional counts, booleans masquerading as numbers and nonfinite dimensions in direct calls. Oversized integers in length fields produce a field-specific error. Geometry, mount and access checks follow separately.

### Template preview

The [chooser](src/turning/desktop/templates.py) builds the same immutable examples used for editing. Search includes names, tool numbers and operations. Prefer name matches, then use the best matching operation for the drawing. The [shared preview](src/turning/desktop/scene.py) renders the authored target on the original stock. A thread adds its ideal section. No planning or stock replay runs while browsing. Confirming returns the displayed job to the existing machine-defaults review and undoable revision path.

### OD and ID finish timing

The [shared finish code](src/turning/finish.py) resolves selected spans before separating the radial face prefix at its compensated Z. An adjacent constant-contact connector stays on the subsequent profile. A gap between selected edges requires separate verified approaches. Without a selected face, early timing does not introduce any face finish. The complete face-only window stays on its own schedule.

One function supplies one-based finish levels to outside, bore, recess and blade planners. Divide the physical leave equally across the programmed finish count and repeat the zero-leave level for every spring pass. For an early face, complete that schedule before profile roughing. After roughing, complete the same schedule on the profile. Face cuts that are deliberate finish or spring strokes remain mandatory even at zero removal. Every pass still requires verified motion through the current stock.

## Independent synchronized replay

Assign every stroke to its authored operation by contiguous index ranges. Treat stroke keys as extra schedule checks. Exclude explicit transfer legs. For each thread start, derive each required radial depth from the pass ordinal, pass count and selected equal-depth or square-root schedule. Cap progress at one for spring strokes. Verify the requested tool number, mounted insert and spindle speed before comparing the decoded tool center with the nominal crest.

For signed diameter taper t, put s = t/2. At Z, the nominal crest radius is D/2 + s × (Zstart − Z). Project the center-to-crest radial separation onto the outward normal by dividing by √(1 + s²), reversing the sign on ID work. Subtract that separation from nose radius and multiply by √(1 + s²) to recover radial infeed. Both drive endpoints must agree with requested depth within 0.0001 mm. The error between them is affine because the decoded drive is straight and the crest is linear in Z. Phase, extent, pullout, interference and subsequent nominal-stock replay remain separate checks.

For a rigid tap, compare both decoded legs with X0, home at stock front plus clearance and reversal at the selected zone bottom plus the requested reserve. Check the tap body, speed, hand and pitch against the original job even when the motion record and the formatted listing agree. Retain the conservative overtravel check. No change to target qualification.

## Face-grooving tools

[Sandvik Coromant’s face grooving guide](https://www.sandvik.coromant.com/en-us/knowledge/parting-and-grooving/face-grooving) distinguishes first-cut range from cutting depth and holder curvature. Our fields are an operator-declared interval on physical blade center diameter. No particular vendor datum is assumed. For width w the outer and inner edge diameters are center diameter plus and minus w. Q determines the control point only.

For each distinct tool and connected opening in one face groove or relief operation, inspect the chronological stroke records until a command removes material. Use the minimum and maximum blade center diameter over that command, including interior arc extrema. Check both against the supplied interval. Report a failed comparison with the T number, opening, units, stock before contact, removed section, insert and curve. Do not reorder cuts or move the entry automatically. The check is conservative for finishing an existing recess or starting on a varying diameter. This is a range check only. It cannot detect curved shank interference during widening or deeper re-entry. A full 3D holder model is outside this planar check.

Empty limits remain absent in serialized snapshots, projects and tool signatures. A single bound, reversed interval or minimum smaller than the blade width is invalid. A configured range travels with the program definition. A mismatch with another catalog remains advisory.

## Rest facing and OD stations

For combined OD or piloted ID work, take the maximum Z of current stock intersected with the authorized region at operation entry. Schedule the face from that material front to the authored face plus one normal allowance. Freeze the grid for the stage. Use the original stock front for clearance. The two references can differ after an earlier pass or an independent preparation operation. Remove empty rough strokes before tool-change routing. Preserve finish strokes and spring passes even at zero removal. Setup reports the measured start, target, scheduled level count and retained cuts, or the reason to skip.

For a faced OD, re-intersect stock with the roughing mask after facing and any early finish. Z levels start at the largest remaining physical radius. X levels start at the actual remaining front. The nose correction translates stations to the tool anchor. Neither shifts the material datum to the finished face. At a coincident terminal radial shoulder, follow only contiguous straight segments back to the first tangency or obstruction. A depth increment describes spacing in the controlling direction. Adjacent nose sweeps can overlap and a single removal section can span more than one station interval. All checks against actual global stock and stage permission still apply.

## Intersecting operations in Inspect

Select the later operation to see pink spans where its cut removed part of an earlier selected contour. The number beside the source name identifies the earlier operation in program order. Length is measured along the physical section, including actual arcs. An intentional relief is a common example. This is an inspection aid and does not constrain operation order.

Only selected contour edges coinciding with a stock boundary at the end of a profile, relief or groove with finishing enabled are tracked. A span must still be on the incoming boundary and be missing after the new cut. Isolated point contact has no length. Coincident definitions may name the same span twice under different operations. These lengths should not be summed across source operations. Unknown or operator-redeclared stock clears prior comparisons. Plain pauses preserve them. Parting is excluded.

Wall check denotes a change in the number of planar stock faces. Verify the section visually. It does not determine physical attachment, rigidity or minimum wall thickness. Overlap views apply to successful generation only and never modify removal permission, posted motion, replay or the setup sheet.

## Repeat boring and narrow corner stock

Use the incoming stock and the current allowance mask after facing to set the longitudinal roughing grid. Keep clearance based on the entry geometry. On an ID entrance blend the outermost Z-cut station is limited by the remaining radial extent as well as the compensated profile. A previous finish can remove the entire wide end of the entrance. The operator's fixed DOC still applies up to the last smaller step.

For a circular button, a center that touches remaining stock must lie within one nose radius of it. If all such centers lie in the protected region expanded by allowance plus nose radius, there is no positive-area cut at that stage. Skip profile roughing, record the reason in Setup, preserve the residual in Inspect and run requested finish passes. A failed geometric proof falls back to ordinary stroke validation. Other insert forms never use this disk-only shortcut. The check cannot certify that a candidate is safe to reach. Each actual stroke still requires complete insert and modeled holder checks.

## Local travel between recess cuts

For successive X stations or successive straight Z strokes within one toolpath, retain both the completed withdrawal from the first cut and the entry into the next one. A level can contain several strokes. The planner considers only the intervening axial return and positioning rapids at a common clearance diameter. For ID cuts it can also remove a front reset to centerline and its exact reversal. It checks the tool, stage settings, unchanged stock and motion types. It tests the direct axial rapid on the stock after the preceding cut with no material removal permitted. Matching endpoints require no movement. A rejected candidate leaves the original route intact.

Compare OD and ID recess templates with five counted Z levels or 25 X stations and cleanup. Watch the link highlight under Section. The cut along a shoulder, a feed return through a tight opening, chip pauses and the final return are retained. A protected land still separates the two cutting strokes even when the tool can pass over the land at clearance.

## Recess exits at an overhanging rear wall

In either recess template change V7 from Z−22 to Z−19 while keeping the floor endpoint at Z−22. In Z roughing the original straight withdrawal can intersect the protected slope. If withdrawal or the final return is rejected, the planner projects the reflected tool obstacles across the full radial withdrawal strip and searches along the cut from its end back toward its entry. Each candidate uses the clearance cushion from the obstruction. Openings narrower than twice that cushion are passed over in favor of another route. The last option retraces both the axial cut and the original entry at feed.

Every attempt starts from the same pre-stroke stock. Both return legs have zero removal authority and the tool must also clear the trip home. The first rejection remains visible if all attempts fail. Entry and cutting failures do not trigger exit retries. No changes to cutting direction, additional cut, or rapid shortcut are implied. The setup sheet gives the programmed Z station for these feed returns.

A front pocket wall may taper inward or follow an arc. Where the selected front ends at one vertex, identify the physical wall by positive-length contour overlap and a longitudinal construction return toward the rear. Test the radial direction against OD or ID. A shared vertex on its own is insufficient. To compare the taper, open OD or ID recesses and change V0 from Z−3 to Z−1.5 while keeping V1 at Z−3.

## Axial depth review

For Spot, Drill and Ream, Setup and Inspect use the deepest programmed tool point. Gold in Inspect follows the tool from that point to its full radius, including any portion outside the stock. Each stage reports signed Z in the job units. A point passing the rear of the blank does not imply that the full diameter has passed it. The distances refer to tool geometry. No physical depth measurement or hole size verification is implied.

Open Spot, drill and ream. The 90° spot reaches Z−1.5, with full tool diameter still ahead of the stock at Z1.5. The Ø9.5 drill reaches tip Z−24, full diameter Z−21.1459121. The flat reamer has both positions at Z−18. Explicit 5 mm pecks begin at the blank front and reach Z−5 on the first feed. The example G83 draft starts from R0.635 and first feeds to Z−4.365. Counts show how many feed strokes actually removed material in the chronological model. A repeat in an already cleared hole retains its programmed motion and reports no removal.

## Canceling and closing

Cancel requests a cooperative stop. The worker checks between material transactions, kernel booleans, offsets, posting and replay steps. It never interrupts a running native call or publishes an incomplete review. Editing the project, including undo or redo, invalidates any generation already in progress even if the same values are restored. Wait for Generate to become available and regenerate the current revision.

Closing during generation requests cancellation and resumes the normal close flow after the thread finishes. Unsaved changes still require confirmation. Declining that prompt retains the project. Cancellation checks are scoped to the requesting worker. Other windows and independent headless calculations retain their own state.

## Project file identity

Ctrl+S uses the active document. On the first save it opens Save as. Ctrl+Shift+S selects a new destination. The title shows the active filename and an asterisk when the project differs from its last save. Starting from a template or New opens an unbound document. Undo and redo restore the corresponding document and its latest destination. Save as redirects subsequent Ctrl+S for every revision of that document. Appending stays within the current document.

Before replacing a bound project, the writer checks the last loaded or saved file digest and stops on an outside change, missing file or replacement symlink. Use Save as with a fresh name to preserve both copies. File content is staged alongside the destination before atomic replacement. This detects ordinary external edits, including changes synchronized from another PC, but does not lock another editor out between comparison and replacement. Machine defaults and connected tool snapshots remain protected. Saving a project alone leaves an up-to-date review intact.

## Installed offline comparison

Run `turning-check --templates --record pc.json` in a clean environment to generate and replay all bundled jobs in millimeters and inches. The CLI, desktop template browser and research script use one registry. The CLI needs no Qt installation unless `--qt` or `--desktop` is requested. Add `--desktop` for the installed Qt journal run. Add `--wheel <wheel>` to verify installed files against a particular package. The check writes to a new JSON path only, streams case names on stderr, and prints a compact summary on stdout when recording to disk.

With a self-contained INI copy, include `--ini lathe-copy.ini --linuxcnc-version 2.9.10` using the operator-observed version. Omit the version for unknown. The record includes a digest of the supplied bytes, native linear units and the explicit rates available to the parser. No INI paths, offsets, catalog entries or project names from the PC are collected automatically. The version is operator input. It does not prove the installed controller version. No settings are applied and these rates do not alter the template jobs.

Replace `--templates` with `--compare-templates evidence/template-boundaries.json` for a repository reference or `--compare-templates pc.json` for the previous run. Case membership, project and draft digests, move and checkpoint counts, and stated limitations must agree. Both observed and reference bounds must independently pass. Maximum permitted path bound is 0.0001 mm and maximum diameter bound is 0.001 mm. Numerical bounds are recorded individually because independent runs can differ in the last floating-point digits. These consistency checks do not prove drawing or physical accuracy. Check `limited_cases` for nominal thread and tap treatment.

Exit 0 indicates completed requested offline checks. A template mismatch returns 1 with differences retained in the output. An invalid reference or unsupported INI is an error. A record with known differences cannot become a comparison baseline. Compare the application source digest, dependency versions, OS, INI digest and wheel verification separately. A match does not grant machine capabilities or replace native interpretation or physical checks.

On pushes that already trigger Offline gates, the marker `[template audit]` in the head commit message adds the complete comparison to the 3.13 Trixie job only. This optional step uses the installed wheel and checked-in template reference. Routine pushes still exercise the template registry and comparison failures without duplicating all replay work.

## Saved project evidence

The additive `review_only` boolean on `turning-offline-review-1` records whether the regenerated listing contains only review comments. The older `setup_only` flag describes the report format. Either format can describe simulated work. Treat a missing flag in historical evidence as unknown. A matching file conveys no execution permission. In `research/saved_reviews.py` the harness supplies a synthetic comments-only companion for these cases and checks the flag.

For a project already generated with an imported INI, run the following from the installation that made the report. Supply a new record filename and the original self-contained INI copy. Keep records local because they include rates, tool numbers and file digests.

```text
turning-review part.json review.txt --check --check-ngc --machine bench.json --ini bench.ini --record part-check.json --wheel dist/turning_cam-0.1.0a1-py3-none-any.whl
```

Add `--setup-only` for a standalone setup sheet. Supply `--catalog tools.json` if the original included a catalog. The wheel option compares installed source and package metadata with the given archive. Without it the record still identifies the source tree and runtime, but carries no wheel digest.

The check regenerates from the project, verifies the review text and the exact guarded companion NGC, and compares target name, work change and park defaults, imported limits and the INI digest. Individual change overrides stay in the project. Any discrepancy prevents a record. File digests are compared again before writing. Keep the inputs stable throughout the run. The output includes the actual file digests along with normalized project and draft identities from replay. The INI version label comes from the saved defaults. There is no controller version discovery or HAL inspection.

Read the toolpaths in order. A row with zero strokes excluding transfers is not evidence for a cut. Check rate warnings separately, including unknown limits in the INI record. Rate units are rpm for spindle and mm/s for linear motion. Read replay limitations before interpreting the boundary figures. A nominal thread, tap or unknown block effect cannot prove final stock. The record leaves native replay, physical qualification and owner acceptance open.

To reproduce the synthetic checks from a checkout using the installed wheel, run the command below. Omit the template filters for every bundled example. Select `--unit IN` or `--unit MM` for one program mask. The temporary INI uses inch machine limits in both cases.

```text
python -I research/saved_reviews.py dist/turning_cam-0.1.0a1-py3-none-any.whl --template "Face and bore" --template "Twin start"
```

## Indexed entry experiment

[Fixed G33 tests](tests/test_native_thread.py) and [guest observations](evidence/debian13-g33.json) cover two starts on a cylinder and three on a taper. All usable spans run from Z0 to Z−22 mm. Each start crosses the same diameter at Z0. Only the hypothetical air-side travel varies. The production planner keeps a common entry plane with explicit angular phase.

The probes model an index at least 6.35 mm ahead of the face. The first start has a whole number of leads to reach Z0. The remaining starts add whole pitches in spindle order to register at 180° or 120° intervals at that same datum. These extensions have no mounted tool or clearance proof. Never apply them automatically.

[LinuxCNC 2.9 G33](https://linuxcnc.org/docs/2.9/html/gcode/g-code.html#gcode:g33) defines K along the drive. The comparator derives ideal turns from callback geometry and formatted source K. It checks the standalone interpreter's rounded K separately. Only initial registration wraps at a whole revolution. The checks at drive end and pullout end preserve accumulated error.

Both G33 blocks produced their own start and stop synchronization calls. The [LinuxCNC 2.9.10 trajectory planner](https://github.com/LinuxCNC/linuxcnc/blob/v2.9.10/src/emc/tp/tp.c) keeps spindle state beyond what these callbacks report. Verify actual index behavior, acceleration, signed phase at the datum on every pass, continuous pullout and the entire approach before any target qualification.

For negative-Z threading the guarded draft assumes forward M3 for right-hand threads and reverse M4 for left-hand threads. The post reads the synchronized stroke including when its first move is radial. Verification independently reads the authored hand and operation stroke ranges. Check mounting and machine direction separately.

### Offline failure reduction

The reducer reads a saved revision using the ordinary project loader. It records only a planner rejection or a first failed move during the decoded stock replay. A validation error, an unsupported post, a listing verification error before replay and final aggregate checks outside a move do not qualify. The command never submits commands to an interpreter or controller.

Redaction preserves sorted ID ordering for division side keys. A raw block becomes a placeholder in the same event, opaque or unit-conflict category. The original names, handwritten code, target, limits and chuck location are excluded. Structured events and physical setup coordinates remain. Delete trailing operations first, try the isolated operation, then remove one operation at a time until no single deletion succeeds. Discard unused profiles, tools and change overrides when that preserves the failure. This gives a local minimum by operation deletion. Geometry within retained profiles stays intact. Each candidate passes through the saved file format. A final fresh run must agree before writing.

The comparison preserves the operation, stage, tool, motion, reason and available physical geometry. Absolute move and line numbers, progress counts and prior maxima can shift as operations disappear. For a decoded resweep the record carries separate planned and actual input sections, expected output, observed output if the transaction completed, failed motion bound, whole-listing path bound, prior certified boundary bound and the failing stroke's line map through the first failed move. All dimensions in the sections are physical Z and radius in mm. A missing output means the move failed before producing it. A failed stock certificate gives no certified maximum for that state. A planner rejection has no replay or posted deviation.

Check mode validates the reduced file digest and repeats the full saved failure comparison, including the line map. It deliberately permits checking on another installation. It does not authenticate provenance, prove a fix or establish a machine qualification.

### Reusing unchanged operations

The desktop worker retains the raw plan from one successful generation in memory. Each operation boundary stores the actual section, restoration barrier, pose and lengths of the motion, event and reporting sequences. A barrier without known material survives even when the operation emits no stroke. Only the last matching boundary is restored. Earlier histories are slices of a single sequence, avoiding a copy of the full motion history at every boundary.

Validate every input again. Compare the complete serialized job settings, each ordered operation and the full referenced geometry and tools. This includes edge roles and lengths, overrides within the operation, speeds, recovery declarations and identifiers. After the first mismatch, plan every following operation again. Tool-change stations, individual change overrides and park are excluded from cutting identities because the transfer planner runs again over the whole sequence. The desktop always constructs a fresh listing, verifies it, replays it from original stock and prepares fresh inspection records. The cache never enters a saved job or the independent report regeneration command.

Cancellation, stale results and failed checks cannot replace the previous successful revision. Switching documents clears it. Operation planning errors can still show earlier completed sections, subject to transfer checks. Those partial results do not enter the cache. See [the comparison](research/resume.py) and [invalidation tests](tests/test_prefix.py).

## Edit and Generate timing

Run the following in a checkout with a desktop wheel installed. The default uses the center work and manual change bushing fixtures. Pass `--case center` or `--case bushing` to isolate one. Fewer than 20 samples omit the 95th percentile.

```text
python -I research/regeneration.py --samples 20
```

On Linux add `--memory` to record the process resident set and high water mark in KiB from procfs after the initial run and each pair of edits. Both windows share the process. The first pair also initializes the second window. Later fixtures inherit the same process and its high water mark. Compare trends under similar load, including after warmup. A short series cannot determine leak freedom.

The offscreen Qt run changes the last toolpath's finish rpm. It alternates which window goes first for each edit. One starts without a planning prefix, the other retains the preceding revision. Both do a full draft verification and stock replay. Timings start after the edit and cover Generate through a synchronous preview grab. They exclude startup, edit interaction, comparison and disk export. Publication time covers the desktop result handler. The longest gap includes the endpoints of each Generate interval and intervening 16 ms Qt timer ticks. This measures event loop responsiveness, including scheduling delays. It is not a prediction of machine timing.

The comparison checks reused counts, exact stroke ranges, stroke data, displayed listing, replay evidence and setup text. It compares before, after and removed stock boundaries at every movement. A changed path, air classification, unmatched boundary or ignored rpm edit fails the run. The reported maximum boundary distance is in physical radius and Z.

Stock processing still checks every commanded sweep. When the stock engine returns the very same section object, the removal record can hold a fresh empty OCCT compound. A different object always takes the geometric difference path even when its area appears unchanged. Within each separate pass over planned and replayed stock, contiguous identical objects need one tolerance scan. Those measurements are never transferred between passes or revisions.


## Debian 13 offline kit

Build on a connected Debian 13 amd64 development host with Python 3.13 in a clean private build environment. Use an empty wheel directory and a new archive name.

```sh
/usr/bin/python3 -m venv .venv-package
export SOURCE_DATE_EPOCH="$(git show -s --format=%ct HEAD)"
.venv-package/bin/python -m pip install setuptools==84.2.1
.venv-package/bin/python -m pip wheel --no-build-isolation -w dist/trixie '.[desktop]'
.venv-package/bin/python -I deploy/bundle.py dist/trixie dist/Turning-CAM-Debian13.zip
```

For a repeat build use two clean copies of the same commit, the same commit epoch, Python 3.13.5 and pip 25.1.1. Compare ZIP bytes with `cmp`. The packager normalizes ZIP timestamps and file modes. See [Debian rehearsal](QUALIFICATION.md#debian-rehearsal) for the tested inputs.

From an X11 session run `python3 -I research/rehearse_kit.py dist/Turning-CAM-Debian13.zip` on a trusted local build with its checksum alongside. This runs the installer in a temporary home, tests failed installation and rollback and removes both releases on exit. It executes kit code with your permissions. A checksum supplied alongside an unknown kit cannot establish trust.

The packager checks the four dependency wheel hashes and includes the unchanged wheels, installer, instructions and hash manifest. Review the hashes when updating dependencies. Distribute the archive checksum separately. On the target, follow [the kit instructions](deploy/debian13/README.md). The install step uses no package index and does not install apt dependencies.

Run `python3 -I research/kit_inventory.py dist/Turning-CAM-Debian13.zip` to record a trusted kit for rights and dependency review. Save the JSON with the build evidence. The script compares the supplied ZIP digest, manifest, wheel hashes and wheel set. It reads package metadata and scans each wheel member for ELF magic without importing it. Allow temporary disk space for the largest wheel. Check the four upstream hashes independently against `deploy/bundle.py`. Review the actual terms, bundled native dependencies, source lineage, notices and system prerequisites separately before distribution.

For compatibility checks, launch from an ordinary desktop terminal with foreign overrides. This must select the kit's own Qt plugins and print a successful journal review with xcb. Check the recorded Qt version, plugin path, Python prefix and source ID. See [Qt plugin deployment](https://doc.qt.io/qt-6/deployment-plugins.html) and [Python virtual environments](https://docs.python.org/3.13/library/venv.html).

```sh
QT_API=pyqt6 QT_QPA_PLATFORM=invalid QT_PLUGIN_PATH=/foreign \
QT_QPA_PLATFORM_PLUGIN_PATH=/foreign PYTHONPATH=/foreign LD_LIBRARY_PATH=/foreign \
"$HOME/.local/share/turning-cam/current/launch" --check-display
```

Do not activate a CAM environment in the LinuxCNC command owner. Use an absolute executable path and a separate project path argument. Do not use the GUI interpreter for LinuxCNC or HAL.
