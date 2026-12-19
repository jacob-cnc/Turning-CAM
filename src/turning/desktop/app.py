"""Project editor, revision-bound background planning and offline review."""

from argparse import ArgumentParser
from concurrent.futures import CancelledError
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QSignalBlocker, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..advisory import chuck_approaches
from ..cancellation import cancellable, checkpoint
from ..domain import Family, Job, Operation, uid
from ..examples import bushing, journal, stepped, template_choices, twin_start
from ..geometry import corner, insert_vertex, resolve
from ..planner import generate
from ..playback import RAPID_MM_MIN, Timeline
from ..post import draft
from ..report import assemble, setup, unfinished_grooves, with_catalog
from ..stock import Rejected
from ..storage import dumps, loads, save
from . import create, templates
from . import machine as defaults
from .edit import Editor, change_profile
from .inspection import Inspection
from .scene import Preview

__all__ = ["Window", "bushing", "journal", "main", "startup", "stepped", "twin_start"]


@dataclass
class Document:
    """File binding shared only by revisions of the same project."""

    saved: Job | None = None
    path: Path | None = None
    digest: str | None = None

    @classmethod
    def read(cls, path):
        source = path.resolve(strict=True)
        raw = source.read_bytes()
        return cls(loads(raw.decode("utf-8-sig")), source, sha256(raw).hexdigest())


