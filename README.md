# Turning CAM

Standalone conversational programming for two-axis LinuxCNC lathes. **Planning only.** No executable application, machine-ready programs or target qualification are included.

The operator defines the blank, closed machining profiles, divisions and operation order. A shared Open CASCADE section records remaining stock. Each operation selects zones and validates actual contact against the mounted tool. Display X as diameter and calculate geometry in physical radius and Z.

## Planning baseline 0.1

1. [Decision register and worked cases](00-Review.md) covers cleanup, groove leave and handwritten code.
2. [Roughing comparison](01-Roughing.md) compares staircase, local exits, separate cleanup and parallel contours.
3. [Architecture](02-Architecture.md) defines service boundaries, operation families and the stock transaction.
4. [Build and qualification plan](03-Build.md) describes phase exits, risks and test priorities.
5. [Source boundaries and research evidence](04-Reuse-and-evidence.md) identifies pinned predecessors and independent checks.

## Tracking

- [Build gates](TRACKER.csv) · P0 through P12, all planned.
- [Decisions and verification questions](QUESTIONS.csv) · three operator decisions closed, ten engineering checks remain.
- [Reuse ledger](REUSE.csv) · reference candidates only. No predecessor code transferred.

Start implementation with a reproducible headless environment and source audit when authorized. The first end-to-end target is the stepped journal with native arcs, verified geometry and independent replay. Earlier experiments motivate the architecture. Each production capability must earn its own acceptance evidence.
