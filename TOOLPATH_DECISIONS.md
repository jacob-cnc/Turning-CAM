# Turning toolpath decisions · December 22–23, 2026

This record explains the choices behind offline build `3c066897`. Use it when changing the planner or interpreting older benchmark listings. The last section describes a future proposal. No chamfer-specific roughing mode was added in this work.

## What controls a cut

| Question | Decision |
|---|---|
| When should a feature be cut? | The selected strategy and zone order assign the work. Explicit sequencing takes priority. |
| Where may the tool remove stock? | Within the selected machining area after protecting the part, excluded zones and finishing allowance. |
| Can the assigned tool make the cut? | Evaluate the mounted cutting edges, nose, body and holder against live stock and the permitted area. Insert names alone cannot establish reachability. |
| Can we shorten the move? | Check the proposed path against remaining stock, preserve the required clearance and replay the affected moves before accepting it. |

### Order and permission

The M8 thread relief motivated front-to-back roughing. Cutting the relief down first leaves a thinner section supporting the journal during later roughing. The intended sequence reduces this deflection risk by roughing the front journal before cutting deep into the relief. Offline simulation establishes geometry and motion. It does not measure deflection.

For automatic front-to-back longitudinal OD roughing, infer temporary divisions from bounded recesses or rising steps and taper transitions. Project feature boundaries to the stock line. On the taper arbor, Z−6 and Z−26 separate the front land, taper and rear land. Keep these divisions out of the saved part. Honor manual orders and restricted selections. If a temporary plan fails, discard its changes before trying the ordinary planner within the original selection.

We initially treated later zones as protected. On the stepped shaft that created a separate X23.60 Z−9.91 cut after the rear journal. Moving it to the middle journal fixed the sequence but retained an artificial shoulder. The current rule lets a nose cross a division between selected zones while following the scheduled feature. The front journal now absorbs that cut in pass seven.

Use the complete selected area to calculate roughing permission. Internal divisions guide the strokes without adding finish stock at the division. Check access above the scheduled depth so that a plunge cannot use the shared permission to reach through an unopened layer. Always protect actual part surfaces, finish stock and explicitly excluded material. An obstruction or excessive DOC still takes precedence over a requested order. If proposing another sequence, validate it and let the operator decide.

### Depth and distribution

The operator enters longitudinal DOC and finish allowance on diameter. Convert once to physical radius for planning. X-feed pass spacing advances along Z. Preserve the units of the infeed axis. A 1.00 mm diametric cut takes 0.50 mm radially.

For fixed DOC, share a final step strictly below half DOC equally with its predecessor when both can move within the same interval. For example, the M12 benchmark changed from 1.0000 + 0.2155 mm to approximately 0.6078 + 0.6078 mm on diameter. This avoids a very light last pass without adding a pass or increasing maximum DOC.

- Keep exactly half DOC, a lone small cut and explicitly counted schedules unchanged.
- Respect compensated feature stations, arc extrema, floors and boundaries. Preserve two constrained fragments whose combined span is below one DOC.
- A short distance along Z can still remove meaningful material on a slope. Avoid deleting a pass based on travel length alone.
- Keep the threshold internal. Preserve button spacing checks, cleanup, finish, threading and chip-break behavior.

### Returning between passes

Use local links where verified. Account for stock along the entire route and clearance for the mounted tool. A repeated trip to the original safe position can waste travel. The shortest geometric link can also be obstructed.

The M8 relief exposed two weaknesses in a distance-only decision. A tiny numerical difference rejected one candidate, and another return had only 0.155 mm of axial travel against a 0.254 mm cushion. The older secondary check also depended on the names of the strokes produced by the strategy.

Evaluate diagonal exits after longitudinal roughing regardless of automatic or manual division order. Reverse the radial direction for a bore. Preserve chip pauses. A diagonal feed retains the original cutting permission. Rapid moves still require air. Keep the clearance radius on a short link that reverses after the diagonal. Replay through cleanup and require the same resulting stock. Without cleanup require equivalence at the end of roughing. Retain the original moves when verification fails. Never rely on finishing to correct a shortcut.

**Deliberate ID exception.** On the GCH X-feed bore, retain the approach clearance between plunges for possible chip evacuation. A 2.900 inch pilot with 0.025 inch radial approach gives X2.850. Using the 0.010 inch cushion alone gave X2.880 in an offline experiment. We chose to retain X2.850. This concerns the X-feed transfer diameter and is separate from evaluating longitudinal diagonal exits.

## Regression references

Use the metric templates under [the bench pack](examples/bench/Templates/), select front-to-back for the arbor and shaft, and regenerate. Count longitudinal roughing passes only. Facing, cleanup, finish and threading are separate.

| Reference | Passes | What to check |
|---|---:|---|
| M8 × 1.25 6g | 11 | Both relief feeds end at Z−11.92. Exit diagonally to Z−11.666 at X7.534 and about X6.929. Check all 34 synchronized segments. |
| Taper arbor | 20 | 9 front, 8 taper, 3 rear. Inspect both links across the long slope. |
| Three-step shaft | 19 | 10 front, 6 middle, 3 rear. Verify overlap at both divisions and no separate return to the first shoulder. |

All three produced diagonal exits on every longitudinal roughing pass in this build. These counts are reference observations. A different tool, stock, clearance or strategy requires fresh verification. Compare actual swept stock, permissions and replay as well as pass counts. Keep negative tests for incursions into finish allowance, finished geometry and excluded zones. The recorded checks were offline only.

See [automatic zone tests](tests/test_automatic_zones.py), [DOC tests](tests/test_preferred_doc.py) and [chip-break tests](tests/test_rough_peck.py).

## Deferred proposal for chamfers

Leave current chamfer behavior in place. The preferred experiment is to turn along Z, follow an eligible portion of the compensated slope at feed, then exit diagonally. The goal is to reduce the triangular stock left for cleanup without adding unnecessary passes or changing the treatment of long tapers.

1. **Preserve intent.** Consider an Automatic, Chamfer or Taper classification saved with each segment. A corner break could supply explicit chamfer intent. A manually drawn line would start in Automatic and allow the same overrides. A short precision taper needs a reliable opt-out.
2. **Recognize geometry independently of DOC.** Consider angle, axial and radial extent, adjacent diameters and neighboring features. A theoretical sharp corner is useful evidence but misses the M8 rear transition between parallel journals. A 15°–75° window and a three-DOC size limit were discussed. Neither was adopted. Changing DOC should not reclassify a part feature.
3. **Evaluate machining separately.** Measure the actual residual normal to the compensated contour with the assigned nose geometry. Check which cutting edge becomes active on the slope, holder clearance, DOC, zone order and the full roughing permission. Explicit chamfer intent cannot override those checks. Retain conventional roughing if the move fails. No universal finish-engagement cap was approved.
4. **Compare alternatives.** Test redistribution, short local passes and slope following on M4, M8 and M12. Use the taper arbor, a short precision taper and the stepped shaft as controls. Compare corner-break and manually drawn versions of identical geometry. Record peak cleanup engagement, travel, pass count and stock equivalence. Any future chamfer threshold is separate from the implemented half-DOC remainder rule.
