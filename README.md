# Turning CAM

Standalone conversational programming for two-axis LinuxCNC lathes. **Offline development.** See [build and test instructions](BUILD.md). No machine-ready programs or target qualification are included.

**Debian 13 amd64** · Use the [offline installer](deploy/debian13/README.md) in the supplied kit. It checks the real X11 display before switching releases. A controller can launch `$HOME/.local/share/turning-cam/current/launch` as a separate process. Keep its system Python and Qt environment independent. See [build instructions](BUILD.md#debian-13-offline-kit) to assemble the kit.

The operator defines the blank, closed machining profiles, divisions and toolpath order. A shared Open CASCADE section records remaining stock. Each toolpath selects zones and validates actual contact against the mounted tool. Display X as diameter and calculate geometry in physical radius and Z.

See [toolpath decisions and regression references](TOOLPATH_DECISIONS.md) for the rationale behind roughing order, finish protection, pass spacing and diagonal exits, plus the deferred chamfer proposal.

![Manual changes bushing and synchronized G-code at the end of playback](examples/desktop.png)

## Try the offline alpha

Install with `python -m pip install ".[desktop]"` in a Python 3.11–3.13 virtual environment. Run `turning-cam`. The journal is loaded on startup. Press F5 to generate it or choose **Templates → Stepped bushing** for the integrated example. The **Save setup** action writes a text review with the setup, revision digest and generated listing. A terminal-only installation can run `turning-review examples/stepped.json bushing.txt`.

For 12 additional editable projects and a 22-entry tool geometry snapshot, see the [offline bench pack](examples/bench/README.md).

Select a tool, profile or toolpath in the tree and press **F1** for its help topic. **Info/Help** has a topic menu and text search. Press Enter to find the next match. During generation the status bar shows the current toolpath and then the draft stroke being checked.

In **Setup**, compare the formatting bound with the stock boundary checks. The first measures the posted path against planned motion. The second compares the remaining material after each distinct stock change. The X value is a diameter bound. These checks measure internal consistency. The tool list identifies the modeled section for each tool. Check the complete holder, jaws and other fixtures separately, even when an axial chuck distance is shown. Verify drawing dimensions, setup and machine behavior separately.

Choose **Inch** or **mm** on the toolbar. The mask sets dimensional entry and generated units. The drawing shows X diameter increasing down and Z increasing right. Click a vertex to select a corner. **90° quadrant** computes the endpoint and center from the start, radius and initial tangent.

**Paths** starts on. During playback the project column hides until pause or completion. Use **F11** to hide or restore it manually, including during playback. Drag the column down to a 12-pixel strip. The buttons return when there is room. Toggle **G-code** to follow the active line. **Prev line** and **Next line** step between the ends of generated motion blocks. Several pecks can share one G83 block. **Est.** shows elapsed / total motion time based on the programmed feed and spindle speed or synchronized lead. Rapids use imported machine limits when available. It excludes acceleration, waiting and manual changes. Playback speed does not change the estimate. **Setup** shows the same motion total and lists travel to and from tool stations and park separately from the toolpath times.

The first comment names the program units, **INCH** or **METRIC**. The draft labels toolpaths, passes and individual moves, including **Retract**. Feed per revolution carries through positioning moves. Read the most recent F in that sequence. A tool change, custom event or synchronized stroke requires a fresh feed on the next ordinary cut. A new speed alone does not change feed per revolution.

Generated numeric words drop trailing fractional zeros and normalize negative zero. A compensated arc can still have a long decimal to preserve its geometry. **Edit** holds a separate copy. Open, Save, Save as, Undo and Redo apply to G-code while Edit is selected. In Edit, Save as adds .ngc to an extensionless name (.txt with the Text filter) and asks before replacing a different existing file. Save to a regular file. If the destination changes during the write, the editor keeps your edits for recovery. Saving unchanged G-code preserves ordinary LF, CRLF or CR line endings, mixed endings, UTF-8 BOM and nonbreaking spaces. In-place edits retain each line ending by position. When the line count changes, the editor uses the first existing line ending or LF for a file with none. Use Ctrl+H for replacement and **Check NGC** for an advisory scan. Changes in Edit never drive playback. For tapered threads, **Inspect** and **Setup** show the requested diameters at each end of the usable span.

If a tool change fails, **Inspect** keeps stock snapshots from toolpaths completed before the failed route’s toolpath. A failed final park keeps every completed cutting snapshot. These are partial plans for diagnosis only. No draft or report is available until generation succeeds.

Use ordinary disk files for projects, G-code and review reports. On Linux, named pipes can wait indefinitely for another process. CAM refuses them on these save paths. If Save as reaches the current project through a directory link, the outside-edit check still applies.

Outside the Edit tab, use **Ctrl+S** to save the active project or **Ctrl+Shift+S** for a new file. New projects and templates start without a filename. After **Generate**, use **Save NGC** to save the JSON and the same-name program together. Project Save and Save as also write the paired file while a current generation exists. Without one, only JSON is saved and an older .ngc can be stale. An unfamiliar or changed NGC prompts before replacement. Generated NGC can command motion. The only M2 is at the end. Jobs with synchronization, tapping or custom blocks remain commented simulations because those steps are not posted. Saving these projects leaves any old NGC unchanged. Use **Edit → Save as** separately for manual changes. If the current file changes on disk, save a separate copy or reopen the edited file. **Cancel** stops generation at a calculation boundary.

For spot drilling, drilling or reaming, open **Inspect** after generating. The gold line shows the tool point at its deepest position. Compare tip Z with full-diameter Z and check how many feeds removed stock under **Setup**.

Run `turning-check --desktop` to check generation, replay and offscreen rendering. The journal check passed on Windows and in Debian 12 and 13 guests. See [capabilities and release checks](QUALIFICATION.md) for scope and limitations. Verify the actual start position after every tool change against each ASSUME comment. It does not position the machine. Work coordinates, tool offsets, spindle behavior and machine-specific setup remain unqualified.

### Draw a journal from a blank job

Start in inch mode and press **New** or **Ctrl+N**. Enter a .375 diameter blank with rear Z−2 and front Z.015. Leave the pilot diameter at zero. Use **+ Tool** to add the OD turning example. Check all example values before using them in a project.

Choose **+ Profile**. Enter each point in the trailing blank row. The next row appears automatically. X is diameter. Each row describes the edge ending at that vertex. Double-click **Incoming** to select the edge role. V1 closes from V9, so enter each vertex only once.

|ID|X diameter|Z|Incoming|
|---|---:|---:|---|
|V1|0|.015|boundary|
|V2|0|0|boundary|
|V3|.250|0|contour|
|V4|.250|-.250|contour|
|V5|.250|-.500|contour|
|V6|.375|-.500|contour|
|V7|.375|-.250|boundary|
|V8|.375|0|boundary|
|V9|.375|.015|boundary|

Choose **Close Wire** below the row controls. It removes the empty input row and connects V9 back to V1 using the incoming role in row 1. **Open Wire** resumes construction. Ctrl+Z undoes a profile edit and Ctrl+Y or Ctrl+Shift+Z redoes it.

In **Divisions**, connect V3 to V8 and V4 to V7. Leave the division IDs blank for automatic assignment. Confirm the profile. Choose **+ Toolpath**, select **Profile**, T1 and **OD + face**. Review both stages and press **F5** after accepting the toolpath. The offline example produces 33 moves.

![Choosing the profile, tool and facing option](examples/addop.png)

After an edit, press **F5** again. The status bar reports how many toolpaths were reused from the beginning of the last successful plan. Changing a tool or profile restarts planning at its first affected toolpath. Tool-change travel and the full generated program are checked again.

In **Rough**, select **DOC** to use fixed increments with eligible remainders below half DOC shared across the last two passes or **# of roughing passes** to distribute the depth evenly. The finish allowance is entered on diameter. Rough cleanup uses the roughing tool. Counted profile roughing uses N equally spaced main levels. Contour includes the rough profile in its last level. Counted Z with cleanup uses the first N minus one straight passes and a final rough profile trace. With one level the trace runs alone. Facing has its own schedule. X and fixed DOC retain a separate optional cleanup trace. For round buttons at a flared mouth, cleanup can include a short local entry cut if the nose sweep would leave a crescent. Split pockets can require several strokes per level.

Where the stock check confirms clear travel, the tool feeds diagonally away from a shoulder before retracting. Consecutive X passes and straight recess cuts can link directly along Z at a shared clearance diameter. In a bore this avoids repeated trips to the front and centerline. A proposed diagonal feed must stay within its original cutting permission and reproduce the same stock through cleanup or the end of roughing. Detaching a pecked profile to Quick Moves preserves the chip pauses. Excess outside a nominal contour or cleanup band is advisory. Setup lists affected sections by diameter and Z or reports an unavailable estimate. No extra corrective levels are inserted for a count, including older files with the legacy permission set. Fixed DOC retains bounded corrections. Protected stock, uncut strips, interference, motion and replay checks remain mandatory. Set spring passes on **Finish**.

On **Rough**, check **Peck length** for an in-place chip break. The default interval is 0.250 in or 6.35 mm. The primary X or Z feed starts the distance count, including its feed clearance. Contour travel includes the actual arc lengths. Facing and contour corrections use the same rule. Pauses take 150 divided by programmed RPM seconds. At 120 RPM each pause takes 1.25 s regardless of actual spindle speed. There is no pause at the end of the feed. Rough cleanup uses the same interval through lines and arcs, including on the last counted Z level. Each feed run restarts after a retract. Finishing and spring passes remain continuous. The clock includes these pauses and line stepping stops on each G4.

![Roughing controls for the example journal](examples/rough.png)

### Inspect motion

**Inspect · Wall check** flags a change in the number of connected stock sections outside terminal parting. With no toolpath selected, Inspect opens the first affected one. Pink spans mark portions removed from earlier contours. The setup sheet gives the removed length and combined X diameter and Z bounds under the toolpath that removed them. These bounds can include gaps. Intentional intersections are common. This advisory does not infer a minimum wall thickness or stop generation.

After generation, press **Play**. Pick 0.25× for a close look or up to 10× to advance quickly. The gold insert follows each line and arc. The slider follows nominal motion time. The clock tooltip shows which rapid rates apply. Hover over it for seconds. This excludes stops, tool changes and machine dynamics. The moving view clips a temporary display mask. Pause or drag the slider to inspect the Open CASCADE section at that position.

![Independent G-code editor with a draft copy and the find and replace bar](examples/editor.png)

### Check geometry as you draw

Drag with the left or middle mouse button to pan at any zoom, even immediately after **Fit**. Roll the wheel to zoom. The blue dash-dot line marks spindle center (X0). The purple dashed line marks Z0. Both remain visible with **Grid** off.

Click a point or its label to select the table row that ends there. Gold highlights the incoming edge. Toggle **Stock** and **Vertex IDs** to reduce clutter. The section updates once you finish editing a cell. An incomplete profile shows individual edges without a filled region.

![Journal editor showing the selected land and three resolved zones](examples/profileedit.png)

Choose **Pick division** and click two vertices, or select one and choose **Divide from here**. If points overlap, zoom in or select their labels. The editor checks divisions against a resolved profile. Incomplete profiles show provisional divisions in red. **Show problem** selects the affected row. If the last point repeats the first, merge the closing row to transfer its incoming edge to row 1. Remove the row under **Divisions** to take it out. Canceling the editor discards all draft changes.

### Edit a shared profile

Split a selected finish line or arc using **Split edge or break corner**. Both pieces remain selected when they follow the original curve. If you merge a selected zone with an unselected one, the editor asks you to review each affected toolpath before changing the job.

![Reviewing a journal after merging two zones](examples/reselect.png)

Compare the original toolpath on the left with the edited profile on the right. Select permitted material in **Zones** and requested surfaces in **Finish extent** on the right. Here the teal area doubles after a divider is removed. The gold finish edge stays the same. Red edges need a different selection. Pan or zoom either view independently and use **Fit both** to restore a common scale. If only a finish edge needs review, the verified zones stay selected and **Finish extent** opens directly. Cancel at any step to keep the original profile and all its assignments. Undo restores the entire accepted edit in one step.

### Plan manual changes and parking

The controller owns the pre-change pause and coordinates one acknowledgement with M6. CAM adds no automatic M0. See the [controller interface and verification limits](CONTROLLER_INTERFACE.md).

Open **Templates → Manual changes**, generate with **F5**, then open **Stock → Tool changes and park**. The bushing uses a work-coordinate change default of X diameter 70, Z20 mm. The change from T1 to T4 for the pilot uses X76, Z22. The final park is X72, Z24. These example positions belong to this project.

![Manual tool changes](examples/stations.png)

If the sequence changes, **Inspect → Review tool changes** opens the position editor with unmatched rows marked **Stale**. Each override belongs to the receiving toolpath, its change number within that toolpath and the outgoing and incoming T numbers. **Clear stale overrides** clears only unmatched pairs. Check the remaining rows, including any blank pairs that use the change default, then accept and regenerate. Cancel preserves the original assignments. Undo restores them after acceptance.

Enter both coordinates or clear both. A blank change row inherits the default. Leaving the default blank assumes a separate starting position for each unspecified change. Generate again to review the travel and starting positions in **Setup**. Confirm the first position and re-establish the incoming tool position after every manual change. The preview cannot verify physical offsets or the swap itself.

### Save a setup sheet

Press **F5** and open **Setup**. Check the initial blank, including whether a pilot is through or blind. A blind pilot shows its bottom Z and depth from the stock front. The tool list follows first use. Dimensions are in project units and angles in degrees. Check Q, cutting edges, blade width, bar projection and axial reach against the mounted tools. Verify the physical offsets separately.

Under **Toolpath order**, a sequence such as T1 → T7 → T1 → T7 means the tools return for later stages within that toolpath. The stroke count excludes tool-change travel and park. A tool with no planned strokes can still be called by handwritten code. Check the block notes, any declared recovery positions and envelopes, and the original routines.

Choose **Save setup** and select **Setup sheet only** as the file type to save the sheet without the draft listing. Both options include the replay digests, stock notes and attached tool advisories. For an offline terminal export use `turning-review part.json setup.txt --setup-only`.

### Compare a saved report with its project

Open the matching project and tool snapshot if used. Press **F5**, then open the arrow beside **Save setup** and choose **Check saved setup or full review**. Select a saved `.txt` file. The desktop compares both the sheet and any included draft with the current generation. It identifies the first differing setup or G-code line. It also reports whether the open project and loaded tool snapshot still match their files on disk when the text matches. Unsaved changes and external file changes do not update the project or the report automatically. When the review matches, the desktop also checks the same-name `.ngc` beside the JSON against the exact replayed draft. A matching setup can coexist with a changed or missing program. **Check NGC** in Edit compares the separate editor text with the current generation when available. It keeps manual changes and the advisory tool and unit checks.

Save the project that generated the report. Use the same application build and, if a tool snapshot was attached, the same snapshot file and name. Add `--check-ngc` to require a matching companion program as well as a matching report. The NGC check includes the program end, comments, encoding and line endings. A comments-only thread, tap or custom-block listing can match a separately saved file. The comparison labels that match **Simulation only**. A normal project save leaves any earlier NGC untouched for those jobs. Run the appropriate check below.

```text
turning-review part.json review.txt --check
turning-review part.json review.txt --check --check-ngc
turning-review part.json review.txt --check --catalog tools.json
turning-review part.json setup.txt --check --setup-only
```

The check regenerates the setup sheet, advisory text and generated listing. It compares the selected export after normalizing file line endings. A difference returns a nonzero exit status and leaves the file untouched. Changes to the job, tool snapshot, formatting or calculated results can all cause a difference. The report identifies the application source, project and draft with separate SHA-256 digests. If two installations show the same version but different source digests, compare the builds before investigating the job. Run `turning-check --desktop` on each PC and compare `source_sha256`. See [installed wheel checks](BUILD.md) for the full comparison. Matching a review does not qualify the controller, tool offsets, physical setup or handwritten block effects.

### Record a project check against saved machine settings

If you generated the project with imported machine limits, you can keep a local record of which defaults and INI copy matched the program. Use the same saved work positions, review type and catalog as the original export.

```text
turning-review part.json setup.txt --check --setup-only --check-ngc --machine bench.json --ini bench.ini --record part-check.json
```

Omit `--setup-only` for a full review. Use a fresh record filename each time. The check leaves your project and its defaults alone. See [what the record verifies](BUILD.md#saved-project-evidence) before using it for a release review.

### Reproduce a rejected cut

Save the failing project. From the installed environment, give the second argument a new directory name.

```text
turning-reproduce part.json case-01
turning-reproduce --check case-01
```

Open `case-01/job.json` in the desktop and press F5. For a rejected cut or motion recheck, **Inspect** shows the reported move and tool when available. `failure.json` records the failure, build identity, project digests and analytic sections in physical millimeters. A successful check means the same failure occurred again. If a fix changes the result, the check exits with an error.

The command runs locally and can take several planning passes. It replaces names, IDs and handwritten blocks, and tries deleting unnecessary toolpaths. It refuses to write a case if the changed job cannot reproduce the original problem. **Review both files before sharing.** Real part geometry, tool dimensions, work positions, speeds and feeds remain. Treat the copy as diagnostic material only.

### Compare two offline installations

On the first PC, run the installed checks against the reference from the same revision. The second PC can use the resulting file without a source checkout.

```text
turning-check --desktop --compare-templates evidence/template-boundaries.json --record first-pc.json
turning-check --desktop --compare-templates first-pc.json --record second-pc.json
```

Each run regenerates all templates in both units. Allow several minutes. Leave off `--desktop` for a headless installation. Use `--templates` instead of `--compare-templates FILE` to record results without a reference. Compare the source digests separately. A match describes offline program generation and stock replay only. See the [record fields and limitations](BUILD.md#installed-offline-comparison).

### Reuse machine defaults

In **Stock → Tool changes and park**, set a change default and an optional final park. Right-click **Stock** and choose **Save project positions and limits as new machine defaults**. Enter the lathe name and pick a new JSON file. The file excludes individual overrides, chuck position and tool offsets.

Load that file from **Stock** or launch with `turning-cam examples/stepped.json --machine lathe.json`. Hover over **Stock** to compare, then choose **Review and apply defaults**. Confirm that the work origin fits this setup. The dialog shows positions in project units. A blank in the machine file clears that project default on approval. Individual overrides remain in place. Press **F5** to regenerate and check Setup.

Generate, the Stock menu and review checks compare the loaded defaults with their JSON file. **Check defaults** can indicate a project difference, a changed file or a file that can no longer be read. Hover over Stock for details. **Reload machine defaults** refreshes the comparison only. Review and apply separately to change the project. If the file is unavailable, the loaded copy remains available for explicit use.

Templates offer the loaded defaults. Opening a saved project keeps its own positions. Disconnecting leaves copied values intact. Use **Clear machine name and limits, keep positions** to remove the association. Both applying and clearing a name support undo.

### Compare programmed rates with a LinuxCNC INI

Open [Twin start](examples/twin_start.json). Right-click **Stock → Read velocity limits from LinuxCNC INI** and select the [synthetic example](examples/rate-review.ini). Give it a machine name and review the proposed rates. **F5 → Setup** shows the requested speeds. At S200, Z needs 10.58 mm/s. The pullout at move 23 needs 7.23 mm/s on X and 12.82 mm/s along the path. Both exceed this example’s limits. The report recommends reviewing spindle speed. No speed or move changes automatically.

Use a self-contained copy of your INI for a real comparison. Importing rates this way keeps the current work positions. The project stores the rates and source digest, so reload if the machine changes. **Remove configured velocity limits** keeps the machine name. A missing limit remains unknown for rate checks. For rapid timing, playback and Setup use `[TRAJ] MAX_LINEAR_VELOCITY` or a fallback of 1500 mm/min. Any supplied X and Z axis limits also apply. Each straight rapid takes the longest of the coordinated path time, physical radial X time and Z time. Display jog settings are ignored. These estimates do not change the posted moves. The file’s native linear units are independent of G20/G21.

After generation, **Check speeds** or **Check sync** on Setup flags a programmed rate above an imported limit. Hover over the tab for the affected peaks and moves. For synchronized cuts, the status bar identifies the highest demand relative to its limit. These offline advisories do not diagnose actual spindle tracking or block generation.

To carry the snapshot to a disconnected PC, save machine defaults in the desktop or run the following with your own paths and observed controller version.

```text
turning-machine lathe.ini new-machine.json --name "Shop lathe" --version 2.9.10 --positions old-machine.json
```

Omit `--positions` to create a profile with blank work positions. Applying those blanks clears the project defaults, so review the comparison before accepting. Omit `--version` if unknown. No controller connection is made. Configuration values cannot establish tracking, phase, physical setup or actual machine capability.

### Check an optional chuck face

In **Stock**, set **Chuck face Z** in work coordinates. Leaving this field blank disables the reminder. In the inch Journal template try −.600. The solid amber line marks the chuck face and the dashed line marks the .125 in margin. Generate and open **Setup**. T1 reaches Z−.500 at move 31, leaving a .100 in axial gap. Motion stays unchanged. Check the actual jaws, spindle opening and tool assembly separately.

![Journal with chuck face, advisory margin and nearest move in the status bar](examples/chuck.png)

### Insert an event or a named block

Right-click a toolpath and choose **Insert event or block**. Select a standard pause or coolant event, or choose **Handwritten block** and name the routine under **Toolpath**. The draft records events and block text as comments. Verify machine-specific output mappings independently.

A final unknown routine needs no further input. To continue after it, confirm the post-block setup, modes, conservative blank and restored tool position. **Removal only** retains the material that existed before the routine. Use it only when the work has stayed in place and the routine cannot add material. The next entry must match the declared position. Review each copy separately.

![Handwritten block with a removal-only declaration awaiting restored coordinates](examples/event.png)

### Edit generated moves

Generate the journal, right-click **Face and turn** and choose **Detach to Quick Moves**. Confirm to replace it with editable groups split by tool, feed or RPM changes. Open either group and choose **Move tool** or **Quick Moves**. Use absolute tool control coordinates, including X diameters for arc centers. A **Start** row states the assumed entry point. **G0** requires clear travel. **G1 air**, **G2 air** and **G3 air** require clear travel at feed.

Detaching freezes the coordinates. Edits to a tool or profile will no longer reshape these passes. Cutting feeds can remove material within the selected zones. The original roughing allowance, cleanup, finish plan and canned cycle no longer govern them. Generate again to check the revised path and inspect the result. Undo restores the original toolpath.

After **Generate**, open **Inspect** and select the fixed group. Green shows the section removed by that group alone. The dashed outline shows the area in which its cutting feeds are allowed to remove stock. Material can remain inside it. Use **Focus area** to check a narrow cut. **Setup** lists all cutting rows, counting Start as row 1 in each group. Automatic station travel and chip pauses do not add rows. The area is a two-dimensional section in physical radius and Z, measured against the incoming stock model. Any declared stock after a custom block still needs operator verification.

![Journal roughing group with removed stock in green and a dashed cutting boundary](examples/quick-removal.png)

To practice on a pre-bored blank, choose **Bushing section**. Its Ø10 mm pilot is already present. Choose **Stepped bushing** to start solid and drill the pilot as part of the job.

### Fit an insert to a turning or boring tool

Edit T1 in **Journal**. Enter `DNMG442` or `DNMG 15 06 08` under **Designation**. Review the suggested reference. Press Enter or **Fill fields** to copy the name, inscribed circle, angle and nose radius. You can override any value. Enter unlisted tools manually. The [reference list](04-Reuse-and-evidence.md#insert-reference-data) identifies the supported products. For CCGT, open **Add tool → OD turning → Designation** and choose 060202, 060204, 09T302, 09T304 or 09T308. For example, type `CCGT09T302` to load its dimensions. Switching to a smaller insert can require shorter measured cutting lengths.

![Mounted insert with primary, secondary and control point highlighted](examples/insert.png)

Click the gold straight edge to edit its measured primary length or the teal edge for secondary. Measure from the nose tangency along each straight side. Zero disables one side. Verify the mount and Q independently. The pink cross marks the controlled point. The diagram follows edits to the physical geometry, including changes to a modeled boring bar.

### Choose cutting arcs on a round insert

Open **Templates → Bushing section** and edit T1. Click the ring or use the checkboxes. +Z points right and +X points down. The two gold arcs below can cut toward the chuck. The two gray arcs still occupy space and must clear remaining material. Use the same axes for a boring button. Q locates the controlled point independently.

![Two selected cutting quadrants on a button tool](examples/button.png)

Existing button definitions start with all four arcs enabled. Check the actual mounting before narrowing the selection. Generate again and review **Setup**. A rejected contact identifies the inactive edge. Review the path and the measured tool before changing its cutting permission.

### Compare a machine tool snapshot

Run `turning-cam examples/stepped.json --catalog examples/tools.json` to open a project with an offline tool reference. Both paths are optional. A desktop or controller shortcut can supply local files with those same arguments. Launch does not start generation or contact a machine.

Right-click **Tools** to compare snapshots, copy additions in either direction or disconnect. A different or missing tool shows an advisory. The program always follows the project's own geometry. [Snapshot exchange and append](BUILD.md#tool-snapshots-and-project-append) covers how to resolve occupied numbers.

![Operator comparison of tool geometry and destination numbers](examples/catalog.png)

### Check an NGC file outside the editor

Run `turning-import part.ngc --mode in --catalog examples/tools.json`. Supply the current controller mode as `in` or `mm`. Omit the catalog to skip tool comparison. The checker flags the first literal G95 X/Z feed after M5 without a visible M3 or M4. This advisory assumes straight-line, single-spindle code. It cannot resolve macros, read an encoder or verify actual spindle state. The checker reports the first line for each literal unit, lists missing and different tools separately and leaves handwritten programs without signatures usable. Desktop **Check NGC** uses the project units instead. Both checks flag a Turning-CAM review header that disagrees with the first literal G20 or G21. A TC_TOOL comment is compared with a literal T number in its block or the next nonempty code block. For example, changing T1 M6 to T2 M6 without updating the comment reports both source lines. This comparison cannot establish which tool is mounted. It does not require metadata or alter the file.

A controller front end can request `--json` and display the returned summary. For a reported sync problem, supply the one-based source line with `--sync-line 42`. Only add `--tracking-axis Z` or `X` when the controller independently confirms that axis failed to track the synchronized move on that line. The utility reads files only. It cannot establish readiness for cycle start.

### Rough the stock left by a previous toolpath

Try **Templates → Face and bore** in mm. Duplicate the toolpath so both reference the same profile. On the first toolpath disable Finish and set **Finish allowance** to 0.4. On the second keep roughing and finishing enabled, enter 0.1 for **Finish allowance** and 0.12 for **DOC**. Generate and open **Setup**.

The first toolpath leaves the face at Z0.20. The second roughs to Z0.08, then Z0.05, leaving 0.05 mm for the finisher. With **# of roughing passes** set to eight on the second toolpath, the same 0.15 mm is divided into eight 0.01875 mm cuts. The count also applies to the separate bore roughing stage. Reducing the count too far can exceed the button tool's coverage on the bore.

For OD profiles, Z roughing advances by radial depth and X roughing advances by axial depth. The first X plunge accounts for any face allowance still present. A previous OD cut can reduce the starting diameter. Setup lists face levels and actual cuts. If the face is already clear, roughing that face is skipped. Requested finishing and spring passes remain.

### Find remaining stock on the profile

After finishing, use **Inspect** and choose an amber section. Read **Stock contact length** along each selected finish edge, including the curved length on a radius. A name like **D chamfer** identifies the break at the original corner D. The value measures contact along the final contour. Use the section bounds to locate the stock in diameter and Z. **Setup** lists the complete measured contacts for each affected section at that toolpath, even if a later toolpath clears it.

### Chamfer or radius at the stock face

For an already faced blank, choose **ID** or **OD** and leave **Include face** off. Draw the entrance as part of the contour. The chamfer or blend can cross the stock front. Keep the theoretical corner where it belongs, even in air. The planner uses the intersection with stock and follows the compensated contour onto the axial land. Review the entrance and any remaining material at the bottom in **Inspect**.

On front-accessible profiles, **Contour** roughing trims the offset to the stock front plus the mounted insert reach and the configured cushion. Feed starts at the approach plane. The planner retains the original arc center and skips a face traverse when a prior pass already cleared the face. At the shoulder the tool feeds through the stock edge, then retracts through clearance under the usual insert and holder checks. **Paths** shows the insert anchor, so the path can extend past the material edge by the nose radius. Gray segments show travel.

For successive passes of one ID profile with the same tool, the planner checks for radial backtracking at the front clearance plane. After withdrawing from the bore it can move directly to the next pass diameter there. The shorter rapid goes through the same stock and tool checks. When a tool station or final park is defined, the corresponding transfer can connect directly to the bore clearance point using checked single-axis moves. Without an explicit station at that end, the original entry or return is retained.

### Face and bore in one toolpath

Choose **Templates → Face and bore**. The blank is Ø40 mm with a Ø10 through pilot and 0.6 mm on the face. The contour starts at Ø40 Z0, faces inward to Ø18, bores to Z−12 and returns to Ø10. The closing edges run to the axis, up to the stock front and back to the OD. Use the full region and full finish.

Watch the first two strokes. They remove 0.350 and 0.123 mm axially, leaving 0.127 mm for finishing. The final feed runs across the face, around the opening and down the bore. **Finish face before profile roughing** moves the facing cut ahead of boring. The later finish still follows the entrance arc without recutting the whole face.

Try 0.6 mm DOC in this example. Inspect shows where the modeled bar would touch uncut stock on the first facing pass. Restore 0.35 mm to see the accepted path. These dimensions apply to the example insert and bar only. Use separate toolpaths for an entrance without a straight axial wall.

Choose **Blended bore entrance** to try a 1.5 mm chamfer with a 0.35 mm radius at each end. Turn on **Vertex IDs**, zoom into the opening and click a label to edit its row. Select just the two blends and the line between them in **Finish extent** to finish the entrance while leaving stock on the face, wall and floor. The 0.4 mm nose follows two 0.75 mm radius arcs joined by a straight feed.

![Blended bore entrance with individual vertex labels](examples/bore-entrance.png)

For a partial finish on the original **Face and bore** template, open **Finish extent** and click the face and bore wall. Leave the floor unchecked. The two selected edges meet in one compensated arc. With **Finish face before profile roughing**, only the face runs early and the arc stays with the wall. Select just the wall to retain face and floor stock. Split edges in the profile to select shorter spans. Use **Inspect** to check the remaining stock near the ends.

![Selected face and bore wall with the floor unchecked](examples/face-scope.png)

### Turn a taper without a straight lead

In **Templates → Face to taper**, the wall starts at diameter .100 in and reaches .330 in at Z−.500 in. The middle vertex divides a straight taper. Roughing follows the programmed radial depth down to the nose-center tangency at the front. The last cut takes the remainder. Compare **Reverse taper**, where X passes enter from the outside. A straight Z pass on that example would cut through the wider front end. The planner checks that path against the protected stock and rejects it.

### Finish a groove

Try [OD split relief](examples/od_split_relief.json) or [ID split relief](examples/id_split_relief.json). T7 roughs with a 2 mm blade. T8 finishes from both walls toward the center and repeats the last layer as a spring pass. Under **Finish → Finish path**, switch to **Continuous** for one feed across the floor. Choose **Repeat pattern** to use the roughing strategy and pecks with the finish tool.

![Two-stage internal relief with split finishing](examples/groove-finish.png)

### Machine two openings with one toolpath

Open **Templates → OD paired grooves**. The two teal zones in **Zones** are selected. The middle 5 mm land stays intact. The front groove has a square floor and the rear groove has R1 corners. The ID and face templates use the same division scheme.

![Two selected groove openings with the middle land excluded](examples/pair.png)

Generate with **F5**. Each roughing or finishing stage visits the front opening before the rear one. Face stages progress from the outside inward. Plunge count applies to each opening. Inspect the residuals at the square corners and check the arcs at the blended floor. Use separate toolpaths when the openings need different settings, tools or approach directions.

### Cut across a raised land

Choose **Templates → OD interrupted groove** to compare the same profile with all zones selected. The blade crosses both pockets at depths of 0.5 and 1 mm. It then retracts between pockets at each deeper traverse level. The rough contour leaves 0.127 mm on the land for finishing. Check **Inspect** for the small amount the blade radius leaves in the square corners. ID and face examples use the same sequence.

### Follow a profiled groove

Open the [OD](examples/od_profile_groove.json), [ID](examples/id_profile_groove.json) or [face](examples/face_profile_groove.json) example. Each has 1 mm mouth chamfers and R1 floor blends. **Follow rough profile** takes the steps off the plunge cuts with a side-cutting blade. Pause during finishing to compare the gold blade, remaining stock and teal target. Inspect shows any material that the blade could not reach.

![Profile blade entering the first floor blend after rough cleanup](examples/profile-groove.png)

### Spot, drill and ream

Choose **Templates → Spot, drill and ream** or open [the saved example](examples/center.json) to inspect a blind hole in Ø24 mm stock with the face at Z0. T1 spots a Ø3 mm opening with a 90° point. T2 drills a Ø9.5 mm pilot to tip positions Z−5, −10, −15, −20 and −24 mm. The 118° point leaves a conical bottom. T3 reams to Ø10 mm through the first 18 mm and withdraws at feed. Inspect the pilot below the reamed section. The example dimensions and cutting settings are for offline review only.

### Review rigid tapping

The manual spindle desktop excludes tapping from toolpath choices and templates. The [saved example](examples/tap.json) is retained for offline regression checks. The tap uses the pilot diameter, major diameter, pitch, hand, usable length and distance from the tip to the first full thread. Define one closed rectangle from the pilot to the major diameter. Its rear edge is the deepest permitted tip position, including the reserve.

In this example T2 drills a Ø9.5 mm pilot to tip Z−24. The tap zone ends at Z−18. A 2 mm reserve puts the reversal request at Z−16. With 3 mm from the tap tip to full form, the nominal full thread reaches Z−13. Increasing the reserve moves both the request and full-thread limit toward the face. The example does not establish a safe reserve or cutting conditions for a machine.

![Inspection of the blind tap window, nominal full form, requested reversal and travel reserve](examples/tap.png)

**Offline only.** Playback shows nominal synchronized travel in and out. The pilot remains in the material model. The generated listing contains an inert TAP annotation. Actual spindle reversal, stopping travel, encoder behavior and clearance require separate verification.

### Calculate a thread section

Open **Templates → Metric ID thread**, edit the toolpath, then choose **Thread → Calculate dimensions**. Choose **Major Ø at start**, enter 22 mm and click **Fill basic flats**. At pitch 1.5 mm the ideal bore is Ø20.376202 mm and pitch diameter is Ø21.025721 mm. **Use dimensions** updates only crest diameter, pitch diameter and radial depth. All three remain editable. Revise the stock preparation and cutting zone to match before generating, or cancel the toolpath edit to keep the example intact.

For tapered threads, enter a physical pitch diameter at a known Z. Check the sign of diameter change toward −Z. Enter actual flat widths for a custom form. The [geometry references](04-Reuse-and-evidence.md#ideal-thread-section-references) explain the starting values and limits.

![Tapered example with the insert width comparison at pitch diameter](examples/thread-size.png)

The gold profile is the requested form. Toggle **Show T… at final depth** to compare the blue mounted insert. The blue dots are its intersections with the pitch line. Both shapes have the taper removed for comparison. The original metric ID example shows T7 spanning about 0.635 mm against a 0.750 mm target. A missing or incompatible tool leaves the ideal profile available.

The tool line compares the axial span of the mounted insert at final depth with half the pitch. A negative difference means the insert section is narrower than the ideal opening. Check your insert, setup, pitch diameter and radial depth. Editing pitch diameter alone changes the ideal section and the comparison. It leaves the cutting depth unchanged. This planar comparison excludes helix effects and fit tolerances.

### Review thread geometry

Open the [twin start](examples/twin_start.json), [metric ID](examples/bore_thread.json) or [tapered OD](examples/tapered_thread.json) example, then press **F5** and choose **Inspect**. For the tapered example, compare the end of preparation with the thread stage. The gold section is an idealized axial profile. Thread valleys give no clearance credit. The generated listing records synchronization intent in comments only.

In **Setup**, compare the radial thread depth error with the axial-equivalent phase error. Replay checks each start, pass and spring repeat against the requested schedule. It compares both ends of each straight drive, including the nose correction on tapered threads. For tapping, it checks hand, pitch, reserve and programmed reversal against the toolpath. These are comparisons of the draft with the job. They cannot establish physical thread fit, spindle tracking or actual reversal travel.

![Tapered thread inspection after the preparation pass](examples/thread-section.png)

## Planning baseline 0.1

1. [Decision register and worked cases](00-Review.md) covers cleanup, groove leave and handwritten code.
2. [Roughing comparison](01-Roughing.md) compares staircase, local exits, separate cleanup and parallel contours.
3. [Architecture](02-Architecture.md) defines service boundaries, toolpath families and the stock transaction.
4. [Build and qualification plan](03-Build.md) describes phase exits, risks and test priorities.
5. [Source boundaries and research evidence](04-Reuse-and-evidence.md) identifies pinned predecessors and independent checks.

## Tracking

- [Build gates](TRACKER.csv) · P0 through P12 and [offline RC audit](OFFLINE_RC.md).
- [Decisions and verification questions](QUESTIONS.csv) · four operator decisions and ten engineering evidence records.
- [Reuse ledger](REUSE.csv) · reference candidates only. No predecessor code transferred.

The journal, stepped bushing and two-start intent have offline regression cases. Earlier experiments motivate the architecture. Each production capability must earn its own acceptance evidence.

### Drawing an arc

For a 90° arc, select the endpoint row and choose **90° quadrant**. With millimeters selected, try a previous point at X20 Z0. Enter R2, start along Z and choose the upper-left quadrant. The gold dot marks the start and white marks the calculated endpoint at X24 Z−2. Review both coordinates before applying. Pick an arc row to edit its center or change it back to a line.

![Quarter arc with computed endpoint](examples/quadrant.png)

Select the row where the arc ends. **Tangent arc…** keeps both endpoints fixed. Choose the adjoining edge to match by clicking its picture. **Both** means the same circle fits both tangents. For example, in mm, join X10 Z0 to X16 Z−2 between a radial face and a cylinder running toward negative Z. R3.25 is tangent to the face. A smaller radius would overshoot an endpoint. **Arc by radius** offers both bounded sides and a calculated minimum. Increase the radius for a shallower arc. X is diameter, R is physical radius.

![Previous and next edge tangent choices](examples/tangency.png)

Click the theoretical corner and choose **Radius blend…** or **Chamfer…**. The **Break** column keeps R or C on the original row. Double-click that value to edit or use **Clear break** to remove it. **Chamfer…** measures equal distances back along the two edges, including arc length on a curved edge. **Max** uses the remaining length after adjacent breaks and leaves at least 0.00001 in or 0.0001 mm on each edge to preserve both vertex references. Review the proposed size before accepting it. Choose which end of the break takes the division. Editing a neighboring point rebuilds the trimmed wire. Previously saved explicit edges stay explicit.

### Check face-groove entry

In **Templates → Face groove**, edit T7. The first-cut limits use the **diameter at the blade center**, regardless of Q. These fields are optional. Enter both or leave both blank. For the example 2 mm blade, center limits of Ø14 to Ø15 correspond to inner edge diameters of Ø12 to Ø13 and outer edge diameters of Ø16 to Ø17. The editor shows both so you can compare with your tool drawing. Verify the supplier’s reference before converting any catalog numbers.

![Face blade limits and edge diameters](examples/face-tool.png)

Generate with **F5**. The example’s first roughing plunge is at Ø14.254 because the inner wall at Ø12 retains 0.127 mm radial leave. In **Setup** find *First removal* for the opening. Try center limits of Ø15 to Ø16 to see the rejected motion. With limits set, each tool must enter each opening within its own range. A new toolpath starts a new check. An air pass does not count. If the first material-removing command also moves radially, the entire command must fit. Check shank curvature, subsequent widening and actual clearance independently.

### Inspect remaining stock

Choose **Templates → Undercut review**, generate and open **Inspect**. The 4 mm opening is narrower than the 8 mm floor. The blade leaves two sections in the target. Choose **Focus area** to see both, then select a section to zoom to that flank. The setup sheet includes section bounds for incomplete full groove finishes.

![Both sections behind the opening](examples/undercut.png)

[View a single flank](examples/flank.png). The 2 mm extension is measured along Z for OD and ID grooves, radially for face grooves. Section area includes the residual at the nose radius. Evaluate additional toolpaths and tooling separately.

### Find a starting job

Open **Templates** and search for a tool, toolpath or example. Type `paired` to compare OD, ID and face grooves. Type `bushing groove` to jump to the first matching toolpath inside the stepped bushing. The arrow keys browse matching jobs. Change the toolpath above the preview to inspect another target on the original stock. Choose **Use template** to load the whole job. Check units and tool definitions before generating.

![Preview of two selected groove zones in the template browser](examples/templates.png)
