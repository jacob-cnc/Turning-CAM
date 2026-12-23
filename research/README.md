# Roughing pilot

**Keep Z roughing with cleanup as the normal choice.** For counted Z passes, cleanup occupies the last level. The fixed DOC taper below needs an additional cleanup stroke. A one-layer follow helped on the full taper and its interrupted counterpart. Keep it behind the existing trial flag. Fixed DOC contour levels need the same whole-cut band test as cleanup. Do not remove that test for speed.

From an editable development installation, run `python -m pytest research` and `python -m research.pilot` from the repository root. The second command replaces [the 72-row report](../evidence/roughing-pilot.json). An audit error now stops the run before the report is written. A planner rejection still gets a row with its reason. The research package stays outside the installed application. No controller is used.

To compare a wheel without writing evidence, run `python -I -m pytest -q research/compare_pilot.py` from the root after installing the wheel with the dev extra. This checks all 72 case keys, rejection reasons, exact counts, advisory locations and numeric measurements within 1e-7 of the recorded values in their respective units. Planning time varies by machine and is excluded. Unauthorized removal and missing protected material must still be zero. The default pytest suite includes the short research tests on all offline workflow runs. Run the longer comparison separately when reviewing roughing changes.

## Full taper

Use the .137 inch radial depth, .250 land and .798 total length in chapter 1. Start from an already faced front, with the rough target including all leave. A mounted .8 mm radius CNMG replaces the pencil example's point cutter. Physical DOC is .050 inch followed by the smaller final step. Use the same entry clearance, home and .12 mm/rev at 600 rpm. Feed includes entry and feed withdrawal. Every stroke on this OD fixture returns to its starting anchor.

| Strategy | Returns | Feed mm | Rapid mm | Engaged mm | Feed s | Motion s | Excess mm² |
|---|---:|---:|---:|---:|---:|---:|---:|
| A · staircase | 3 | 44.853 | 52.473 | 34.833 | 37.38 | 39.48 | 6.188950 |
| B · short exits | 3 | 50.985 | 70.511 | 48.002 | 42.49 | 45.31 | .000394 |
| C · separate cleanup | 4 | 67.344 | 80.959 | 49.082 | 56.12 | 59.36 | .000394 |
| D · parallel contours | 4 | 69.610 | 89.445 | 65.107 | 58.01 | 61.59 | .000394 |

A leaves the taper stepped. B, C and D reach matching sections, including the small corner inaccessible to this nose. B saves 16.36 mm of feed and 10.45 mm of rapid versus C. The insert at the first D level cannot reach a small corner at the land transition. The second level would remove .000394428 mm² outside its normal band. D therefore includes a corrective pass halfway between the first two targets. With correction disabled the planner rejects that level. The shortened shoulder fixture in the original P8 notes also needs corrections. Its first witness is at the outer face corner. The old timing and pass assumptions should not be applied to the updated planner.

## Matrix

For each of six input jobs, run all four choices with the base tool, a .1 mm usable secondary edge, and the opposite radial control datum (Q2 versus Q3). Q changes the control point. It does not mirror the physical insert or its holder. Neither variant changed the accepted strokes, feed lengths or failure classifications here. This does not demonstrate a physically inverted mounting. Each comparison checks the incoming section against the same independently generated setup. A/B disable separate cleanup. C/D permit corrections at fixed DOC. B falls back to A when no qualifying fragment exists. Only the two ramp cases produced local exits.

- The interrupted shaft starts with a 3 mm wide groove across the land. B has the same travel as on the solid shaft with 4.4 mm less engaged feed. Air travel and re-entry stay visible.
- The ID floor at the rear of the counterbore gives identical A/B/C results. Each uses five entries, four links at front clearance and one return to the anchor. Rapid distance fell from 133.588 to 93.868 mm. D brings the modeled bar into stock near Z−9.6 on its second level. All three D variants fail. A separate regression with a different synthetic projection clears that floor. Production never modifies tool geometry to permit a cut.
- The R1.5 blended undercut rejects all twelve combinations with this directional insert. Nine fail nonproductive contact. The three contour attempts cannot verify entry and exit. These are failed paths. Alternative tooling needs independent qualification.
- Counterbore first, then through boring, produces two measured strokes with one link and one return for each method. The cross-zone shoulder after a separate facing operation also has two. The cap result is checked against a solid cylinder ending at Z0 before computing the OD allowance. Including the already removed face in the protected reference would invent a .127 mm axial strip.
- The 57 accepted paths preserve commanded arcs, show no detected missing protected section or unauthorized removal, and match posted replay. No failed path gets a speed score.

