# 1. Roughing strategy review

**Recommendation for review.** Build standard Z and X roughing with an independent cleanup stage first. Keep pure staircase available by disabling cleanup. Develop contour-parallel as a peer strategy. Test short contour exits as a constrained optimization behind a research switch. An automatic exit changes the cutting direction and may put a different edge into the work. It needs evidence before becoming a default.

## One comparison with transparent assumptions

This is a new pencil-and-paper example. No measured cycle times or new CAM runs are implied. It isolates the travel decisions before tool shape, entry moves and interference checks. Work in inches on a half section. Let x be distance into the work, measured from the front along negative Z. Let y be physical depth below a cylindrical blank. The example target already includes the requested rough leave.

- The cylindrical land runs from x = 0 to .250 at y = .137. A taper returns to the original OD at x = .798. Its depth is .137 − (x − .250)/4. There is no additional shoulder at the rear.
- Fixed .050 DOC gives depths .050, .100 and .137. Terminal contact stations are .598, .398 and .250. Three-pass mode instead spaces levels at .137/3. Use full precision, then place the last level exactly on target.
- Model a point cutter capable of following every segment. Start each stroke at x = −.025, y = −.050. Descend outside the face to cutting depth. Feed .025 to the face. After the modeled cut, withdraw radially to y = −.050, then return axially to x = −.025. This is a distance convention, not a validated link policy. Each row includes the final reset for a fair comparison.
- Profile feed below counts travel from the face including any retrace. Entry feed is separate. Reset includes the initial descent, withdrawal and return. All distances are inches. Ignore acceleration, controller blending, chip load and the changing RPM under CSS.

![Four strategies on the same taper](taper.svg)

|Strategy|Strokes / resets|Profile feed|Entry feed|Reset travel|Excess section in²|
|---|---:|---:|---:|---:|---:|
|A. Pure staircase|3|1.2460|.075|2.1950|.012738|
|B. One-level contour exit|3|1.8109|.075|2.6060|0 ideal|
|C. Staircase and full cleanup|4|2.0609|.100|3.2550|0 ideal|
|D. Parallel contours|3|1.9181|.075|2.5447|0 ideal|

**How to reproduce.** For a standard level at depth d, x = .250 + 4(.137 − d). Sum the three x values for A. Each uncut triangle has area 2h² for layer depth h. B follows the taper a further √17 h toward the preceding depth, ending at x + 4h. C adds .250 + √17 × .137. The .250 retrace in C is nominal zero engagement. A qualified local entry could save some of it. In D let r = .137 − d. The offset land ends at .250 − (√17 − 4)r, followed by a taper of length √17 d. The end station is .798 − √17 r. For every stroke, reset length is start depth + end depth + end station + .125. Round only the reported totals.

**Reading the trade.** B saves one reset and .250 profile travel compared with C here. D has slightly less reset travel than B but more feed. A is shortest because it leaves the taper unfinished. The area in A is a sum of triangles, not a uniform allowance. Comparing only distance would reward a planner for leaving work. A point cutter's zero residual does not predict the result with a real insert. A steep return, wrong edge or local groove can reverse the ranking.

## A. Pure staircase

Generate a physical material level, convert it to an anchor locus using the mounted productive support feature, intersect with hard limits, then classify the remaining intervals. Keep one cutting direction. End at the first blocking event even when another legal interval exists farther along the same line. A clearance gap and an obstacle both interrupt engagement. Only a verified clearance gap may be crossed directly.

Use A for bulk removal before another tool, for square steps where a cleanup hit is empty, or when the operator disables cleanup. Show actual remaining excess including ledges and cusp shapes. A disabled cleanup stage never implies permission for a heavily loaded finish pass.

## B. Staircase plus a local exit

At the end of a cut, enumerate the adjacent analytic boundary fragments carrying the same contour responsibility. Only follow toward the preceding cleared layer, capped at one layer for the trial. End sooner at a branch, unsupported contact transfer, unexpected entry, excluded boundary, reversal, failed engagement check or loss of a validated retreat. Never follow an artificial closure or the outside of a holder obstacle as a cutting contour.

The primary edge on entry can become the secondary edge on exit. Recompute ownership, axial and radial contact limits, feed state and the available retreat before committing the cut. Compare the extra stroke against the residual it removes. Skip zero-gain rubbing. A chosen B exit that fails validation becomes an ordinary A termination with separately validated withdrawal. If no withdrawal exists, discard the candidate itself. Preserve unresolved cleanup on the work list.

## C. Staircase plus dedicated cleanup

This is the agreed default. Recalculate excess from actual post-staircase stock. Intersect it with the reachable rough target and the selected zones. Order exposed contour runs consistently with the requested cutting direction. Include zero-engagement connecting segments only when they preserve a continuous finishable path and validate as links. No new tool change for the same T. Show cleanup separately in pass accounting.

Before accepting an exit or cleanup, construct the stock it would encounter from the current revision. In a standard pass test depth in the strategy direction. On cleanup use a local normal band bounded by the intended rough surface and one allowed thickness outside it. At vertices use a swept band and handle multiple possible adjacent normals conservatively. Intersect the whole proposed contact with that band and look for disconnected uncut lobes. A scalar spacing check alone misses first entry into a shoulder. A band check alone cannot establish cutting force or suitable insert engagement. If an unmodeled lobe or a too-heavy band is found, use a bounded intermediate removal or retain an explicit unresolved residual according to Q1. Do not issue a heavier cleanup by default. A rough cleanup targets the allowance boundary. A finish pass targets the nominal contour.

