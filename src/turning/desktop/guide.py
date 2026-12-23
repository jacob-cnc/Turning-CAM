"""Offline examples with navigation by operation family and text search."""

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..domain import Family

TOPICS = {
    Family.PROFILE: "Face and turn a journal",
    Family.SPOT: "Spot, drill and ream",
    Family.DRILL: "Spot, drill and ream",
    Family.REAM: "Spot, drill and ream",
    Family.PART: "Grooves and parting",
    Family.GROOVE: "Profile groove",
    Family.RELIEF: "OD and ID split relief",
    Family.THREAD: "Thread dimensions",
    Family.QUICK: "Quick Moves and blocks",
    Family.BLOCK: "Insert an event or custom block",
}


class Search(QLineEdit):
    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride and event.key() in (
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            event.accept()
            return True
        return super().event(event)


class Guide(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.topics = QComboBox()
        self.topics.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.topics.setMinimumContentsLength(14)
        self.topics.setToolTip("Jump to an example or topic")
        row.addWidget(self.topics, 2)
        self.search = Search()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Find in help")
        row.addWidget(self.search, 2)
        button = QPushButton("Find next")
        row.addWidget(button)
        self.note = QLabel()
        row.addWidget(self.note)
        self.browser = QTextBrowser()
        layout.addWidget(self.browser)
        self.browser.setHtml(GUIDE)
        block = self.browser.document().begin()
        while block.isValid():
            if block.blockFormat().headingLevel():
                self.topics.addItem(block.text().strip(), block.position())
            block = block.next()
        self.topics.activated.connect(self.jump)
        self.search.returnPressed.connect(self.find_next)
        self.search.textChanged.connect(self.note.clear)
        button.clicked.connect(self.find_next)

    def jump(self, index):
        self.topics.setCurrentIndex(index)
        self.search.clear()
        cursor = self.browser.textCursor()
        cursor.setPosition(self.topics.itemData(index))
        self.browser.setTextCursor(cursor)
        bar = self.browser.verticalScrollBar()
        bar.setValue(bar.value() + self.browser.cursorRect().top() - 8)

    def show_topic(self, job, selection):
        group, index = selection or ("", 0)
        heading = {"tools": "Mounted tool geometry", "profiles": "Check the profile"}.get(
            group, "Start a job"
        )
        if group == "operations":
            op = job.operations[index]
            heading = TOPICS.get(op.family, "Start a job")
            if op.family == Family.PROFILE and op.internal:
                heading = "Face and bore"
            elif op.family in (Family.GROOVE, Family.RELIEF) and op.face:
                heading = "Face groove"
            elif op.thread and op.thread.starts > 1:
                heading = "Twin start"
            elif op.thread and op.thread.taper:
                heading = "Tapered OD thread" if not op.internal else "Thread dimensions"
        i = self.topics.findText(heading, Qt.MatchFlag.MatchStartsWith)
        self.jump(max(i, 0))
        self.search.setFocus()

    def find_next(self):
        query = self.search.text().strip()
        self.note.clear()
        if not query:
            self.search.setFocus()
            return
        old = self.browser.textCursor()
        if self.browser.find(query):
            return
        self.browser.moveCursor(QTextCursor.MoveOperation.Start)
        if self.browser.find(query):
            self.note.setText("Wrapped")
        else:
            self.browser.setTextCursor(old)
            self.note.setText("No match")


GUIDE = """
<h2>Start a job</h2>

<p>Press F1 with a tool, profile or toolpath selected to open its example. Choose a topic above
or type a word and press Enter to find the next match.</p>

<p>New (Ctrl+N) opens a fresh stock definition in the current units. Check diameter, rear and
front Z and the optional pilot. Undo restores the previous job. Add a tool from the example list
and confirm the actual dimensions.</p>

<p>On Rough, Diametric DOC sets the change in diameter for OD and ID turning. Enter 0.040 in for a 0.020 in radial step. Contour steps use half the entry normal to the profile. X plunges use Axial DOC for Z spacing. Choose # of roughing passes to distribute the depth by count. Finish allowance is a diameter value. For example 0.010 inch leaves 0.005 inch normal to the surface. Rough cleanup uses the roughing tool. Spring passes on Finish use the finishing tool.</p>
<p><b>Pick division.</b> Blue squares project existing vertices onto straight stock
boundaries at the same Z or onto vertical walls at the same X diameter. Pick a square
and a vertex in either order. A valid division inserts the anchor into the profile.
Undo removes the new vertex and its division together. Zoom in to separate close points.</p>
<p><b>Zones → Custom roughing order.</b> Select two or more zones, then move each entry
up or down. The list shows the zone number and axial range. Enabled facing runs first.
The cutter may use previously opened zones for access. The last stage clears remaining
material across shared boundaries. Cleanup and finish retain the selected scope. If a
zone is blocked, move the zone above it earlier or review the cutter and divisions.</p>
<p>OD Z roughing defaults to Front to back on new operations. For full profiles, temporary regions
separate the front journal, stock above a recess, the recess and the rear shoulder.
These regions do not change saved divisions. Custom roughing order takes priority.
Restricted selections and profiles without a usable automatic split retain their existing scope.
By depth
across profile keeps the original order for existing projects.</p>
<p>With Z roughing and cleanup, <b>Shorten empty cleanup exit</b> can stop a final empty axial feed after a short runout. It requires a checked diagonal retract and a clear route back. Cutting moves, chip pauses and finish passes stay intact. Leave it off to trace the full length.</p>
<p>Hover over the playback position or time slider to see the toolpath, pass, feed or rapid, and nominal move duration.</p>
<p><b>Templates.</b> Search by name, tool or toolpath. Try “bushing groove” to see the ID
groove in the stepped bushing. Use the arrow keys in the search box to browse. Select another
toolpath above the drawing to check its target on the original stock. Use template loads the
entire job in its own units. Undo returns to the previous job. Generate to see the actual cut
sequence.</p>

<p>Use + Profile to enter a closed section. Each row ends an edge from the previous row. The
first row closes the loop from the last point. Do not repeat the first point. Double-click
Incoming to choose contour for a part surface or boundary for a closure. Under Divisions connect
vertex IDs. Use + Toolpath to choose this profile, toolpath and starting tool. For a facing and
turning job select OD + face. Review the cutting data before accepting. A final part-off stays
last.</p>

<h2>Check the profile</h2>

<p>Start in the blank row. The next row appears as you type. Close Wire removes
the empty input row and connects the final vertex to the first using row 1’s incoming
role. Open Wire resumes entry. Ctrl+Z undoes a profile edit. Ctrl+Y or Ctrl+Shift+Z
redoes it. Accepting the editor commits the changes together as one project edit.</p>

<p>Click a vertex or its label in the drawing to select its table row. The highlighted line or
arc ends at that point. Hide Stock or Vertex IDs to reduce clutter. For a division, select Pick
division and click two vertices. Zoom in if they overlap. A valid connection appears under
Divisions. Remove its row to undo that draft division. Only accepting the editor changes the
project.</p>

<p><b>90° quadrant.</b> Select the row after the start. Enter a physical radius, choose the starting tangent and pick a quarter of the circle. Check the computed endpoint before applying. Arc by radius keeps both endpoints. Its two choices stay inside their X and Z limits. Increase the radius for a shallower arc. Select an arc row to edit its center and G2/G3 direction or restore a line.</p>
<p><b>Arcs and corners.</b> To keep both endpoints fixed, select the row at the end of the edge
and choose Tangent arc. Previous and Next refer to the adjoining edges. Both means the same arc
fits both sides. For example, use a radial face ending at X10 Z0, a line to X16 Z−2 and a
cylinder toward −Z in mm. R3.25 stays within the endpoints and touches the face tangentially.
Select the theoretical intersection and choose Radius blend or Chamfer. The Break column
shows R for radius or C for equal distance along each edge. Chamfer → Max uses the
shorter remaining edge after adjacent breaks. It keeps at least 0.00001 in or 0.0001 mm
of both edges. Check divisions after closing an open wire. Double-click the value to edit
or select Clear break. The original coordinates stay editable. Divisions attach at the start
or end of a break. Show problem locates invalid geometry. Row 1 closes the wire, so omit
a repeated last point.</p>

<h2>Face and turn a journal</h2>

<p>Start with the Journal template. Double-click a row to edit. Right-click to duplicate a tool
or profile, split edges, break corners, add a toolpath or change toolpath order. X is
diameter. Z is signed. All dimensional entries follow job units. Choose Inch or mm on the toolbar before entering dimensions. Switching units preserves physical dimensions and changes generated units. Review handwritten code separately.</p>

<h3>Inspect</h3>

<p>Generate with F5. Inspect shows the stock immediately after each modeled toolpath. Select a
toolpath from its list. Amber shows stock remaining in the target, including intentional
allowance. Focus area enlarges small remnants. After a rejected stock check, red marks the
conflicting section where available. The insert is shown at segment start. Edit the tool, zone
or sequence and regenerate. No rejected move becomes part of the listing.</p>

<p>For contact beyond a straight cutting edge, pink marks the noncutting section.
Inspect identifies the primary or secondary side and shows its usable length from nose tangency.
On a straight feed the contact distance describes only the rejected segment. Later motion can
require more edge. Verify the actual tool and mounting before editing a measurement. A different
tool or cut may be needed. Curved feeds show the configured length only.</p>

<p>After profile finishing, pick a remaining section in Inspect. Contact length measures how
far that stock touches each selected finish edge along its line or arc. For example, a 0.8 mm
nose can leave stock touching 0.8 mm of each adjacent edge at a sharp square shoulder.
This length does not measure radial thickness. Check the bounds and view before changing
the tool. Setup lists all measured contacts per section.</p>

<h3>Geometry</h3>

<p>Start at X0 Z.015 in. Return down the axis to Z0. Draw the face to X.250, then the land to
Z−.500, then the shoulder to X.375. Return along stock and close across the front. The incoming
role belongs to the endpoint. The first row defines the closing edge. For an arc provide both
center coordinates. The operator view has +Z to the right and +X down. G2 and G3 retain their controller direction.</p>

<p>Divisions join named vertices. J–K splits the land at Z−.250. Toggle IDs to inspect the
points. Zone choices belong to the toolpath. On Zones, teal marks permission. On Finish extent,
gold marks authored contour edges within the region or the explicit finish request. The first
click replaces All. Click again to toggle or use the checkboxes. At a shared corner, zoom or
pick the middle of an edge. Red marks an explicit request outside permission. These maps show
intent. Check generated moves and remaining material separately.</p>

<p><b>After a shared profile edit.</b> If a divider moves or two zones merge, compare the
original toolpath on the left with the edited profile on the right. Teal shows the selected
area and gold shows finish edges. Only the right view accepts picks. Zoom or pan either view
and use Fit both to compare at the same scale again. If only finish edges need review,
the verified zones stay selected and Finish extent opens first. Cancel at any toolpath
to keep the entire project as it was before the profile edit.</p>

<p><b>Split journal example.</b> Duplicate the toolpath. First select just the front cap on
Zones and keep Include face and Follow entire selected region enabled. This faces the full
blank. Explicitly selecting B → C finishes only from center to Ø.250 and can leave stock
obstructing the next pass. In the second toolpath disable Include face and select both land
zones. Select C → J and J → D for the journal without the shoulder, or leave the full finish
enabled. A divided land can leave a corner beyond the next toolpath’s authority. Select both
neighboring zones where appropriate. Advanced clearance under Stock sets positioning, feed
approach and minimum cushion.</p>

<h3>Cutting</h3>

<p>Enable either or both stages. .010 in diameter leave protects .005 in on each surface. .100
in diametric DOC gives a .050 in radial step and repeats until the remainder. Count mode spaces passes equally. Face roughing
comes first. Early face finish separates the finish strokes. Otherwise the finish follows the
face directly onto the land.</p>

<p><b>Finish selected spans.</b> On Journal, choose C and J under Finish extent to finish the
face and the first half of the land. The joining arc belongs to both surfaces. With early
finishing enabled, the face runs after face roughing and the arc starts the later land pass.
Choose C and D instead to leave J for another toolpath. The two spans are approached
separately. Choose the wall alone to leave face stock. Requested finish and spring passes apply
to an early face as well as the later profile. Inspect the small amount of material the nose may
remove next to a selected edge.</p>

<h3>Finish extent</h3>

<p>Zones grant material for the whole toolpath. Finish extent chooses the exact surfaces to
follow. On the journal, clear Follow entire selected region and pick only J → D. The whole
roughing region keeps its normal schedule. Finishing starts at Z−.250 and follows the rear half
of the land as far as the nose permits. Pick adjacent face and land edges together for a
continuous transition. The insert may touch neighboring material within the granted zone. A
missing edge or unproven exit stops generation.</p>

<h3>Review</h3>

<p>Use Ctrl+S to save, Ctrl+Shift+S to choose another file. F5 generates an offline review. Drag with the left or middle button to pan at any zoom. Roll to zoom. The blue dash-dot line is spindle center (X0). Purple dashes mark Z0. Grid hides only minor lines. F fits the job. F11 shrinks or restores the tree. The gold silhouette is the insert.
Playback follows programmed feed and RPM or synchronized lead. The slider represents nominal
motion time. Est. shows elapsed and total motion time in hours, minutes and seconds.
Playback speed changes viewing speed only. The green profile stays visible while the stock shading follows the cut. Selected finish edges appear in gold. Cutting edge traces each pass in dashed blue. Pink dashes show rapid travel. Play shrinks the project column. It stays narrow when playback pauses or ends.
Drag the left divider or press F11 to restore it. Generate opens G-code with the
current line highlighted. Use G-code beside Play to hide or show it. Prev line and Next line pause at motion endpoints, skipping setup
and comment lines. Several movements can share a G83 block and step together. Rapids use the imported INI path speed or 1500 mm/min (about 59 in/min) if missing.
Configured axis speeds also limit the estimate. Hover over the clock to check the rates.
If programmed motion exceeds an imported speed limit, hover over Setup for the affected
moves. Check sync highlights the largest relative synchronized overrun. These are estimates
from commanded motion. Actual tracking and acceleration remain unverified.
Acceleration, manual changes, waits and freeform blocks are excluded. Choose a speed multiplier
or pause to inspect kernel stock. Air feeds leave no cutting-edge trace. Nose center follows the mount anchor (tip for drills). Off hides paths. Setup reports blank and pilot
dimensions, tools in first-use order, toolpaths and remaining material, including any
unreachable sharp corners. In Save setup, select Setup sheet only as the file type to omit the draft
listing. Review any handwritten tool calls separately. Generated programs can command motion. No
controller connection.</p>

<p><b>Inspect · Wall check.</b> A toolpath changed the number of connected stock sections.
Inspect opens the first such toolpath unless you selected a different one. Pink marks a
portion of an earlier contour removed by this cut. Focus area zooms to remaining stock or,
when none remains in the target, to the pink spans. Setup reports their length and combined
X diameter and Z bounds. Disconnected spans can have gaps within those bounds.
In the Stepped bushing, inspect the ID groove to see where it cuts into the counterbore.
Planned overlaps are common. Check the drawing and cutting order. This comparison
does not measure minimum wall thickness or predict separation at parting.</p>

<p>Generate, then choose Save NGC to save the project JSON and same-name .ngc. In Projects, use CAM Files for JSON and G Code for NGC.
Choose Save NGC As from the Save NGC arrow to export a separate generated copy.
Project Save and Save as also include the current generated draft. With no current generation,
only JSON is saved and any existing NGC may be out of date. M2 ends the program. Verify the assumed start position, tool offsets and spindle setup before running. For eligible external threads, use Save NGC to explicitly export G33. Project saves leave threading companions unchanged. Unsupported thread types, taps and custom blocks remain simulation only.
Use Save as in Edit for your own changes.</p>
<p>After generating, open the arrow beside Save setup and choose Check saved setup or full review.
Select the exported .txt file. The check compares the current generated text, including any loaded
tool snapshot. When the review matches, it checks the same-name companion .ngc against
the replayed draft, including exact line endings. It reports outside project and snapshot changes
separately. Use Check NGC in Edit to compare the text in the editor with the generated draft.
Manual changes are allowed. Neither comparison runs or changes the program.</p>

<h2>Spot, drill and ream · millimeters</h2>

<p>Start with the matching template. T1 spots to Z−1.5. T2 drills to tip Z−24 in 5 mm pecks. T3
reams to Z−18 and returns at feed. Compare the conical pilot bottom with the flat end of the
reamed section. The Bushing section template assumes a Ø10 through pilot. The Stepped bushing
starts solid.</p>

<h2>Edit G-code</h2>
<p>Generate fills Edit with a copy of the generated listing until you edit or open a file.
In Edit, Ctrl+O, Ctrl+S and Ctrl+Shift+S apply to G-code. Elsewhere they apply to the project.
Ctrl+F or Ctrl+H opens Find and Replace. F3 finds the next match. Check NGC scans the current
text against project units and available tools. If you change T1 M6 to T2 M6, check that the
preceding TC_TOOL comment still describes the selected tool. The scan flags differing numbers
and a review header that disagrees with the first literal G20 or G21.
It also flags a G95 feed after M5 without a visible
M3 or M4 in simple single-spindle code. It cannot read spindle feedback or resolve macros. Use draft restores the generated copy.
Playback always follows generated moves. Edited and imported text is never simulated.</p>

<h2>Stepped bushing · millimeters</h2>

<p>Generate the Stepped bushing template. Blank Ø40, front Z.6, rear Z−46. T1 faces to Z0 and
turns two lands. A button smaller than the physical step can leave uncut strips. Reduce DOC or
increase pass count.</p>

<p><b>Spot and drill.</b> Select Pilot. T4 drills Ø10 to tip Z−42 in 5 mm pecks. The point
reaches full diameter at Z−39. Under Inspect, gold shows the tool point at its deepest position,
including any part outside the blank. Setup and Inspect list the programmed tip Z, full-diameter
Z and how many feed strokes removed material. An earlier pilot may already have removed some or
all of the stock. Explicit pecks use the stock front as the depth reference. Optional G83 draft
measures from the R plane and re-enters .254 mm above the prior depth. Check both the first
depth and the return behavior. The draft expands every child before it accepts the formatted
cycle. A spot has the same axial model with a shallower window and an appropriate point angle.
Set the angle and cutting reach under Tools. A rectangular flat bottom cannot be inferred from a
drill tip.</p>

<p><b>Ream.</b> Prepare Ø9.5 first. In the Spot, drill and ream template use T3, a flat 180° Ø10
reamer, to Z−18. Set peck to zero. The planner rejects a missing pilot or an unprepared blind
floor.</p>

<p><b>Boring.</b> Through uses T2 to Ø12 and Counterbore opens the front to Ø18. Reorder ahead
of Pilot to see an access failure. X roughing starts inside the pilot, Z roughing starts at the
front. Select Programmed X/Z to see programmed travel. The white ring follows the tool control
point used by the readout. On slopes and blends, the rounded nose contacts the work away
from this point. The stock outline shows the resulting surface.</p>

<h3>Grooves and parting</h3>

<p>In Stepped bushing (mm), T5 opens the internal groove at Z−8. T3 plunges 3 mm wide at Z−25
and cuts the relief at Z−15. With an exact width tool use finish only. A narrower rougher can
leave one common allowance. The kerf permits Z−35 to Z−32. The retained edge is the +Z wall at
−32. A 3 mm blade centers at −33.5. A 2 mm blade centers at −33 and makes one track. A wider
blade requires more room on the rear side. Leave Stop Ø blank to follow the selected profile to
Ø10.4 or enter Ø12 for a shallower cut. The web depends on the actual bore at this Z. Check the
material under the blade flat on the setup sheet. Physical separation is an operator
judgment.</p>

<h2>OD and ID recesses · millimeters</h2>

<p>T3 uses a .4 mm radius button and 1.2 mm diametric DOC (0.6 mm radial). The first cut connects both pockets. At
the next level the planner retracts to clear the land from Z−9 to −14 before entering the second
pocket. The ID version starts with a Ø10 pilot and a modeled 3 mm bar. Change the bar to 8 mm to
see the access failure. Choose Z for longitudinal levels or X to plunge radially at successive Z
stations. In X the opening plunge can engage the full insert width. A .6 mm axial DOC then
advances the station .6 mm toward the rear wall until the last smaller step. Equal count
includes both wall stations. Try 31 passes for these examples. Air cuts may be omitted. Each X
cut returns at feed before moving to the next station. Compare the remaining material with
cleanup disabled and finish off.</p>

<p><b>Overhanging rear wall.</b> In OD or ID recesses change only the last vertex V7 from Z−22
to Z−19. Keep the floor end at Z−22. With Z roughing, a straight radial withdrawal would hit the
slope. Look for a feed return along the cut before the tool comes out. Setup shows the return
station. Check residual corner stock under Inspect.</p>

<p><b>Divided recesses.</b> Open either divided template. The two outer pockets belong to one
toolpath. The 5 mm land from Z−14 to Z−9 stays at stock diameter. Inspect the zone selection in
Toolpaths and the two divisions in Geometry. Compare Z, X and contour cuts. Inspect the stock
along each division where finishing ends at the wall vertex. A division limits permission and
does not add a finish edge.</p>

<p><b>Shoulder retracts.</b> A clear radial return can start with a short 45° feed away
from the shoulder. X shows twice the radial distance. Adjacent X roughing passes can link
along Z at the same clearance diameter without returning to the front. In recesses this also applies
between Z cuts after the tool has withdrawn clear of the wall. These alternatives
must clear the remaining stock, insert and modeled bar. A radial shoulder cut that still removes
material stays at feed. Review the final return before cleanup or a tool change.</p>

<p><b>Peck roughing.</b> On Rough, check Peck length for optional chip breaking. Start with
0.250 in or 6.35 mm. The interval follows physical tool travel along the primary rough feed,
including the initial feed clearance. X travel uses radius distance. Contours carry distance
through lines and arcs. Each feed run resets the interval. G4 pauses in place for the time
equivalent of 2½ turns at programmed RPM, for example 1.25 s at 120 RPM. A manual spindle
speed change does not change this time. There is no final pause or peck retract. Rough facing
uses the same setting. Rough cleanup uses the same peck length, including when it replaces the last Z pass. Finish and spring passes remain continuous.</p>

<p><b>Contour roughing.</b> Select contour to follow successive offsets. An early level can have
two separate cuts before the land joins the paths. Nose radii can leave corner stock beyond the
next level’s normal depth. With fixed DOC and Rough cleanup enabled, the planner can insert
bounded corrective cuts. With # of roughing passes, contour, X and Z use evenly spaced levels.
No corrective levels are added. Contour follows the rough profile on the final level.
For counted Z roughing, Cleanup on last pass replaces the final straight pass. Three levels give
two straight passes and one rough profile trace. One level gives the profile trace alone.
Facing has its own schedule. X roughing and fixed DOC retain separate optional cleanup. Setup flags areas where removal
extends beyond the nominal layer. This is a geometry advisory, not a measurement of cutting load.
Try five counted levels in the OD recess template and review the X and Z limits in Setup.</p>

<h2>Face groove · millimeters</h2>

<p>T7 uses Q7 at blade center, Q2 on the smaller diameter or Q3 on the larger. The annular
section spans Ø12 to Ø22, Z0 to Z−4. Compare progressive and staggered pecks with traverse. For
the 2 mm blade try 75% width, 1.5 mm maximum step, .5 mm minimum overlap or three plunges. Each
fits the two walls and divides the space evenly. Automatic uses the flat edge between nose radii
as the maximum step. Counts include both walls. A positive peck with zero chip withdrawal
returns fully between cuts. Try a .2 mm withdrawal on a 2 mm peck to back out at feed and resume
on the same track. The last peck returns fully. Traversing the floor requires a side-cutting
blade. Open T7 in Tools. The optional first-cut limits refer to blade center diameter,
independent of Q. For this example the first roughing cut is at Ø14.254 because of the .127 mm
wall leave. Try limits of 14 and 15 mm, then 15 and 16 mm. Convert an outer-edge diameter to
center by subtracting one blade width, or add one width to an inner-edge diameter. Check the
tool supplier's reference first. Blank limits skip this check. Verify shank curvature and
widening clearance separately.</p>

<p><b>Finish path.</b> With Finish enabled, Repeat pattern uses the same spacing and pecks as
roughing. Other choices make unpecked finish strokes. Try Continuous to plunge at the inner
wall, traverse and feed out at the outer wall. Split at center enters from each wall toward the
middle. Separate walls and floor follows both walls separately, then traverses the flat floor.
Walls only stops short of the floor. Floor only stays inside both walls. Both retain the shared
leave on the omitted surface. For .254 mm diameter leave, expect .127 mm remaining there. Review
residuals under Inspect. Ensure an open groove before a finish-only pass. The blade still cuts
any intervening stock in its path.</p>

<h3>Profile groove</h3>

<p>Choose OD, ID or Face profile groove. Draw a closed section with a single straight opening
toward the tool. The OD example opens from Z−12 to Z−4 on Ø20 stock. Use 1 mm chamfers, walls at
Z−11 and −5, and R1 transitions to a Ø12 floor. The ID version opens in a Ø12 pilot and the face
version spans Ø12 to Ø28. A 2 mm blade has .2 mm corners. Continuous follows the compensated
shape, including both R.8 anchor arcs. Switch to Split to meet in the middle. With progressive
or staggered plunges, Follow rough profile cleans the steps before finishing. Positive peck
bounds the cleanup cut normal to the surface. Disable cleanup for a plunge-only rougher and
check the stock before finishing. Traverse roughing follows the shape after any intermediate
depth steps. Disable side cutting to see the profile check. For this profile, Walls only follows
the flanks into the blends, stopping at the shared floor leave. Floor only stays on the central
flat, inset from both tangencies. Plunge-only patterns can leave ribs or corner stock. Inspect
the remaining section, especially after increasing blade width.</p>

<p><b>Undercut review.</b> Generate the Undercut review template and open Inspect. A 4 mm
opening hides an 8 mm floor. Choose a remaining section to focus on one flank. Each extends 2 mm
past its side of the opening. The area includes corner stock. The distance measures the maximum
extension along Z or, on a face groove, in physical radius. It does not specify a cutting depth.
Check tool access separately. Choose All remaining sections to return to the full view.</p>

<h3>OD and ID split relief</h3>

<p>From Z−5 to Z−10, T7 roughs a 5 mm window with a 2 mm blade. T8 uses a 1.6 mm blade for two
finish layers and a spring pass. The ID example starts in a Ø12 pilot. Disable lateral cutting
on T8 to see the traverse check.</p>

<h2>External threading · LinuxCNC G33</h2>
<p>Single-start straight right-hand OD threads use consecutive G33 drive and withdrawal moves.
Use Save NGC As for an explicit export. Project saves leave companion programs unchanged.
K is travel per revolution along each move. Phase references are for replay only.
Verify encoder index, spindle feedback, available acceleration and actual tooling separately.
Tapered, left-hand, internal and multiple-start threads stay in simulation.</p>

<h2>Twin start · inches</h2>

<p>T6 follows a two-start .0625 pitch with .125 lead. Both passes use Z.25 entry and Z0 to Z−1
usable span. Enter physical pitch, not TPI. Check pitch diameter between root and crest, flank
angle and pullout. The gold thread section is idealized. SYNC records are review comments
only.</p>

<h2>Quick Moves and blocks</h2>

<p>Duplicate Face and turn. Set type to Quick Move and choose the tool and feed under Move tool.
For T1 on the inch journal, enter Start X.5 Z.1, G0 X.4 Z.1 then G1 X.4 Z.05. A rapid crossing
stock fails. Centers use absolute X diameter and Z. Custom block M0 preserves stock. Freeform
text such as G1 X0 leaves stock unknown. Confirm the actual pose, modal state and conservative
envelope before resuming. Never treat the listing as machine code.</p>

<p><b>Detach a journal.</b> Generate the journal and right-click Face and turn → Detach to Quick
Moves. Open the two fixed groups to inspect the different feed settings. Centers are absolute.
G1 air, G2 air and G3 air must clear stock at feed. Ordinary feeds may cut within the selected
zones. The moves stay fixed when geometry changes. Check each group under Inspect after a
profile or tool edit. Green shows modeled removal by this group. The dashed outline shows
where cutting is allowed. The group may leave material there. Setup lists the cutting rows
in the Quick Moves table, counting Start as row 1. Station and park travel do not count.
Undo restores the generated toolpath.
Drilling cycles become individual moves. Reaming, threads and parting retain their required
checks and cannot be detached.</p>

<h2>Face and bore</h2>
<p><b>Already faced?</b> Choose ID and leave Include face off. Draw the entrance chamfer
or radius as part of the bore profile. For example, with stock front Z0 and a bore at Ø18,
a 1 mm radius at a theoretical corner on Z+0.35 can intersect the face and run onto
the wall at Z−0.65. Keep the original corner. The planner trims against stock.
Choose ID + face when you also want to machine the face from the stock OD.</p>

<p>Open Face and bore. The stock has a 10 mm through pilot. From stock diameter 40 at Z0 draw
the face inward to diameter 18. Follow the bore to Z−12 and return to diameter 10. Close the
region to the axis and across the stock front at Z0.6. Enable ID and Include face with the full
finish. The two shallow facing passes come first. Watch the final feed join face to bore on an
arc. Enable Finish face before profile roughing to move that face cut earlier. For a broken edge
try Blended bore entrance. The 1.5 mm chamfer has R0.35 rounds at both ends. The 0.4 mm nose
follows two R0.75 arcs. Select the chamfer and both rounds under Finish extent to trace that
entrance separately when access permits. The bar must clear both walls and the uncut face.
Reduce axial depth or revise the setup if the bar interferes.</p>

<p><b>Finish only selected surfaces.</b> In Face and bore open Finish extent. Select the radial
face ending at X18 Z0 and the bore wall ending at X18 Z−12. Leave the floor unselected. The
final pass follows the face and rounds into the bore, leaving floor stock. Select only the wall
to leave face stock too. With early finishing, the selected face runs before bore roughing and
the joining arc stays with the later wall cut. The checkbox has no effect if no face edge is
selected. For a shorter span, split an edge in the profile first. Inspect remaining stock at
both ends. The insert nose can touch neighboring material.</p>

<h2>Turn a taper from the face</h2>

<p>Try Face to taper. The wall goes directly from diameter 0.100 to 0.330 in over 0.500 in. The
intermediate vertex is on the same line. The last Z roughing cut reaches the tool center at the
front tangency. In Reverse taper the wider end blocks a straight feed from the front. Compare
the radial cuts with Strategy X. Check tool access and any residual at the shoulder.</p>

<h2>Traverse across a raised land</h2>

<p>Generate OD interrupted groove. Select the whole profile to cut across the top of the land.
At 0.5 mm depth increments the first two levels span the opening. Below the land, watch the
blade withdraw between pockets. The final contour follows both blends. To leave the land
untouched, use paired grooves instead.</p>

<h2>Groove two separate openings</h2>

<p>Generate OD paired grooves. Open Zones to see both outside pockets selected and the middle
land excluded. Each stage visits the front opening first, then the rear opening. A face groove
visits the outer diameter first. Check the square bottom for residual corner material. The
second opening uses R1 blends. Plunge counts apply to each opening separately. Use separate
toolpaths if their tools or approach directions differ.</p>

<h2>Mounted tool geometry</h2>

<p>Open Journal and edit T1. Enter DNMG442 or DNMG 15 06 08 in Designation. Review the
reference, then press Enter or Fill fields to copy its name, inscribed circle, included angle
and nose radius. Every value remains editable. Unknown codes require manual entry. Verify the
insert against its supplier drawing and set mount, Q and usable lengths independently.</p>

<p>Try CCGT09T302 or CCGT 3(2.5)0. For a smaller insert, try CCGT060204. The previous measured lengths stay in place. Recheck both against the usable straight sides before saving.</p>

<p>Click the gold straight edge for primary length or teal for secondary. Measure each from nose
tangency to the last usable point. Zero disables one straight edge. The pink cross is the
control point. In Bushing section, edit the button and toggle individual quadrants. Gold may
cut. All edges and the modeled boring bar remain in clearance checks.</p>

<h2>Tool snapshots</h2>

<p>Right-click Tools to load a geometry snapshot, including a file from an operator-maintained
local Git checkout. The loaded copy stays in memory across project changes until you disconnect
or load a replacement. Reload to see external edits. No offsets, network access or controller
writes are involved. The tool tree and Setup show advisories for referenced T numbers. Check NGC
compares structured tool comments with the loaded snapshot, or with project tools when
disconnected. It flags a changed or unavailable snapshot file and continues using the loaded copy. Its unit comparison always uses project units. You can still plan a job with
future tooling.</p>

<p>Try saving Journal tools as a new snapshot. Edit T1 nose radius and load the saved file.
Compare the highlighted dimensions in job units. To preserve both definitions, enter 7 beside T1
and add the incoming definition as T7. Existing toolpaths still use T1. Undo reverses the
batch. To share your own additions choose Export additions and select a fresh file name. The
original catalog stays untouched. When appending a project, only the incoming typed references
are renumbered. Check handwritten tool calls yourself.</p>

<h2>Thread dimensions</h2>

<p>In Metric ID thread, edit the toolpath and open Thread → Calculate dimensions. Choose Major
Ø at start, enter 22 mm, then Fill basic flats. With 1.5 mm pitch, the basic bore is Ø20.376202
and pitch Ø21.025721. Use dimensions copies the crest, pitch diameter and radial depth to the
draft. All remain editable. Cancel the editor to keep the original example. Changing the crest
also requires matching preparation and zone geometry.</p>

<p>Use Show tool at final depth to compare the mounted insert in blue with the requested form
in gold. The blue dots show where the insert crosses the pitch diameter. The target space
width here is half the pitch. In the original Metric ID example, T7 spans about 0.635 mm
against a 0.750 mm target. Check the tip radius, mount and thread specification. Changing
pitch diameter alone does not move the insert. The view removes the taper from both shapes.
It does not account for helix angle or certify the thread fit.</p>

<p>For NPT enter a physical pitch diameter and its reference Z. The signed diameter taper toward
−Z transfers it to the usable start. Check the sign for your setup. For custom threads enter
both axial flat widths. The dashed line shows pitch diameter. A calculator result is ideal
geometry. Check fit, root shape, actual tool and gauge data separately.</p>

<h2>Thread setup</h2>
<p>With machine velocity limits loaded, Generate checks each synchronized pullout.
When a move exceeds the limits, review the maximum whole RPM for each affected toolpath.
Yes revises those thread speeds and regenerates. Cancel leaves the job unchanged without
a new program. The calculated ceiling covers velocity and spindle speed. Verify acceleration,
spindle tracking, tool setup and clearance separately.</p>
<p>For an OD threading insert touched on its left shoulder in Z and tip in X, select Q6
and enter the measured positive Z shoulder-to-tip distance on the tool. Zero retains
standard Q coordinates. In Thread, shoulder clearance defaults to 0.010 in (0.254 mm).
CAM finds the first flat relief below the root ending in a square shoulder behind the
usable end. Enter Shoulder Z to cross-check the detected wall. Pullout begins at usable
end. Its programmed endpoint is shoulder Z plus clearance. The tip is farther toward
Z+ by the tool offset. Check both positions and the actual holder before export.</p>

<p>Choose one Thread tool and RPM. Pitch means the spacing between adjacent crests. Enter pitch
directly or use Enter TPI. Lead equals pitch times the number of starts. Every start uses the
same usable Z span. Entry is added ahead of that span, then pullout continues toward negative Z.
Enter crest and pitch diameters at the usable start. Enter taper as signed diameter change per
unit toward negative Z. The gold inspection section uses ideal flats. It grants no clearance in
the stock model.</p>

<p><b>Metric ID thread.</b> T7 cuts a left-hand example on a Ø20 pilot. Pitch Ø20.9, 1.5 mm
pitch, .9 mm radial depth, Z0 to Z−24. The entry begins at Z7. Reduce the pilot to Ø19 to see
the preparation check. The clearance model includes the opposite wall.</p>

<h3>Tapered OD thread</h3>

<p>The first Quick Move uses a button to prepare the 1 in 16 diameter taper. The 14 TPI example
uses T6. Remove preparation to see a crest mismatch. Dimensions illustrate the NPT angle and
taper only. Obtain fit, gauge and tooling data independently. The post records drive distance,
phase and hand as review comments only. Offline replay cannot qualify a spindle.</p>

<h2>Insert an event or custom block</h2>

<p>Right-click a toolpath and choose Insert event or block. For a standard setup choose Pause,
Optional stop, Mist on, Flood on or Coolant off. The draft records these as comments. Verify
actual machine mappings. Handwritten coolant commands remain opaque.</p>

<p>For a named routine choose Handwritten block, enter its text, then name it under Toolpath.
Duplicate to make an independent copy. Confirm each occurrence separately. Rewriting text clears
recovery. After a unit change rewrite or explicitly verify the text before enabling it. No
automatic conversion is attempted.</p>

<p>A final unknown block needs no recovery. To continue, confirm the unchanged setup, modes,
work coordinates and tool pose at the next entry. Confirm the conservative blank or select
Removal only to retain the incoming material envelope. Use that option only when the routine
cannot move the work or add material. No credit is taken for unverified cuts. An unknown
incoming envelope cannot be retained.</p>

<h2>Manual changes and final park</h2>

<p>Right-click Stock to save the change default and park under a machine name. Load a file to
compare. Review and apply copies those work positions in one undoable edit, preserving
individual overrides. New templates offer the same choice. Saved projects retain their own
values when opened. Disconnecting leaves copied positions in place.</p>

<p>If the loaded machine file changes or becomes unavailable, Generate and the Stock menu
flag it. Right-click Stock → Reload machine defaults to refresh the comparison.
Review and apply defaults is a separate step. Check the proposed limits and positions,
including any blanks that will clear a project default. Undo restores the previous project
values. A directly imported INI is a snapshot. Read it again to refresh its limits.</p>

<p>Generate a Stepped bushing. Open Stock → Tool changes and park. Try work X diameter 70, Z20
mm as the change default, and X72, Z24 as final park. The example is for review only. Leave
individual rows blank to inherit the default. Fill both coordinates to override one change.
Same-number stages do not require a change.</p>

<p>If a saved override no longer matches, choose Review tool changes in Inspect. The change
number counts swaps within the receiving toolpath. Compare both T numbers and the change
number, especially when a tool pair repeats. Clear stale overrides leaves matching positions,
the default and final park intact. Review the current rows, click OK and generate again.
For example, if a saved T1 → T4 now reads T2 → T4, the old position will not transfer.
Use Cancel to keep the original assignments or Undo to revert an accepted edit.</p>

<p>Generate again. The first tool is assumed at the stated work position. The outgoing tool
travels to the change point. After the manual swap, the operator must establish that work
position with the new tool. Inspect both legs and check actual offsets, machine limits and
physical clearance. No machine-coordinate or offset motion is inferred. Blank defaults leave
new-tool entry positions unconnected.</p>

<h2>Optional chuck reminder</h2>

<p>Enter chuck face Z in work coordinates under Stock. Leave it blank to disable. For example, a
face at Z−1.000 in puts the dashed guide at Z−.875 in. The solid amber line marks the face.
Distant guides can be outside the view. Setup lists approaches closer than .125 in (3.175 mm)
using the modeled insert, bar or axial tip. It includes rapid travel. A negative gap is behind
the face. This does not model jaw positions, a hollow spindle, custom code or actual setup.
Confirm clearance manually. The reminder never changes motion.</p>
"""
