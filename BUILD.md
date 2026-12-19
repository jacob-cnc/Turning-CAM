# Offline development

Windows, Python 3.11 x64. From the checkout run the following in PowerShell.

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install -e ".[desktop,dev]"
.venv/Scripts/python -I -m turning.environment --qt
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m ruff check src tests
```

On Debian use python3 -m venv .venv, then .venv/bin/python. For headless use omit desktop and --qt. The proposed workflow in offline-ci.yml.example uses isolated installs. GitHub requires workflow permission to activate it. Do not add a sibling project to PYTHONPATH. The initial desktop choice is PySide6 Essentials to keep a small Qt 6 dependency and allow a clean frontend port. Existing PyQt bindings are outside the boundary. Record native and Qt redistribution terms before packaging installers.

Launch with `.venv/Scripts/python -m turning.desktop.app` or `turning-cam` after installing the desktop extra. The full test suite uses that extra. F5 generates a journal review. Right-click a tree item to duplicate or modify it. Playback runs at constant physical distance per preview second, independent of spindle speed. Cancel discards an in-progress result when the kernel returns. The draft listing is for inspection only.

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

P8 · 68 tests pass. Same .137 inch radial span on a shortened taper ending in a shoulder. Remaining section including leave in mm² for A 7.236568, experimental B 3.469615, C 3.466154, D 3.466154. C and D match below 1e-7 mm² symmetric difference. The one-level taper exit stays off. R6 convex trim with R2 tool verified against protected offsets. Bounded cleanup compares removed stock with normal band. Count requests approval for excess. Full comparison across interruptions and other shapes remains open.

P9 · 75 tests pass. Generated stepped.json has 191 movements. Finished section 296.840973355 mm² with ten arcs and zero symmetric difference at kernel resolution against supplied stock. Whole stock 487.375309649 mm². The generated bore withdrawal removes an extra 0.053880921 mm² entirely in Z -37 to -36.8 and R5 to R5.6 outside the part. ID groove first matches. Explicit 5 and 6 mm pecks in both units pass including return coordinates. Native G83 remains disabled. Rectangular blade plunges and flat reaming only. New alpha fields require regenerated fixtures.

P10 · Nine focused thread and desktop tests passed. Twin start intent is checked at a common datum with separate entry, distance-along-drive-line lead, equal depth or square-root passes, spring and pullout. Nominal stock remains unchanged. The overlay is an ideal flat-root section from entered dimensions. It is not a standards gauge. SYNC annotations are comments only. Phase, handedness, pullout timing, tapping and live diagnostics remain unqualified. See LinuxCNC stable G33 documentation.

P11 · Six targeted manual and desktop tests pass. Includes explicit controlled-point sweeps, repeated events, unknown-state barriers, confirmed conservative recovery, inactive mixed-unit drafts, setup-compatible append with fresh IDs, collision refusal and advisory import. Freeform blocks remain review text. No controller writes. Sync diagnostic distinguishes axis tracking evidence from generic failure.

P12 · Reinstalled a rebuilt 0.1.0a1 wheel into a separate Windows Python 3.11.9 environment. Qt 6.12.1 offscreen, OCCT semicircle, 191-motion report and all 86 tests passed with isolated Python. Screenshot in examples/desktop.png. See QUALIFICATION.md for release blockers. No hardware or controller activity.

E8 follow-up. Rebuilt Windows wheel with 91 tests passing in the separate install. The stepped bushing's computed continuous formatting bound was 1.062e-14 mm in metric and 1.318e-11 mm in inches. Both formatted programs reproduced the final stock at OCCT resolution. The checks and their limitations are described in QUALIFICATION.md. Wheel availability checked on PyPI for Linux x86-64 CPython 3.11 and 3.13. Execution on Debian remains open.

## Tool snapshots

Right-click a program tool to save a fresh catalog file or pull one reviewed definition. The operator chooses what to put into a machine-specific Git repository and when to synchronize it. Files use physical millimeters independent of the project. Import compares direct T numbers, refuses occupied destinations and never edits offsets. To update a snapshot, preserve the original and review the difference in version control. See [sample catalog](examples/tools.json).

Two editable presets use the specific published IC, angle and corner radius from [CNMG 12 04 08-MF 2220](https://www.sandvik.coromant.com/en-gb/product-details?c=CNMG+12+04+08-MF++++2220&m=7231325) and [DCMT 11 T3 04-UM 235](https://www.sandvik.coromant.com/en-gb/product-details?c=DCMT11T304-UM235). Check the actual insert, mount angle, Q, reach and measured usable lengths. A designation cannot establish those measurements.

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

When a stock transaction raises Rejected, its diagnostic retains the uncommitted stock at the start of the innermost failed subsegment, mounted insert, attempted motion and conflict shape. A known noncutting edge is highlighted separately. In a failed search for finish entry, the displayed attempt is the first failure. The operator can inspect a rejected candidate but cannot export it. The shown insert is at segment start and does not claim a time of first contact. An operation rejected before constructing a motion shows entry stock when known. Unknown stock stays unknown. No residual is invented for operations without a modeled target.

Test the journal by finishing only B → C on the face cap and following with a land-only operation. Inspect reports residual bounds Ø.250–.375 in, Z0 to .005 after the cap. The attempted subsequent OD cut intersects a portion of that material outside the selected land. Focus area enlarges the witness. The test suite checks failed transactions, bar interference after successful subsegments, display state on undo and re-generation, and clearing the report and playback on cancel. No machine assumptions are changed by this display.

P7 · Radial roughing of bounded recesses. X stations progress toward negative Z from the incoming material limits clipped by both walls, the stage leave and nose radius. The entry plunge can engage the full insert width. Fixed physical DOC is the axial increment after that entry. Equal count includes the first and last stations. Skip air strokes without redistributing the grid. The two templates run from Z−3.527 to −21.473 with .6 mm spacing and a final .546 mm increment. The 0.4 mm button needs at least 24 stations to avoid a gap between tracks.

Classify intervals on a radial ray using the reflected mounted tool and protected stock including opposite-wall protection for ID. Query analytic arcs by a quarter turn in section coordinates. Stop at the first occupied interval and allow a verified tangent. The X return follows the same track at feed with zero removal authority. Each stroke still has to pass chronological stock checks. An air-only stage with remaining target material and no accessible plunge is rejected. The finish stage and optional bounded cleanup use the same original offset geometry as Z. This stage does not search for an indirect route behind an obstruction. Recess contour roughing remains separate work.