## D. Contour-parallel

Start from the shape of protected physical surfaces, build the reflected-tool obstacle once per compatible stage and generate level offsets from that result. Preserve parameter intervals and line/arc identities. For a uniform circular dilation the cached and part-first constructions agreed in the prior study. For mixed constraints, expand only the surfaces meant to move. Reintersect with fixed forbidden solids, machining limits and the relevant stock. An expanded closed return cannot become a cutting instruction. Detect topology changes at narrow recesses, vanished concave arcs and tangent joins. Validate each new branch before cutting it. A component disappearing because of a valid offset and a failed kernel operation require different diagnostics.

Favor D on long tapers, blended surfaces, or near-net stock. Compare the total levels required against actual stock. Do not create a full envelope of air passes because one isolated boss is tall. On ID work the radial material side reverses, the opposite wall constrains the bar and openings may disconnect. ID needs its own release evidence.

## Common planner sequence

1. Freeze the stage inputs and capture incoming stock revision. Resolve face scope, selected zones, tool orientation, usable edge spans, stock limits, direction and leave. Compute the eligible volume in section. Identify unsupported or missing contour separately.
2. Determine the controlling span from applicable existing material. Use physical radius for Z passes, axial depth for X passes and physical normal spacing for contour. Tie the grid to a stage datum. Earlier cuts invalidate the stage, but later passes within this plan do not silently rebase the grid.
3. Fixed DOC consumes full depths until the last remainder. Count gives N equal levels. Do not round-trip displayed numbers. For .101 at .050 show .050, .050, .001. A tiny distinct remainder stays visible. If formatting collapses it, test higher precision and report an unresolved post condition. Do not alter DOC. Land endpoints clip levels without re-spacing them.
4. Split the permitted locus at true intersections, support transitions, restricted contour limits and contact-state changes. Keep native arcs. Classify both sides and the interior of an interval. Resolve coincident travel, isolated tangencies and zero-width slots explicitly. Never assume that alternating intersections are alternating legal intervals.
5. For each level, identify cuts reachable from a known approach with a valid exit. Default to shallow-to-deep, then first along requested feed direction. Prefer the current clearance component when legal. Tie-break by stable edge and interval order. A deeper cut cannot precede the shallower stock it depends on. Never optimize by reversing cutting direction.
6. Evaluate a complete candidate transaction on scratch stock including its approach, cutting, optional follow and withdrawal. Test all stock for collisions and local authority for removal. Commit ordered sweeps only after the exit is proven. Otherwise try another approach or shorten at a verified boundary. Do not jump across a blocked interval.
7. Recompute affected intervals after each material change. Revisit deferred intervals only after a relevant state change. If the candidate set, stock and pose repeat without progress, stop the branch and report a reason. A spring pass is explicit and finite. No loop should depend on deleting a small residual.
8. Apply optional cleanup, then inspect the predicted material presented to the finisher. A valid partial plan can be inspected even if an unsafe downstream operation prevents exporting the full program.

## Links and termination cases

|Situation|Recommended behavior|
|---|---|
|Two shoulders on one level|Cut the accessible front interval first. Prove the lift, axial travel and re-entry before the second. One level can contain multiple strokes.|
|Groove interrupting the journal|Continue at feed if the complete tool clears the gap, the re-entry is productive and within DOC. Avoid changing to rapid across a short gap. Compare longer verified alternatives only after correctness.|
|Thin web or isolated lip|Check entry thickness and leading edge at the web. Feed across air does not prove re-entry.|
|End at a shared vertex|Stop at the physical limit. Show missing coverage. Let the operator grant neighboring authority without broadening finish responsibility.|
|Blind bore|Prove entry through the mouth and withdrawal with opposite-wall stock. A legal isolated pose gives no entry guarantee.|
|Direction change at contact|Validate both edge ownership and the controller's actual corner path. A theoretical sharp direction change can be rounded in execution.|
|Narrow recess|Show material inaccessible with this tool or this strategy. Only claim global impossibility when proved.|
|Zero material|Skip a rough interval with a reason. Preserve requested finishing, spring passes and state changes.|
|Ambiguous escape|Reject that candidate. Keep the last accepted stock and pose. Show the first failing tool feature, motion and stock region.|

Approach starts from a known pose. Determine first physical contact on the incoming path, apply the operator feed cushion ahead of it and validate the complete approach. Use direct clearance, radial-first or axial-first routes only when the actual tool clears. Recheck the exit on updated stock. A tangent feed out, chip-break withdrawal and a free-space rapid are separate motion types. Never synthesize an unseen post-only transition.

## Required comparative pilot before selecting optimizations

Run all four on the same retained geometry with the same remaining stock, tool, tool datum, leave, direction and entry policy. Compare actual elapsed planning time separately from predicted machining time. For each stage collect engaged feed length, air feed, rapid length, entries, retracts, edge transitions, worst directional engagement and its location, remaining excess, missing material, unauthorized overlap, arc retention and final pose. Score only complete comparable results. Run the .137 example, interrupted tapered shaft, ID floor, concave blend with undercut, counterbore-first bushing and cross-zone shoulder. Repeat with short secondary edge and flipped Q. Report a failed path as failed. The earlier OCCT studies did not run this four-way benchmark.