## Measurement limits

The JSON uses case, mount and method as its key. Planning seconds include preparatory operations and exclude the separate measurement and replay work. Single runs on a shared development PC are diagnostic. All travel numbers are for the last operation only. Feed seconds assume constant rpm and feed, excluding acceleration, blending, rapid time, spindle transitions and setup. Motion seconds use the playback clock including nominal rapids at 1500 mm/min for these fixtures. The benchmark checks contiguous movement indices, a single unchanged tool and continuity through every move. An intermediate ID stroke may end at another radius on the front clearance plane. Only returns to the original anchor count as returns. The last stroke must reach that anchor. These checks supplement the stock and replay checks. End coordinates are the posted controlled Z and physical radius in mm.

For a straight move, transform each removed face into feed coordinates. At ordinate y, first contact travel equals the stock point's x minus the leading insert x at y. Evaluate endpoint, extrema and equal-slope candidates for the line and circle branches. Union the contact intervals over connected removed faces. The two-strip disk check gives 3.8 mm over five travel directions. A prefix Boolean search was discarded after losing tangent tails. A move with material removal on an arc would carry the full arc length as uncertainty. No such interval occurs in this report. Arc exit coverage is tested separately.

The worst span is the projected width of a command's removed section normal to the midpoint tangent. Its location is the stroke key and zero-based command index. This can span disconnected material and overstate instantaneous engagement. The change count compares productive leading-edge role sets on consecutive removing commands within a stroke. It cannot resolve within-command transfers. Neither measure establishes cutting force, chip behavior or controller corner execution. Keep trial exits unavailable by default pending broader mount and motion evidence.

## Replay stock checkpoints

Run `python -I research/boundaries.py` with the application installed from the reviewed wheel. This prints the [stock comparison report](../evidence/stock-boundaries.json) as JSON without overwriting the saved evidence. It processes each saved job in both output unit systems. Compare input and draft hashes before comparing results. Read the per-job limitations for nominal thread and tap behavior. The report checks correspondence to planner geometry. It cannot establish machining accuracy.

### Template coverage

Run `python -I research/boundaries.py --templates` from an installation of the current wheel. The installed audit and the desktop chooser share the same registry. The audit needs no window or Qt installation. Every factory must return the same immutable job twice and survive serialization. The input digest identifies the template as supplied, before the change of units. Each output row identifies its units and listing digest. This mode regenerates motion separately for each unit system. Compare checkpoint counts, bounds and motion counts across each pair. The default saved-file mode still formats the same plan twice to isolate output effects.

A small replay bound measures the discrepancy between planned material and material reconstructed from the formatted movements. Both use the same kernel and tool model. Review drawing accuracy, unresolved stock and the limitations field separately.

### Regeneration after an edit

Run `python -I research/resume.py` against the installed wheel. It first plans the Manual changes bushing. It raises the final parting RPM by 10, compares fresh generation with reuse and checks every planned motion and nonempty old, new and removed section. The review comparison includes the decoded stock replay, the listing and the setup sheet. Timings cover planning and review separately and exclude the extra comparisons and UI. Use multiple runs on an idle machine for performance conclusions. See [one Windows result](../evidence/resume-313.json).

### Counted roughing study

Run `python -m research.counts` from the checkout with the desktop wheel installed. The command prints one JSON object per pair in the order of [the saved array](../evidence/counts.json). Use `python -I -m pytest research` for the small live controls.

Each pair varies only the final profile count, N and 2N. That toolpath has finishing disabled and cleanup enabled. The slim bore is a synthetic faced bore with 4 mm projection and a 3 mm bar. The interrupted taper includes earlier groove work. A facing stage has its own levels. Split pockets can need several strokes at a level. Counted Z cleanup replaces level N and keeps the original spacing for levels 1 through N−1. X cleanup adds a trace after all requested X stations. Therefore stroke counts need not equal N. No counted roughing may insert a corrective level. Advisory counts measure connected excess sections, not cutting load.

All six jobs completed in contour, X and Z with equal final rough sections at both tested feasible counts. Both directed stock differences measured zero area in each pair. The largest paired boundary bound was below 9e-14 mm. The largest posted replay bound was below 3.5e-11 mm. These are comparisons inside the same geometry model. They do not establish drawing accuracy, cutting forces or machine behavior.

Three additional X pairs deliberately violate button coverage. At 5 and 10 stations the inner and outer windows reject strips between cuts. Both pass at 24 and 48. The slim bore rejects counts 6 and 12 and passes at 16 and 32. The higher counts are independent inputs to the study. The planner never silently substitutes them.