class Worker(QThread):
    progress = Signal(str)

    def planning(self, ordinal, count, name):
        self.progress.emit(f"Planning operation {ordinal}/{count} · {name}")

    def replaying(self, ordinal, count, name):
        # Keep the UI event queue bounded on jobs with thousands of passes.
        if ordinal in (1, count) or ordinal % max(1, count // 100) == 0:
            self.progress.emit(f"Checking draft stroke {ordinal}/{count} · {name}")

    def __init__(self, job):
        super().__init__()
        self.job = job
        self.error = None
        self.diagnostic = None
        self.discard = False

    def cancel(self):
        self.discard = True
        self.requestInterruption()

    def run(self):
        try:
            from ..remaining import changes
            from ..replay import replay

            with cancellable(lambda: self.discard or self.isInterruptionRequested()):
                result = generate(self.job, progress=self.planning)
                checkpoint()
                self.progress.emit("Preparing draft listing…")
                code = draft(result)
                checkpoint()
                evidence = replay(result, code, progress=self.replaying)
                checkpoint()
                self.progress.emit("Preparing setup and stock review…")
                sheet = setup(result, evidence)
                changes_by_op = changes(result)
            self.result, self.code, self.evidence = result, code, evidence
            self.setup_text, self.stock_changes = sheet, changes_by_op
        except CancelledError:
            self.discard = True
        except Exception as e:  # noqa: BLE001 - report native kernel errors to UI thread
            self.error = str(e) or type(e).__name__
            if isinstance(e, Rejected):
                self.diagnostic = e.diagnostic


class Window(QMainWindow):
    def __init__(self, job=None, *, document=None):
        super().__init__()
        self.resize(1180, 750)
        self.setStyleSheet("""
        QWidget {background:#101b27;color:#e0ebf6;font:10pt 'Segoe UI';}
        QTreeWidget,QPlainTextEdit,QTextBrowser,QTableWidget {background:#121f2e;border:0;padding:8px;}
        QTreeWidget::item {padding:7px 2px;}
        QTreeWidget::item:selected {background:#195268;}
        QScrollBar {background:#0e1824; width:10px;height:10px;}
        QScrollBar::handle {background:#304760;border-radius:4px;}
        QToolButton:checked {background:#20645f;}
        QToolBar {spacing:4px;border:0;padding:7px;}
        QToolButton,QPushButton,QLineEdit,QComboBox,QTabBar::tab {padding:6px 10px;background:#22364a;border:1px solid #344b61;border-radius:4px;}
        QToolBar QToolButton {padding:6px 5px;}
        QTabBar::tab:selected,QToolButton:hover,QPushButton:hover {background:#185764;}
        QToolButton:disabled,QPushButton:disabled {color:#70869b;}
        QCheckBox {spacing:7px;min-height:24px;}
        QCheckBox::indicator {width:18px;height:18px;background:#142638;border:1px solid #86a7bd;border-radius:4px;}
        QCheckBox::indicator:checked {background:#63dbc0;border-color:#63dbc0;}
        QCheckBox::indicator:hover {border-color:#ffffff;}
        QCheckBox::indicator:focus {border:2px solid #ffd37a;width:16px;height:16px;}
        QCheckBox::indicator:disabled {background:#192634;border-color:#455b6d;}
        QCheckBox::indicator:disabled:checked {background:#748b99;}
        QCheckBox:disabled {color:#879cae;}
        QPlainTextEdit {font:10pt Consolas;}
        QStatusBar {padding:5px;color:#7cdecb;}
        """)
        self.closing_after_cancel = False
        self.job = job if job is not None else journal()
        self.document = document or Document(self.job)
        self.snapshot = None
        self.machine = None
        self.worker = None
        self.undo_stack = []
        self.redo_stack = []
        self.index = 0
        self.timer = QTimer(self)
        self.timer.setInterval(24)
        self.timer.timeout.connect(self.tick)
        toolbar = self.addToolBar("Project")
        toolbar.setMovable(False)

        def action(name, callback, key=None, toggle=False):
            a = QAction(name, self)
            a.setCheckable(toggle)
            if key:
                a.setShortcut(key)
            a.triggered.connect(callback)
            toolbar.addAction(a)
            return a

        action("Templates", self.templates)
        action("Open", self.open_file, "Ctrl+O")
        self.save_action = action("Save", self.save_current, "Ctrl+S")
        action("Save as", self.save_file, "Ctrl+Shift+S").setToolTip(
            "Save as (Ctrl+Shift+S) · Save current project (Ctrl+S)"
        )
        action("Undo", self.undo, "Ctrl+Z")
        action("Redo", self.redo, "Ctrl+Y")
        toolbar.addSeparator()
        action("Edit", self.edit, "Return")
        self.run_action = action("Generate", self.plan, "F5")
        run_button = toolbar.widgetForAction(self.run_action)
        run_button.setMinimumWidth(86)
        run_button.setStyleSheet(
            "QToolButton {background:#17675e;border-color:#36958a;}"
            "QToolButton:hover {background:#237b71;}"
        )
        self.export_action = action("Report", self.export)
        toolbar.addSeparator()
        self.ids = action("Vertex IDs", self.redraw, None, True)
        self.focus = action("Focus", lambda on: self.navigator.setVisible(not on), "F11", True)
        action("Fit", lambda: self.preview.fit(), "F")
        self.paths = action("Paths", self.redraw, None, True)
        toolbar.addSeparator()
        action("Append", self.append)
        action("Check NGC", self.check_file)
        split = QSplitter()
        self.setCentralWidget(split)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.context_menu)
        self.tree.setMinimumWidth(210)
        self.tree.itemDoubleClicked.connect(self.edit)
        self.tree.currentItemChanged.connect(self.select)
        self.navigator = QWidget()
        nav = QVBoxLayout(self.navigator)
        nav.setContentsMargins(0, 0, 0, 0)
        actions = QHBoxLayout()
        actions.setSpacing(2)
        nav.addLayout(actions)
        for label, callback, tip in [
            ("New", create.project, "New project (Ctrl+N)"),
            ("+ Tool", create.tool, "Add a program tool"),
            ("+ Profile", create.profile, "Draw a closed machining profile"),
            ("+ Op", create.operation, "Add an operation"),
        ]:
            button = QPushButton(label)
            button.setToolTip(tip)
            if label == "New":
                button.setShortcut("Ctrl+N")
            button.clicked.connect(lambda checked=False, fn=callback: fn(self))
            actions.addWidget(button)
        nav.addWidget(self.tree)
        split.addWidget(self.navigator)
        self.tabs = QTabWidget()
        split.addWidget(self.tabs)
        split.setSizes([265, 915])
        page = QWidget()
        col = QVBoxLayout(page)
        self.preview = Preview()
        self.preview.picked.connect(self.identify)
        self.preview.crowded.connect(
            lambda: self.statusBar().showMessage(
                "Several vertices overlap. Zoom in or click a label.", 5000
            )
        )
        col.addWidget(self.preview)
        self.source = QLabel()
        self.source.setTextFormat(Qt.TextFormat.PlainText)
        self.source.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.source.setStyleSheet("color:#82e9d5;font:10pt Consolas;")
        col.addWidget(self.source)
        row = QHBoxLayout()
        col.addLayout(row)
        self.play = QPushButton("Play")
        row.addWidget(self.play)
        self.play.clicked.connect(self.toggle)
        self.speed = QComboBox()
        for rate in (0.25, 0.5, 1, 2, 5, 10):
            self.speed.addItem(f"{rate}×", rate)
        self.speed.setCurrentIndex(2)
        self.speed.setToolTip(
            f"Nominal feed and RPM. Preview rapids assume {RAPID_MM_MIN:g} mm/min. Excludes acceleration, waits and tool changes."
        )
        row.addWidget(self.speed)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100000)
        self.slider.valueChanged.connect(self.seek)
        row.addWidget(self.slider)
        self.slider.sliderPressed.connect(self.pause)
        self.readout = QLabel("Z →    X Ø ↑")
        self.readout.setMinimumWidth(320)
        row.addWidget(self.readout)
        self.tabs.addTab(page, "Section")
        self.inspection = Inspection()
        self.tabs.addTab(self.inspection, "Inspect")
        self.sheet = QPlainTextEdit()
        self.sheet.setReadOnly(True)
        self.tabs.addTab(self.sheet, "Setup")
        self.code = QPlainTextEdit()
        self.code.setReadOnly(True)
        self.tabs.addTab(self.code, "Draft listing")
        self.tabs.currentChanged.connect(self.follow_source)
        helpbox = QTextBrowser()
        helpbox.setHtml("""<h2>Start a job</h2>
        <p>New (Ctrl+N) opens a fresh stock definition in the current units. Check diameter, rear and front Z and the optional pilot. Undo restores the previous job. Add a tool from the example list and confirm the actual dimensions.</p>
        <p><b>Templates.</b> Search by name, tool or operation. Try “bushing groove” to see the ID groove in the stepped bushing. Use the arrow keys in the search box to browse. Select another operation above the drawing to check its target on the original stock. Use template loads the entire job in its own units. Undo returns to the previous job. Generate to see the actual cut sequence.</p>
        <p>Use + Profile to enter a closed section. Each row ends an edge from the previous row. The first row closes the loop from the last point. Do not repeat the first point. Double-click Incoming to choose contour for a part surface or boundary for a closure. Under Divisions connect vertex IDs. Use + Op to choose this profile, operation and starting tool. For a facing and turning job select OD + face. Review the cutting data before accepting. A final part-off stays last.</p>
        <h2>Check the profile</h2><p>Click a vertex or its label in the drawing to select its table row. The highlighted line or arc ends at that point. Hide Stock or Vertex IDs to reduce clutter. For a division, select Pick division and click two vertices. Zoom in if they overlap. A valid connection appears under Divisions. Remove its row to undo that draft division. Only accepting the editor changes the project.</p>
        <p><b>Arcs and corners.</b> To keep both endpoints fixed, select the row at the end of the edge and choose Tangent arc. Previous and Next refer to the adjoining edges. Both means the same arc fits both sides. For example, use a radial face ending at X10 Z0, a line to X16 Z−2 and a cylinder toward −Z in mm. Replacing the line gives R3.25 tangent to the face or R2.166667 tangent to the cylinder. For a known radius at a vertex, Round corner trims both neighbors. Chamfer measures equal distances along them. Reassign attached divisions first. Recheck tangencies after later edits.</p>
        <h2>Face and turn a journal</h2><p>Start with the Journal template. Double-click a row to edit. Right-click to duplicate a tool or profile, split edges, break corners, add an operation or change operation order. X is diameter. Z is signed. All dimensional entries follow job units. Change the display unit under Stock.</p>
        <h3>Inspect</h3><p>Generate with F5. Inspect shows the stock immediately after each modeled operation. Select an operation from its list. Amber shows stock remaining in the target, including intentional allowance. Focus area enlarges small remnants. After a rejected stock check, red marks the conflicting section where available. The insert is shown at segment start. Edit the tool, zone or sequence and regenerate. No rejected move becomes part of the listing.</p>
        <h3>Geometry</h3><p>Start at X0 Z.015 in. Return down the axis to Z0. Draw the face to X.250, then the land to Z−.500, then the shoulder to X.375. Return along stock and close across the front. The incoming role belongs to the endpoint. The first row defines the closing edge. For an arc provide both center coordinates and CW or CCW in the Z-right, X-up view.</p>
        <p>Divisions join named vertices. J–K splits the land at Z−.250. Toggle IDs to inspect the points. Zone choices belong to the operation. On Zones, teal marks permission. On Finish extent, gold marks authored contour edges within the region or the explicit finish request. The first click replaces All. Click again to toggle or use the checkboxes. At a shared corner, zoom or pick the middle of an edge. Red marks an explicit request outside permission. These maps show intent. Check generated moves and remaining material separately.</p>
        <p><b>Split journal example.</b> Duplicate the operation. First select just the front cap on Zones and keep Include face and Follow entire selected region enabled. This faces the full blank. Explicitly selecting B → C finishes only from center to Ø.250 and can leave stock obstructing the next pass. In the second operation disable Include face and select both land zones. Select C → J and J → D for the journal without the shoulder, or leave the full finish enabled. A divided land can leave a corner beyond the next operation’s authority. Select both neighboring zones where appropriate. Advanced clearance under Stock sets positioning, feed approach and minimum cushion.</p>
        <h3>Cutting</h3><p>Enable either or both stages. .010 in diameter leave protects .005 in on each surface. .050 in physical DOC repeats until the remainder. Count mode spaces passes equally. Face roughing comes first. Early face finish separates the finish strokes. Otherwise the finish follows the face directly onto the land.</p><p><b>Finish selected spans.</b> On Journal, choose C and J under Finish extent to finish the face and the first half of the land. The joining arc belongs to both surfaces. With early finishing enabled, the face runs after face roughing and the arc starts the later land pass. Choose C and D instead to leave J for another operation. The two spans are approached separately. Choose the wall alone to leave face stock. Requested finish and spring passes apply to an early face as well as the later profile. Inspect the small amount of material the nose may remove next to a selected edge.</p>
        <h3>Finish extent</h3><p>Zones grant material for the whole operation. Finish extent chooses the exact surfaces to follow. On the journal, clear Follow entire selected region and pick only J → D. The whole roughing region keeps its normal schedule. Finishing starts at Z−.250 and follows the rear half of the land as far as the nose permits. Pick adjacent face and land edges together for a continuous transition. The insert may touch neighboring material within the granted zone. A missing edge or unproven exit stops generation.</p>
        <h3>Review</h3><p>F5 generates an offline review. Drag to pan and roll to zoom. F fits the job. F11 hides the tree. The gold silhouette is the insert. Playback follows programmed feed and RPM or synchronized lead. The slider represents nominal motion time. Pause and open Draft listing to see the highlighted source line. Several movements can share a G83 block or TAP annotation. Rapids assume 1500 mm/min (about 59 in/min). Acceleration, manual changes, waits and freeform blocks are excluded. Choose a speed multiplier or pause to inspect kernel stock. Cyan paths trace the anchor. Setup reports blank and pilot dimensions, tools in first-use order, operations and remaining material, including any unreachable sharp corners. In Report, select Setup sheet only as the file type to omit the draft listing. Review any handwritten tool calls separately. The listing stops before any motion. No controller connection.</p>""")
        helpbox.append("""<h2>Spot, drill and ream · millimeters</h2>
        <p>Start with the matching template. T1 spots to Z−1.5. T2 drills to tip Z−24 in 5 mm pecks. T3 reams to Z−18 and returns at feed. Compare the conical pilot bottom with the flat end of the reamed section. The Bushing section template assumes a Ø10 through pilot. The Stepped bushing starts solid.</p>
        <h2>Blind tapped hole · nominal review</h2>
        <p>Spot and drill the Ø9.5 pilot to tip Z−24. Choose T4 on Tap tool. Its pitch sets both feed and return. The rectangular window spans the pilot to Ø11, face Z0 to deepest allowed tip Z−18. A 2 mm reversal reserve puts the reversal request at Z−16. The 3 mm tap lead puts the nominal last full thread at Z−13. Reserve is an example only. Determine both spindle overshoots independently before use. No tapping code is enabled. Playback omits actual reversal dynamics and retains the pilot.</p>
        <h2>Stepped bushing · millimeters</h2>
        <p>Generate the Stepped bushing template. Blank Ø40, front Z.6, rear Z−46. T1 faces to Z0 and turns two lands. A button smaller than the physical step can leave uncut strips. Reduce DOC or increase pass count.</p>
        <p><b>Spot and drill.</b> Select Pilot. T4 drills Ø10 to tip Z−42 in 5 mm pecks. The point reaches full diameter at Z−39. Under Inspect, gold shows the tool point at its deepest position, including any part outside the blank. Setup and Inspect list the programmed tip Z, full-diameter Z and how many feed strokes removed material. An earlier pilot may already have removed some or all of the stock. Explicit pecks use the stock front as the depth reference. Optional G83 draft measures from the R plane and re-enters .254 mm above the prior depth. Check both the first depth and the return behavior. The draft expands every child before it accepts the formatted cycle. A spot has the same axial model with a shallower window and an appropriate point angle. Set the angle and cutting reach under Tools. A rectangular flat bottom cannot be inferred from a drill tip.</p>
        <p><b>Ream.</b> Prepare Ø9.5 first. In the Spot, drill and ream template use T3, a flat 180° Ø10 reamer, to Z−18. Set peck to zero. The planner rejects a missing pilot or an unprepared blind floor.</p>
        <p><b>Boring.</b> Through uses T2 to Ø12 and Counterbore opens the front to Ø18. Reorder ahead of Pilot to see an access failure. X roughing starts inside the pilot, Z roughing starts at the front. Select Paths to see anchor travel.</p>
        <p><b>Grooves and parting.</b> T5 opens the internal groove at Z−8. T3 plunges 3 mm wide at Z−25 and cuts the relief at Z−15. With an exact width tool use finish only. A narrower rougher can leave one common allowance. The kerf permits Z−35 to Z−32. The retained edge is the +Z wall at −32. A 3 mm blade centers at −33.5. A 2 mm blade centers at −33 and makes one track. A wider blade requires more room on the rear side. Leave Stop Ø blank to follow the selected profile to Ø10.4 or enter Ø12 for a shallower cut. The web depends on the actual bore at this Z. Check the material under the blade flat on the setup sheet. Physical separation is an operator judgment.</p>
        <h2>OD and ID recesses · millimeters</h2><p>T3 uses a .4 mm radius button and .6 mm physical DOC. The first cut connects both pockets. At the next level the planner retracts to clear the land from Z−9 to −14 before entering the second pocket. The ID version starts with a Ø10 pilot and a modeled 3 mm bar. Change the bar to 8 mm to see the access failure. Choose Z for longitudinal levels or X to plunge radially at successive Z stations. In X the opening plunge can engage the full insert width. A .6 mm physical DOC then advances the station .6 mm toward the rear wall until the last smaller step. Equal count includes both wall stations. Try 31 passes for these examples. Air cuts may be omitted. Each X cut returns at feed before moving to the next station. Compare the remaining material with cleanup disabled and finish off.</p><p><b>Overhanging rear wall.</b> In OD or ID recesses change only the last vertex V7 from Z−22 to Z−19. Keep the floor end at Z−22. With Z roughing, a straight radial withdrawal would hit the slope. Look for a feed return along the cut before the tool comes out. Setup shows the return station. Check residual corner stock under Inspect.</p><p><b>Divided recesses.</b> Open either divided template. The two outer pockets belong to one operation. The 5 mm land from Z−14 to Z−9 stays at stock diameter. Inspect the zone selection in Operations and the two divisions in Geometry. Compare Z, X and contour cuts. Inspect the stock along each division where finishing ends at the wall vertex. A division limits permission and does not add a finish edge.</p><p><b>Contour roughing.</b> Select contour to follow successive offsets. An early level can have two separate cuts before the land joins the paths. Nose radii can leave corner stock beyond the next level’s normal depth. With fixed DOC and Rough cleanup enabled, the planner can insert bounded corrective cuts. Try five equal levels in the OD recess template. Inspect shows where the second level needs a correction. To permit extra cuts while keeping five main levels, check Allow corrective layers beyond count. Review their X and Z bounds in Setup.</p><h2>Face groove · millimeters</h2><p>T7 uses Q7 at blade center, Q2 on the smaller diameter or Q3 on the larger. The annular section spans Ø12 to Ø22, Z0 to Z−4. Compare progressive and staggered pecks with traverse. For the 2 mm blade try 75% width, 1.5 mm maximum step, .5 mm minimum overlap or three plunges. Each fits the two walls and divides the space evenly. Automatic uses the flat edge between nose radii as the maximum step. Counts include both walls. A positive peck with zero chip withdrawal returns fully between cuts. Try a .2 mm withdrawal on a 2 mm peck to back out at feed and resume on the same track. The last peck returns fully. Traversing the floor requires a side-cutting blade. Open T7 in Tools. The optional first-cut limits refer to blade center diameter, independent of Q. For this example the first roughing cut is at Ø14.254 because of the .127 mm wall leave. Try limits of 14 and 15 mm, then 15 and 16 mm. Convert an outer-edge diameter to center by subtracting one blade width, or add one width to an inner-edge diameter. Check the tool supplier's reference first. Blank limits skip this check. Verify shank curvature and widening clearance separately.</p>
        <p><b>Finish path.</b> With Finish enabled, Repeat pattern uses the same spacing and pecks as roughing. Other choices make unpecked finish strokes. Try Continuous to plunge at the inner wall, traverse and feed out at the outer wall. Split at center enters from each wall toward the middle. Separate walls and floor follows both walls separately, then traverses the flat floor. Walls only stops short of the floor. Floor only stays inside both walls. Both retain the shared leave on the omitted surface. For .254 mm diameter leave, expect .127 mm remaining there. Review residuals under Inspect. Ensure an open groove before a finish-only pass. The blade still cuts any intervening stock in its path.</p><p><b>Profile groove.</b> Choose OD, ID or Face profile groove. Draw a closed section with a single straight opening toward the tool. The OD example opens from Z−12 to Z−4 on Ø20 stock. Use 1 mm chamfers, walls at Z−11 and −5, and R1 transitions to a Ø12 floor. The ID version opens in a Ø12 pilot and the face version spans Ø12 to Ø28. A 2 mm blade has .2 mm corners. Continuous follows the compensated shape, including both R.8 anchor arcs. Switch to Split to meet in the middle. With progressive or staggered plunges, Follow rough profile cleans the steps before finishing. Positive peck bounds the cleanup cut normal to the surface. Disable cleanup for a plunge-only rougher and check the stock before finishing. Traverse roughing follows the shape after any intermediate depth steps. Disable side cutting to see the profile check. For this profile, Walls only follows the flanks into the blends, stopping at the shared floor leave. Floor only stays on the central flat, inset from both tangencies. Plunge-only patterns can leave ribs or corner stock. Inspect the remaining section, especially after increasing blade width.</p><p><b>Undercut review.</b> Generate the Undercut review template and open Inspect. A 4 mm opening hides an 8 mm floor. Choose a remaining section to focus on one flank. Each extends 2 mm past its side of the opening. The area includes corner stock. The distance measures the maximum extension along Z or, on a face groove, in physical radius. It does not specify a cutting depth. Check tool access separately. Choose All remaining sections to return to the full view.</p>
        <p><b>OD and ID split relief.</b> From Z−5 to Z−10, T7 roughs a 5 mm window with a 2 mm blade. T8 uses a 1.6 mm blade for two finish layers and a spring pass. The ID example starts in a Ø12 pilot. Disable lateral cutting on T8 to see the traverse check.</p><h2>Twin start · inches</h2><p>T6 follows a two-start .0625 pitch with .125 lead. Both passes use Z.25 entry and Z0 to Z−1 usable span. Enter physical pitch, not TPI. Check pitch diameter between root and crest, flank angle and pullout. The gold thread section is idealized. SYNC records are review comments only.</p>
        <h2>Quick Moves and blocks</h2><p>Duplicate Face and turn. Set type to Quick Move and choose the tool and feed under Move tool. For T1 on the inch journal, enter Start X.5 Z.1, G0 X.4 Z.1 then G1 X.4 Z.05. A rapid crossing stock fails. Centers use absolute X diameter and Z. Custom block M0 preserves stock. Freeform text such as G1 X0 leaves stock unknown. Confirm the actual pose, modal state and conservative envelope before resuming. Never treat the listing as machine code.</p>
        <p><b>Detach a journal.</b> Generate the journal and right-click Face and turn → Detach to Quick Moves. Open the two fixed groups to inspect the different feed settings. Centers are absolute. G1 air, G2 air and G3 air must clear stock at feed. Ordinary feeds may cut within the selected zones. The moves stay fixed when geometry changes. Undo restores the generated operation. Drilling cycles become individual moves. Reaming, threads and parting retain their required checks and cannot be detached.</p>""")
        helpbox.append(
            """<h2>Face and bore</h2><p>Open Face and bore. The stock has a 10 mm through pilot. From stock diameter 40 at Z0 draw the face inward to diameter 18. Follow the bore to Z−12 and return to diameter 10. Close the region to the axis and across the stock front at Z0.6. Enable ID and Include face with the full finish. The two shallow facing passes come first. Watch the final feed join face to bore on an arc. Enable Finish face before profile roughing to move that face cut earlier. For a broken edge try Blended bore entrance. The 1.5 mm chamfer has R0.35 rounds at both ends. The 0.4 mm nose follows two R0.75 arcs. Select the chamfer and both rounds under Finish extent to trace that entrance separately when access permits. The bar must clear both walls and the uncut face. Reduce axial depth or revise the setup if the bar interferes.</p><p><b>Finish only selected surfaces.</b> In Face and bore open Finish extent. Select the radial face ending at X18 Z0 and the bore wall ending at X18 Z−12. Leave the floor unselected. The final pass follows the face and rounds into the bore, leaving floor stock. Select only the wall to leave face stock too. With early finishing, the selected face runs before bore roughing and the joining arc stays with the later wall cut. The checkbox has no effect if no face edge is selected. For a shorter span, split an edge in the profile first. Inspect remaining stock at both ends. The insert nose can touch neighboring material.</p><h2>Turn a taper from the face</h2><p>Try Face to taper. The wall goes directly from diameter 0.100 to 0.330 in over 0.500 in. The intermediate vertex is on the same line. The last Z roughing cut reaches the tool center at the front tangency. In Reverse taper the wider end blocks a straight feed from the front. Compare the radial cuts with Strategy X. Check tool access and any residual at the shoulder.</p><h2>Traverse across a raised land</h2><p>Generate OD interrupted groove. Select the whole profile to cut across the top of the land. At 0.5 mm depth increments the first two levels span the opening. Below the land, watch the blade withdraw between pockets. The final contour follows both blends. To leave the land untouched, use paired grooves instead.</p><h2>Groove two separate openings</h2><p>Generate OD paired grooves. Open Zones to see both outside pockets selected and the middle land excluded. Each stage visits the front opening first, then the rear opening. A face groove visits the outer diameter first. Check the square bottom for residual corner material. The second opening uses R1 blends. Plunge counts apply to each opening separately. Use separate operations if their tools or approach directions differ.</p><h2>Mounted tool geometry</h2><p>Open Journal and edit T1. Enter DNMG442 or DNMG 15 06 08 in Designation. Review the reference, then press Enter or Fill fields to copy its name, inscribed circle, included angle and nose radius. Every value remains editable. Unknown codes require manual entry. Verify the insert against its supplier drawing and set mount, Q and usable lengths independently.</p><p>Click the gold straight edge for primary length or teal for secondary. Measure each from nose tangency to the last usable point. Zero disables one straight edge. The pink cross is the control point. In Bushing section, edit the button and toggle individual quadrants. Gold may cut. All edges and the modeled boring bar remain in clearance checks.</p><h2>Tool snapshots</h2><p>Right-click Tools to load a geometry snapshot, including a file from an operator-maintained local Git checkout. The loaded copy stays in memory across project changes until you disconnect or load a replacement. Reload to see external edits. No offsets, network access or controller writes are involved. The tool tree and Setup show advisories for referenced T numbers. Check NGC compares structured tool comments with the loaded snapshot, or with project tools when disconnected. Its unit comparison always uses project units. You can still plan a job with future tooling.</p><p>Try saving Journal tools as a new snapshot. Edit T1 nose radius and load the saved file. Compare the highlighted dimensions in job units. To preserve both definitions, enter 7 beside T1 and add the incoming definition as T7. Existing operations still use T1. Undo reverses the batch. To share your own additions choose Export additions and select a fresh file name. The original catalog stays untouched. When appending a project, only the incoming typed references are renumbered. Check handwritten tool calls yourself.</p>"""
        )
        helpbox.append("""<h2>Thread dimensions</h2><p>In Metric ID thread, edit the operation and open Thread → Calculate dimensions. Choose Major Ø at start, enter 22 mm, then Fill basic flats. With 1.5 mm pitch, the basic bore is Ø20.376202 and pitch Ø21.025721. Use dimensions copies the crest, pitch diameter and radial depth to the draft. All remain editable. Cancel the editor to keep the original example. Changing the crest also requires matching preparation and zone geometry.</p><p>For NPT enter a physical pitch diameter and its reference Z. The signed diameter taper toward −Z transfers it to the usable start. Check the sign for your setup. For custom threads enter both axial flat widths. The dashed line shows pitch diameter. A calculator result is ideal geometry. Check fit, root shape, actual tool and gauge data separately.</p><h2>Thread setup</h2><p>Choose one Thread tool and RPM. Pitch means the spacing between adjacent crests. Enter pitch directly or use Enter TPI. Lead equals pitch times the number of starts. Every start uses the same usable Z span. Entry is added ahead of that span, then pullout continues toward negative Z. Enter crest and pitch diameters at the usable start. Enter taper as signed diameter change per unit toward negative Z. The gold inspection section uses ideal flats. It grants no clearance in the stock model.</p>
        <p><b>Metric ID thread.</b> T7 cuts a left-hand example on a Ø20 pilot. Pitch Ø20.9, 1.5 mm pitch, .9 mm radial depth, Z0 to Z−24. The entry begins at Z7. Reduce the pilot to Ø19 to see the preparation check. The clearance model includes the opposite wall.</p>
        <p><b>Tapered OD thread.</b> The first Quick Move uses a button to prepare the 1 in 16 diameter taper. The 14 TPI example uses T6. Remove preparation to see a crest mismatch. Dimensions illustrate the NPT angle and taper only. Obtain fit, gauge and tooling data independently. The post records drive distance, phase and hand as review comments only. Offline replay cannot qualify a spindle.</p>""")
        helpbox.append("""<h2>Insert an event or custom block</h2>
        <p>Right-click an operation and choose Insert event or block. For a standard setup choose Pause, Optional stop, Mist on, Flood on or Coolant off. The draft records these as comments. Verify actual machine mappings. Handwritten coolant commands remain opaque.</p>
        <p>For a named routine choose Handwritten block, enter its text, then name it under Operation. Duplicate to make an independent copy. Confirm each occurrence separately. Rewriting text clears recovery. After a unit change rewrite or explicitly verify the text before enabling it. No automatic conversion is attempted.</p>
        <p>A final unknown block needs no recovery. To continue, confirm the unchanged setup, modes, work coordinates and tool pose at the next entry. Confirm the conservative blank or select Removal only to retain the incoming material envelope. Use that option only when the routine cannot move the work or add material. No credit is taken for unverified cuts. An unknown incoming envelope cannot be retained.</p>""")
        helpbox.append("""<h2>Manual changes and final park</h2>
        <p>Right-click Stock to save the change default and park under a machine name. Load a file to compare. Review and apply copies those work positions in one undoable edit, preserving individual overrides. New templates offer the same choice. Saved projects retain their own values when opened. Disconnecting leaves copied positions in place.</p>
        <p>Generate a Stepped bushing. Open Stock → Tool changes and park. Try work X diameter 70, Z20 mm as the change default, and X72, Z24 as final park. The example is for review only. Leave individual rows blank to inherit the default. Fill both coordinates to override one change. Same-number stages do not require a change.</p>
        <p>Generate again. The first tool is assumed at the stated work position. The outgoing tool travels to the change point. After the manual swap, the operator must establish that work position with the new tool. Inspect both legs and check actual offsets, machine limits and physical clearance. No machine-coordinate or offset motion is inferred. Blank defaults leave new-tool entry positions unconnected.</p>""")
        helpbox.append("""<h2>Optional chuck reminder</h2>
        <p>Enter chuck face Z in work coordinates under Stock. Leave it blank to disable. For example, a face at Z−1.000 in puts the dashed guide at Z−.875 in. The solid amber line marks the face. Distant guides can be outside the view. Setup lists approaches closer than .125 in (3.175 mm) using the modeled insert, bar or axial tip. It includes rapid travel. A negative gap is behind the face. This does not model jaw positions, a hollow spindle, custom code or actual setup. Confirm clearance manually. The reminder never changes motion.</p>""")
        self.tabs.addTab(helpbox, "Info / Help")
        self.refresh()

    @property
    def saved(self):
        return self.document.saved

    def update_title(self):
        self.setWindowTitle(
            f"Turning-CAM    /    {self.job.name}    ·    {self.job.units.value}    ·    Offline"
            + (f"    ·    {self.job.target}" if self.job.target != "offline" else "")
            + (f"    ·    {self.document.path.name}" if self.document.path else "")
            + (" *" if self.job != self.saved else "")
        )

    def refresh(self):
        if self.worker:
            self.worker.cancel()
        self.update_title()
        self.clear_review()
        self.active_operation = None
        self.preview.highlight = None
        self.tree.clear()
        self.index = 0
        self.populate_tree()

    def clear_review(self):
        self.inspection.reset()
        self.export_action.setEnabled(False)
        self.timeline = Timeline((), ())
        self.times = self.timeline.ends
        self.cursor = 0.0
        self.result = None
        self.review_listing = self.review_evidence = None
        self.base_sheet = ""
        self.timer.stop()
        self.play.setText("Play")
        self.play.setEnabled(False)
        self.slider.setEnabled(False)
        self.slider.setValue(0)
        self.mark_source(None)
        self.code.clear()
        self.sheet.clear()
        self.tabs.setTabText(self.tabs.indexOf(self.sheet), "Setup")
        self.readout.setText("Z →    X Ø ↑")

    def populate_tree(self):
        for key, title in [
            ("stock", "Stock"),
            ("tools", "Tools"),
            ("profiles", "Geometry"),
            ("operations", "Operations"),
        ]:
            root = QTreeWidgetItem(self.tree, [title])
            if key == "stock" and self.job.chuck_z is not None:
                root.setText(
                    0, f"Stock   ·   Chuck Z{self.job.units.display(self.job.chuck_z):.8g}"
                )
            entries = [self.job.stock] if key == "stock" else getattr(self.job, key)
            for i, obj in enumerate(entries):
                name = (
                    f"Ø {self.job.units.display(obj.diameter):g}"
                    if key == "stock"
                    else (f"T{obj.number}   " if key == "tools" else "") + obj.name
                )
                child = QTreeWidgetItem(root, [name])
                child.setData(0, Qt.ItemDataRole.UserRole, (key, i))
        defaults.update(self)
        self.update_catalog()
        self.tree.expandAll()
        if len(self.job.operations) > 4:
            self.tree.topLevelItem(2).setExpanded(False)
        self.export_action.setEnabled(False)
        self.tabs.setCurrentIndex(0)
        self.redraw()
        message = "Geometry only    ·    F5 to generate a review"
        if not self.job.operations:
            message = (
                "Use + Tool and + Profile to define the setup."
                if not self.job.profiles or not self.job.tools
                else "Use + Op to add an operation."
            )
        self.statusBar().showMessage(message)

    def redraw(self):
        self.preview.show_paths = self.paths.isChecked()
        self.preview.show_job(
            self.job, self.index, self.ids.isChecked(), self.result, self.active_operation
        )
        if self.result:
            self.seek(self.cursor)

    def identify(self, key):
        self.preview.highlight = key
        keys = list(resolve(self.job.profiles[self.index]).zones)
        self.statusBar().showMessage(
            f"Zone {keys.index(key) + 1}" if key in keys else f"Vertex {key}"
        )
        # Queue the rebuild until the scene has finished handling the click.
        QTimer.singleShot(0, self.redraw)
        if key not in keys:
            row = next(
                i for i, v in enumerate(self.job.profiles[self.index].vertices) if v.id == key
            )
            dlg = Editor(self, self.job, "profiles", self.index)
            dlg.grid.setCurrentCell(row, 1)
            dlg.grid.selectRow(row)
            if dlg.exec():
                self.revise(dlg.result_job)

    def select(self, item, *args):
        if item and (data := item.data(0, Qt.ItemDataRole.UserRole)):
            key, i = data
            if key == "profiles":
                self.active_operation = None
                self.index = i
            elif key == "operations":
                self.active_operation = self.job.operations[i]
                ref = self.active_operation.profile
                self.index = next(n for n, p in enumerate(self.job.profiles) if p.id == ref)
            else:
                return
            self.preview.highlight = None
            if self.active_operation and self.active_operation.id in self.inspection.records:
                self.inspection.choice.setCurrentIndex(
                    self.inspection.choice.findData(self.active_operation.id)
                )
            self.redraw()

    def revise(self, j, *, document=None):
        if j == self.job and document is None:
            return
        dumps(j)
        for p in j.profiles:
            resolve(p)
        self.undo_stack.append((self.job, self.document))
        if document is not None:
            self.document = document
        self.redo_stack.clear()
        self.job = j
        self.refresh()

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append((self.job, self.document))
            self.job, self.document = self.undo_stack.pop()
            self.refresh()

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append((self.job, self.document))
            self.job, self.document = self.redo_stack.pop()
            self.refresh()

    def context_menu(self, pos):
        item = self.tree.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        if item is self.tree.topLevelItem(0):
            defaults.menu(self, menu)
            menu.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if item is self.tree.topLevelItem(2) or item is self.tree.topLevelItem(3):
            if item is self.tree.topLevelItem(2):
                menu.addAction("Add closed profile…", lambda: create.profile(self))
            else:
                menu.addAction("Add operation…", lambda: create.operation(self))
            menu.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if item is self.tree.topLevelItem(1):
            menu.addAction("Add tool…", lambda: create.tool(self))
            self.catalog_menu(menu)
            menu.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if not (data := item.data(0, Qt.ItemDataRole.UserRole)):
            return
        self.tree.setCurrentItem(item)
        key, i = data
        menu.addAction("Edit", self.edit)
        if key == "stock":
            defaults.menu(self, menu)
        if key != "stock":
            menu.addAction("Duplicate", lambda: self.modify(key, i, "duplicate"))
            menu.addAction("Remove", lambda: self.modify(key, i, "remove"))
        if key == "tools":
            menu.addSeparator()
            self.catalog_menu(menu)
        if key == "profiles":
            menu.addAction("New operation…", lambda: create.operation(self))
            menu.addAction("Split edge or break corner", self.break_corner)
        if key == "operations":
            menu.addAction("Insert event or block before…", lambda: self.insert_block(i))
            if self.job.operations[i].family != Family.PART:
                menu.addAction("Insert event or block after…", lambda: self.insert_block(i + 1))
            menu.addAction("Detach to Quick Moves…", lambda: self.detach_operation(i))
            if i:
                menu.addAction("Move earlier", lambda: self.modify(key, i, "earlier"))
            if i + 1 < len(self.job.operations):
                menu.addAction("Move later", lambda: self.modify(key, i, "later"))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def insert_block(self, index):
        from ..domain import Block, Event

        job = self.job
        ops = job.operations
        event = Operation(
            Event.PAUSE.title,
            ops[min(index, len(ops) - 1)].profile,
            None,
            None,
            family=Family.BLOCK,
            block=Block("M0", job.units, event=Event.PAUSE),
        )
        proposed = replace(job, operations=ops[:index] + (event,) + ops[index:])
        editor = Editor(self, proposed, "operations", index)
        editor.pages.setCurrentWidget(editor.block_page)
        editor.form.controls["family"].setEnabled(False)
        if editor.exec() and self.job == job:
            self.revise(editor.result_job)
            self.tree.setCurrentItem(self.tree.topLevelItem(3).child(index))

    def detach_operation(self, index):
        from ..manual import detach

        try:
            job = self.job
            converted = detach(job, self.result, index)
            count = len(converted.operations) - len(job.operations) + 1
            answer = QMessageBox.question(
                self,
                "Detach to Quick Moves",
                f"Replace {job.operations[index].name} with {count} fixed Quick Move group(s)?\n\n"
                "The selected zones still limit cutting. These coordinates will no longer follow "
                "profile or tool edits. Pass depth, finish leave and cycle rules will no longer apply. "
                "Generate again and review all moves. Undo restores the original operation.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes or self.job != job:
                return
            self.revise(converted)
            self.tree.setCurrentItem(self.tree.topLevelItem(3).child(index))
            self.statusBar().showMessage("Detached. Edit the Quick Moves and generate again.")
        except (ValueError, RuntimeError) as exc:
            self.statusBar().showMessage(str(exc))

    def catalog_menu(self, menu):
        menu.addAction("Load and compare snapshot…", self.load_snapshot)
        menu.addAction(
            "Save project tools as new snapshot…", lambda: self.publish_tools(self.job.tools)
        )
        if self.snapshot is not None:
            menu.addSeparator()
            menu.addAction("Compare or add to project…", lambda: self.exchange(False))
            menu.addAction("Export additions to new snapshot…", lambda: self.exchange(True))
            menu.addAction("Disconnect snapshot", self.disconnect_snapshot)

    def update_catalog(self):
        from ..catalog import advisories

        root = self.tree.topLevelItem(1)
        notes = {}
        if self.snapshot is None:
            root.setText(0, "Tools")
            root.setToolTip(0, "Right-click for tool snapshots")
        else:
            path, tools, _ = self.snapshot
            notes = advisories(self.job, tools)
            root.setText(
                0, f"Tools   ·   {len(notes)} to check" if notes else "Tools   ·   Compared"
            )
            root.setToolTip(0, str(path))
        for i, t in enumerate(self.job.tools):
            item = root.child(i)
            reason = notes.get(t.number)
            item.setText(
                0, f"T{t.number}   {t.name}" if not reason else f"! T{t.number}   {t.name}"
            )
            item.setToolTip(0, reason or "")
        if self.result is not None:
            self.sheet.setPlainText(with_catalog(self.job, self.base_sheet, self.snapshot))

    def disconnect_snapshot(self):
        self.snapshot = None
        self.update_catalog()
        self.statusBar().showMessage("Tool snapshot disconnected")

    def publish_tools(self, tools):
        from ..catalog import write_snapshot

        name, _ = QFileDialog.getSaveFileName(
            self, "Save new geometry snapshot", "", "Tool catalog (*.json)"
        )
        if not name:
            return
        try:
            write_snapshot(Path(name), tools)
            self.statusBar().showMessage(
                "Saved a new geometry snapshot. The loaded comparison is unchanged."
            )
        except FileExistsError:
            QMessageBox.warning(
                self, "Occupied path", "Choose a fresh file name to preserve the prior snapshot."
            )
        except (ValueError, RuntimeError, OSError) as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))

    def load_snapshot(self):
        name, _ = QFileDialog.getOpenFileName(
            self, "Load comparison snapshot", "", "Tool catalog (*.json)"
        )
        if not name:
            return
        self.attach_snapshot(Path(name), compare=True)

    def attach_snapshot(self, path, *, compare=False):
        from ..catalog import decode

        try:
            data = path.read_bytes()
            tools = decode(data.decode("utf-8-sig"))
        except (ValueError, RuntimeError, OSError) as exc:
            QMessageBox.warning(self, "Cannot load", str(exc))
            return
        self.snapshot = (path, tools, sha256(data).hexdigest()[:16])
        self.update_catalog()
        self.statusBar().showMessage(f"Comparing against {path.name} until disconnected")
        if tools and compare:
            self.exchange(False)

    def exchange(self, outgoing):
        from .exchange import Exchange

        if self.snapshot is None:
            return
        path, tools, _ = self.snapshot
        dlg = Exchange(self, self.job, tools, outgoing=outgoing)
        dlg.setWindowTitle(f"{dlg.windowTitle()}   ·   {path.name}")
        if dlg.exec() and dlg.result_data is not None:
            if outgoing:
                self.publish_tools(dlg.result_data)
            else:
                self.revise(replace(self.job, tools=dlg.result_data))

    def modify(self, key, i, action):
        j = self.job
        rows = list(getattr(j, key))
        v = rows[i]
        if action == "duplicate":
            if key == "tools":
                copy = replace(v, number=max(t.number for t in rows) + 1)
            elif key == "profiles":
                prefix = uid()[:6] + "."
                copy = replace(
                    v,
                    id=uid(),
                    vertices=tuple(replace(a, id=prefix + a.id) for a in v.vertices),
                    divisions=tuple(
                        replace(d, id=prefix + d.id, start=prefix + d.start, end=prefix + d.end)
                        for d in v.divisions
                    ),
                )
            else:
                copy = replace(v, id=uid(), block=v.block.unconfirmed() if v.block else None)
            rows.insert(i + 1, replace(copy, name=v.name + " copy"))
        elif action == "remove":
            rows.pop(i)
        else:
            rows.insert(i + (-1 if action == "earlier" else 1), rows.pop(i))
        try:
            self.revise(replace(j, **{key: tuple(rows)}))
        except ValueError as exc:
            self.statusBar().showMessage(str(exc))

    def break_corner(self):
        p = self.job.profiles[self.index]
        key, ok = QInputDialog.getItem(
            self, "Geometry", "Vertex or incoming edge", [v.id for v in p.vertices], 0, False
        )
        if not ok:
            return
        method, ok = QInputDialog.getItem(
            self, "Geometry", key, ["Radius", "Chamfer", "Split edge"], 0, False
        )
        if not ok:
            return
        split = method == "Split edge"
        value, ok = QInputDialog.getDouble(
            self,
            method,
            "Fraction along edge" if split else self.job.units.value,
            0.5 if split else self.job.units.display(0.25),
            0.000001,
            0.999999 if split else 10000,
            6,
        )
        if not ok:
            return
        try:
            q = (
                insert_vertex(p, key, value)
                if split
                else corner(p, key, self.job.units.mm(value), rounded=method == "Radius")
            )
            self.revise(change_profile(self, self.job, p, q))
        except (ValueError, RuntimeError) as exc:
            self.statusBar().showMessage(str(exc))

    def edit(self, *args):
        item = self.tree.currentItem()
        if not item or not (data := item.data(0, Qt.ItemDataRole.UserRole)):
            return
        dlg = Editor(self, self.job, *data)
        if dlg.exec():
            row = self.tree.indexOfTopLevelItem(item.parent())
            self.revise(dlg.result_job)
            self.tree.setCurrentItem(self.tree.topLevelItem(row).child(data[1]))

    template_choices = staticmethod(template_choices)

    def templates(self):
        job = templates.choose(self, self.template_choices())
        if job is not None:
            self.new_document(defaults.choose(self, job))

    def export(self):

        if self.result is None or self.result.job != self.job:
            return
        setup_filter = "Setup sheet only (*.txt)"
        name, selected = QFileDialog.getSaveFileName(
            self, "Save offline review", "", f"Full review (*.txt);;{setup_filter}"
        )
        if name:
            try:
                file = Path(name)
                if file.suffix.lower() != ".txt":
                    raise ValueError("Use a .txt review file")
                file.write_text(
                    assemble(
                        self.job,
                        self.base_sheet,
                        self.review_listing,
                        self.review_evidence,
                        self.snapshot,
                        setup_only=selected == setup_filter,
                    ),
                    encoding="utf-8",
                    newline="\n",
                )
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "Cannot save", str(exc))

    def append(self):
        from ..manual import append_job

        name, _ = QFileDialog.getOpenFileName(self, "Append project", "", "Turning-CAM (*.json)")
        if not name:
            return
        try:
            from ..catalog import status
            from .exchange import Exchange

            incoming = loads(Path(name).read_text(encoding="utf-8-sig"))
            if (self.job.stock, self.job.units, self.job.target) != (
                incoming.stock,
                incoming.units,
                incoming.target,
            ):
                raise ValueError("Match setup, units and target before appending")
            if any(status(self.job.tools, t) == "occupied" for t in incoming.tools):
                dlg = Exchange(self, self.job, incoming=incoming)
                if not dlg.exec() or dlg.result_data is None:
                    return
                incoming = dlg.result_data
            self.revise(append_job(self.job, incoming))
        except (ValueError, OSError, RuntimeError) as exc:
            QMessageBox.warning(self, "Cannot append", str(exc))

    def check_file(self):
        from ..controller import inspect_import

        source = "Project tools"
        tools = self.job.tools
        if self.snapshot is not None:
            path, tools, digest = self.snapshot
            source = f"Snapshot {path.name} · {digest}"
        name, _ = QFileDialog.getOpenFileName(
            self, f"Check NGC · {source}", "", "G-code (*.ngc *.nc *.txt)"
        )
        if not name:
            return
        try:
            report = inspect_import(
                Path(name).read_text(encoding="utf-8-sig"), self.job.units, tools
            )
            details = report.summary()
            QMessageBox.information(
                self,
                "Advisory scan",
                f"{source}   ·   Project units {self.job.units.value}\n\n{details}",
            )
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Cannot read", str(exc))

    def new_document(self, job):
        self.revise(job, document=Document())

    def open_file(self):
        name, _ = QFileDialog.getOpenFileName(self, "Open project", "", "Turning-CAM (*.json)")
        if not name:
            return
        try:
            document = Document.read(Path(name))
            self.revise(document.saved, document=document)
        except (ValueError, RuntimeError, OSError, TypeError) as exc:
            QMessageBox.warning(self, "Open failed", str(exc))

    def save_current(self):
        if not self.document.path:
            self.save_file()
        else:
            self.write_project(self.document.path)

    def save_file(self):
        name, _ = QFileDialog.getSaveFileName(self, "Save project", "", "Turning-CAM (*.json)")
        if name:
            self.write_project(Path(name))

    def write_project(self, path):
        try:
            path = path.absolute()
            if self.machine and path.resolve() == self.machine[0].resolve():
                raise ValueError("Choose a project file separate from the loaded machine defaults.")
            if self.snapshot and path.resolve() == self.snapshot[0].resolve():
                raise ValueError("Choose a project file separate from the loaded tool snapshot.")
            expected = self.document.digest if path == self.document.path else None
            digest = save(path, self.job, expected=expected)
            self.document.saved = self.job
            self.document.path = path
            self.document.digest = digest
            self.update_title()
            self.statusBar().showMessage(f"Saved {path}", 5000)
        except (ValueError, RuntimeError, OSError, TypeError) as exc:
            QMessageBox.warning(self, "Save failed", str(exc))

    def plan(self):
        if self.worker:
            self.worker.cancel()
            self.statusBar().showMessage("Discarding pending result")
            return
        if not self.job.operations:
            self.statusBar().showMessage("Add an operation before generating.")
            return
        self.clear_review()
        self.redraw()
        self.worker = Worker(self.job)
        self.run_action.setText("Cancel")
        self.worker.progress.connect(self.show_progress)
        self.worker.finished.connect(self.ready)
        self.statusBar().showMessage("Checking stock and moves…")
        self.worker.start()

    def show_progress(self, message):
        if self.worker and self.sender() is self.worker and not self.worker.discard:
            self.statusBar().showMessage(message)

    def ready(self):
        w = self.worker
        self.worker = None
        self.run_action.setText("Generate")
        if self.closing_after_cancel:
            self.closing_after_cancel = False
            self.close()
            return
        if w.discard or w.job != self.job:
            self.statusBar().showMessage("Discarded pending plan")
            return
        if w.error:
            if w.diagnostic:
                self.inspection.rejected(self.job, w.diagnostic)
                self.tabs.setCurrentWidget(self.inspection)
            self.statusBar().showMessage(w.error)
            return
        self.result = w.result
        self.inspection.snapshots(w.result, self.active_operation, w.stock_changes)
        self.export_action.setEnabled(True)
        self.code.setPlainText(w.code.text)
        self.base_sheet = w.setup_text
        self.review_listing = w.code
        self.review_evidence = w.evidence
        self.update_catalog()
        self.timeline = Timeline.build(w.result)
        self.times = self.timeline.ends
        self.slider.setValue(0)
        self.play.setEnabled(bool(self.times))
        self.slider.setEnabled(bool(self.times))
        self.redraw()
        self.tabs.setCurrentIndex(0)
        review = "Review remaining stock under Inspect"
        if unfinished_grooves(w.result):
            review = "Stock remains after groove finish · Check corners and access under Inspect"
        approaches = chuck_approaches(w.result)
        if approaches and approaches[0].near:
            self.tabs.setTabText(self.tabs.indexOf(self.sheet), "Setup · Check chuck")
            review = f"Check chuck · T{approaches[0].tool} move {approaches[0].move} · See Setup"
        self.statusBar().showMessage(
            f"{len(self.times)} moves    ·    {review}    ·    Offline only"
        )

    def pause(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play.setText("Play")
            self.seek(self.cursor)

    def toggle(self):
        if self.timer.isActive():
            self.pause()
            return
        if self.slider.value() == 100000:
            self.slider.setValue(0)
        if not self.times:
            return
        self.last = monotonic()
        self.timer.start()
        self.play.setText("Pause")

    def tick(self):
        now = monotonic()
        if not self.timer.isActive():
            return
        # Preserve fractional ticks on long jobs. Bound jumps after a stalled UI.
        delta = 100000 * min(0.06, now - self.last) * self.speed.currentData() / self.times[-1]
        self.last = now
        position = min(100000, self.cursor + delta)
        with QSignalBlocker(self.slider):
            self.slider.setValue(int(position))
        if position == 100000:
            self.timer.stop()
            self.play.setText("Play")
        self.seek(position)

    def follow_source(self, *_):
        if self.tabs.currentWidget() is not self.code or self.source_line is None:
            return
        cursor = QTextCursor(self.code.document().findBlockByNumber(self.source_line - 1))
        if not self.code.textCursor().hasSelection():
            self.code.setTextCursor(cursor)
            self.code.centerCursor()

    def mark_source(self, line):
        if line is None:
            self.source_line = None
            self.source.hide()
            self.source.clear()
            self.source.setToolTip("")
            self.code.setExtraSelections([])
        elif line != self.source_line:
            self.source_line = line
            block = self.code.document().findBlockByNumber(line - 1)
            mark = QTextEdit.ExtraSelection()
            mark.cursor = QTextCursor(block)
            mark.format.setBackground(QColor("#195268"))
            mark.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            self.code.setExtraSelections([mark])
            label = f"Draft L{line}   {block.text()}"
            self.source.setText(label)
            self.source.setToolTip(label)
            self.source.show()
            self.follow_source()

    def seek(self, value):
        if not self.result or not self.times:
            return
        self.cursor = value
        d = self.times[-1] * (value / 100000)
        i, f = self.timeline.locate(d)
        rec = self.result.stock.history[i]
        try:
            self.preview.frame(self.result, i, f, playing=self.timer.isActive())
        except (ValueError, RuntimeError) as exc:
            self.timer.stop()
            self.play.setText("Play")
            self.mark_source(None)
            self.readout.setText("Frame unavailable")
            self.preview.hide_frame()
            self.statusBar().showMessage(f"Cannot display partial stock at move {i + 1}: {exc}")
            return
        if self.readout.text() == "Frame unavailable":
            self.statusBar().showMessage("Preview restored    ·    Offline only")
        self.mark_source(self.review_listing.motion_lines[i])
        self.slider.setToolTip(f"Nominal motion {d:.2f} / {self.times[-1]:.2f} s")
        v = rec.command.path.point(f) + rec.command.tool.control
        u = self.job.units
        self.readout.setText(
            f"{i + 1}/{len(self.times)}    T{self.timeline.tools[i]}   {rec.command.label}    X{u.display(v.imag * 2):.4f} Z{u.display(v.real):.4f}"
        )

    def closeEvent(self, event):
        if self.worker:
            self.closing_after_cancel = True
            self.worker.cancel()
            self.statusBar().showMessage("Stopping generation before closing…")
            event.ignore()
            return
        if (
            self.saved != self.job
            and QMessageBox.question(self, "Close", "Discard unsaved edits?")
            != QMessageBox.StandardButton.Yes
        ):
            event.ignore()
            return
        super().closeEvent(event)


def startup(argv=None, *, with_document=False):
    parser = ArgumentParser(
        prog="turning-cam", description="Open a project for offline review. No machine connection."
    )
    parser.add_argument("project", type=Path, nargs="?", help="Turning-CAM project JSON")
    parser.add_argument("--catalog", type=Path, help="Read-only geometry snapshot for comparison")
    parser.add_argument(
        "--machine", type=Path, help="Read-only work position defaults for comparison"
    )
    options = parser.parse_args(argv)
    job = None
    if options.project:
        try:
            document = Document.read(options.project)
            job = document.saved
            for profile in job.profiles:
                resolve(profile)
        except (ValueError, RuntimeError, OSError, TypeError) as exc:
            parser.error(f"Cannot open {options.project} · {exc}")
    if with_document:
        return document if options.project else None, options.catalog, options.machine
    return job, options.catalog, options.machine


def main(argv=None):
    document, snapshot, machine_path = startup(argv, with_document=True)
    app = QApplication([])
    w = Window(document.saved if document else None, document=document)
    if snapshot:
        w.attach_snapshot(snapshot)
    if machine_path:
        defaults.attach(w, machine_path)
    w.show()
    return app.exec()


if __name__ == "__main__":
    main()
