# Turning-CAM and Industry-CAM-Controller

## Offline boundary

The controller may launch the installed CAM launcher as a separate process with an optional project path, `--catalog FILE` and `--machine FILE`. Pass paths as separate arguments. CAM runs its own isolated Python and PySide6 environment. Neither program imports the other. Opening a project does not generate, load into the controller, or start a program.

The operator selects files explicitly. A JSON save can leave a previous companion NGC untouched after a failed generation, simulation-only review, refused replacement or edit. A matching stem or timestamp does not establish freshness. Compare the selected revision against the saved report and exact NGC using [the project check](README.md#compare-a-saved-report-with-its-project). A changed file invalidates that comparison. In saved review evidence, `review_only: true` marks a simulation listing even if a separately saved comments-only file matches exactly. Older records without the field give no assurance of post status. A hand-edited file remains independent of the reviewed CAM listing.

For optional static analysis, call the isolated `turning-import PROGRAM --mode mm --json` entry point, substituting `in` as appropriate. The caller owns the file revision and current units. See [the advisory fields](BUILD.md#controller-import-boundary). A successful scan conveys no execution permission. Tool snapshots are advisory and contain no offsets. No HAL, network service or shared Python environment is part of this contract.

## Manual tool change decision, 2026-12-20

The owner selected controller-managed pre-change pause and a single acknowledgement coordinated with M6. Keep CAM output unchanged. On the first tool and each different adjacent T the ordinary post emits M5, the TC_TOOL comment, T selection with M6, G43 and the assumed position comment. Consecutive stages using the same T do not request another change. An ASSUME comment establishes no physical position. Explicit user-authored pauses are separate from automatic change handling.

Do not insert an automatic M0. [LinuxCNC M0 and M6](https://linuxcnc.org/docs/2.9/html/gcode/m-code.html) can introduce separate waits. The [manual tool-change component](https://linuxcnc.org/docs/2.9/html/man/man1/hal_manualtoolchange.1.html) can request confirmation during M6. The controller owns any pre-change presentation and must coordinate it with the actual change request. Acknowledgement must correspond to that change. Never synthesize completion or silently dismiss a required prompt.

Controller-side verification remains open. In isolated simulation, check first tool, same-tool reuse, returning T numbers, cancellation and restart. Confirm a single operator acknowledgement per required change, no acknowledgement carried over to the next request and no continuation on cancellation. Real offsets, remaps, spindle state and motion require separate operator authorization. The CAM tests verify emitted text and modeled transfers only.
