# Turning CAM · Architecture review

**Architecture baseline 0.1.** All three operator decisions below are closed. The [offline build](BUILD.md) is under review. See [phase tracking](TRACKER.csv) and [qualification evidence](QUALIFICATION.md) for implemented coverage and remaining checks. No machine qualification is claimed.

**Recommended direction.** Start with standard Z and X staircase roughing and a separately validated cleanup contour. Provide a plain staircase by disabling cleanup. Qualify contour-parallel as the other primary strategy. Keep the short follow exit experimental until its contact, retreat and coverage tests beat the simpler alternative on equal work. On the worked taper the exit saves one reset. A different insert, shoulder or interrupted cut may take away that advantage.

## Operator decision log

|ID|Decision question|Approved behavior|State|
|---|---|---|---|
|Q1|How should counted roughing handle local increases in engagement?|Counted profile roughing uses N equally spaced main levels. Contour includes the rough profile in its last level. Counted Z with cleanup uses the first N minus one straight passes and a final rough profile trace. With one level the trace runs alone. Facing has its own schedule. X and fixed DOC retain a separate optional cleanup trace. Excess outside a nominal contour or cleanup band is advisory. Setup lists affected sections by diameter and Z or reports an unavailable estimate. No extra corrective levels are inserted for a count, including older files with the legacy permission set. Fixed DOC retains bounded corrections. Protected stock, uncut strips, interference, motion and replay checks remain mandatory.|Closed · owner confirmed|
|Q2|Does the single finish allowance also supersede the older independent left wall, right wall and floor settings for grooves?|Confirmed. Use one allowance across turning and grooves. Label the resulting physical wall and floor stock. For .010 in diameter leave the physical value is .005 in per applicable surface. Preserve finished-face parting datum and explicit web separately. No independent wall or floor override.|Closed · owner confirmed|
|Q3|After a handwritten block changes material in a way CAM cannot model, how should the operator resume material-aware planning?|Preserve freeform blocks and ordinary handwritten NGC. Resume automatically only for modeled effects. Otherwise offer an explicit operator-supplied replacement stock section or a confirmed conservative stock envelope with known pose and modal state. Keep the uncertainty visible. Do not claim verified clearance or stock-sensitive output across an unresolved boundary. This is independent of tool metadata checks.|Closed · owner confirmed|

**Scope.** These choices complete the operator review for the initial plan. Future design changes require a recorded rationale, affected contracts and regression cases. The four-way performance pilot remains a build gate.

### Worked cases for the approved rules

**Q1 · Extra cuts.** Counted profile roughing uses N equally spaced main levels. Contour includes the rough profile in its last level. Counted Z with cleanup uses the first N minus one straight passes and a final rough profile trace. With one level the trace runs alone. Facing has its own schedule. X and fixed DOC retain a separate optional cleanup trace. Excess outside a nominal contour or cleanup band is advisory. Setup lists affected sections by diameter and Z or reports an unavailable estimate. No extra corrective levels are inserted for a count, including older files with the legacy permission set. Fixed DOC retains bounded corrections. Protected stock, uncut strips, interference, motion and replay checks remain mandatory.

**Q3 · Unknown block effects.** A comment or supported coolant event leaves geometry known. An explicit move the engine can replay has a testable sweep. A machine-only O-word routine with unknown cutting or endpoint cannot be reconstructed offline. A routine that can only remove material under a known setup may conservatively retain incoming stock, at the cost of false conflicts. That shortcut fails if the workpiece moved or material was added. Ask only for missing facts. A known pose and frame are required for a verified link. Confirmation is an operator declaration, not independent sensor evidence. If this block ends the program and no later automatic planning relies on it, no restatement is needed for downstream planning. Handwritten files remain independent of CAM metadata.

## Engineering uncertainty log

These are tests for the builder, not operator preferences. The plan specifies an engineering default and a witness that could disprove it.

|ID|Uncertainty|Proposed default and closure evidence|
|---|---|---|
|E1|Does a short exit reduce cycle time on actual mounted tools?|Keep off by default. Run the paired four-strategy pilot with links and equivalent residuals. Preserve the result per tool and part family.|
|E2|Can selective clearance and allowance constraints share cached uniform offsets?|Separate fixed constraints. Compare to fresh part-first construction at every topology change and on mixed ID/OD.|
|E3|Can the planner bound cleanup depth at a normal discontinuity?|Use a conservative swept band and independent engagement probes. Treat an unresolved corner as unproved.|
|E4|Can first ownership be classified near coincident or tiny regions?|Require full geometric evidence or decomposition. Refuse unresolved cells. Keep an independent adversarial reference suite.|
|E5|Will authored identities survive shape edits, split faces and multiple holes?|Test ancestry, normalized orientation, equivalent unions, holes and changed surface roles. Rebind only when unambiguous.|
|E6|Can the actual target run the selected Python, OCCT and GUI combination?|Qualify the target and fallback separately before deployment. Never infer a completed OS migration from the earlier feasibility check.|
|E7|Do native modes preserve compensation, pecks, synchronous phase and controller blending?|Qualify separately per pinned controller. Prefer verified explicit equivalents. Disable unsupported modes. No motion release based on simulation alone.|
|E8|Can the new engine meet .001 mm across the whole chain?|Use independent analytic extrema and two-sided error gates through emitted coordinates. Prior near-zero probe gaps are evidence on fixtures only.|
|E9|What existing code and thread data can safely ship publicly?|Resolve rights, source lineage and transitive dependencies for each candidate. Use independent implementation where transfer is incompatible.|
|E10|What if the assembly is only partially modeled?|Expose the modeled envelope and evidence limits. Check all modeled geometry. Do not represent an unmodeled holder or setup as verified.|

## Package guide

1. **Roughing** gives the four strategies, a common calculated example and the pass, termination and cleanup contract.
2. **Architecture** records the operator decisions, package boundaries, data model and remaining operation-family thought experiments.
3. **Build** defines phased dependencies, release gates, engineering risks and test investment.
4. **Reuse and evidence** pins predecessor references and explains the permitted borrowing boundary, historical regressions and research results.
5. **TRACKER.csv**, **QUESTIONS.csv** and **REUSE.csv** are editable working records. The separate local review package contains selected measurements. Raw studies are outside the public source tree.
