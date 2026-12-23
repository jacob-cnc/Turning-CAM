"""Static review of known stock snapshots, independent of playback and machine state."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QPainterPath
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import kernel as k
from ..center import CenterMount, axial_depths
from ..domain import Family
from ..remaining import area_text, extent_text, sections
from ..remaining import changes as stock_changes
from ..stock import side_contact
from .scene import Preview, path, section, xy


class Inspection(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.choice = QComboBox()
        self.choice.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        row.addWidget(self.choice, 1)
        self.edit_path = QPushButton("Edit toolpath…")
        self.edit_tool = QPushButton()
        row.addWidget(self.edit_path)
        row.addWidget(self.edit_tool)
        self.review_positions = QPushButton("Review tool changes…")
        row.addWidget(self.review_positions)
        self.zoom = QPushButton("Focus area")
        row.addWidget(self.zoom)
        fit = QPushButton("Fit all")
        row.addWidget(fit)
        layout.addLayout(row)
        self.section = QComboBox()
        self.section.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.section.setToolTip("Focus on one section of remaining stock at this toolpath’s end")
        self.section.currentIndexChanged.connect(self.select_section)
        layout.addWidget(self.section)
        self.info = QLabel()
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.info)
        self.view = Preview()
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.view, 1)
        self.choice.currentIndexChanged.connect(self.show_snapshot)
        self.zoom.clicked.connect(self.focus_area)
        fit.clicked.connect(self.view.fit)
        self.reset()

    def reset(self):
        self.view.scene().clear()
        self.view.units = None
        self.axial = {}
        self.changes = {}
        self.failure = None
        self.review_positions.hide()
        self.edit_path.hide()
        self.edit_tool.hide()
        self.recovery_page = ""
        self.records = {}
        self.clear_sections()
        self.detail = None
        self.choice.clear()
        self.zoom.setEnabled(False)
        self.info.setToolTip("")
        self.info.setText("Generate a review to inspect remaining material or a rejected move.")

    def clear_sections(self):
        self.parts = ()
        self.section.hide()
        with QSignalBlocker(self.section):
            self.section.clear()

    def select_section(self, index):
        if index < 0 or not self.parts:
            return
        key = self.choice.currentData()
        stock, residual = self.records[key]
        self.view.scene().clear()
        self.draw_stock(stock)
        if index == 0:
            self.info.setText(self.total_text)
            self.overlay(residual, "#ffd36b", "#e89a36")
            return
        u = self.units
        piece = self.parts[index - 1]
        self.view.solid(residual, "#947544", "#795837", 4)
        self.info.setText(
            "\n".join(
                filter(
                    None,
                    (
                        piece.note(u, compact=True),
                        extent_text(piece.shape, u),
                        piece.label(index, u),
                    ),
                )
            )
        )
        self.overlay(piece.shape, "#ffd36b", "#e89a36")
        self.focus_area()

    def focus_area(self):
        if self.detail is not None:
            self.view.auto = False
            self.view.fitInView(self.detail, Qt.AspectRatioMode.KeepAspectRatio)

    def show_snapshot(self, index):
        if index < 0:
            return
        self.clear_sections()
        key = self.choice.itemData(index)
        rejected = key is None and self.failure is not None
        self.edit_path.setVisible(rejected and self.failure.operation in self.operations)
        self.edit_tool.setVisible(
            rejected and any(t.number == self.failure.tool for t in self.job.tools)
        )
        if rejected:
            self.view.scene().clear()
            self.show_failure(self.job, self.failure)
            return
        stock, residual = self.records[key]
        u = self.units
        self.view.scene().clear()
        self.draw_stock(stock)
        if residual is None:
            op = self.operations[key]
            if op.family == Family.TAP:
                from ..geometry import resolve
                from ..tapping import description, window

                profile = next(p for p in self.job.profiles if p.id == op.profile)
                zone = resolve(profile).select(op.zones)
                t = next(t for t in self.job.tools if t.number == op.finish.tool)
                w = window(zone, t, op.tap_reserve)
                self.view.solid(zone, "#73c4ca", "#2423697a", 1)
                for z, color in (
                    (w.full_end, "#ffd37a"),
                    (w.reversal, "#ff956b"),
                    (w.bottom, "#73c4ca"),
                ):
                    self.view.draw(
                        path([k.Curve(complex(z), complex(z, t.width / 2))]), color, 2, z=3
                    )
                self.info.setText(
                    "\n".join(
                        (
                            *description(zone, t, op.tap_reserve, u),
                            "Gold · full form limit     Orange · reversal request     Blue · reserve limit",
                        )
                    )
                )
            elif op.thread:
                from ..threading import contour, summary

                self.view.draw(path(contour(op.thread, op.internal)), "#ffd37a", 1.5, z=3)
                self.info.setText(
                    "\n".join(
                        (
                            *summary(op.thread, op.internal, op.spring, u),
                            "Gold shows the ideal axial section. Nominal stock is retained for clearance.",
                        )
                    )
                )
            else:
                self.info.setText("Quick Moves · Modeled stock at the end of this group")
            self.overlay(None, "#ffd36b", "#e89a36")
            return
        area = k.area(residual) / u.mm(1) ** 2
        present = bool(k.faces(residual))
        description = (
            "Amber shows material left in this toolpath’s target. It may include intentional allowance or corner stock."
            if present
            else "No remaining section detected in this target at kernel resolution."
        )
        extent = extent_text(residual, u) if present else ""
        if present:
            description += "\n" + extent
        self.parts = sections(self.job, self.operations[key], residual)
        beyond = [p for p in self.parts if p.direction]
        if len(self.parts) == 1 and not beyond and (note := self.parts[0].note(u, compact=True)):
            description = (
                note + "\n" + (extent if self.parts[0].corner is not None else description)
            )
        if beyond:
            if len(beyond) == 1:
                description += "\n" + beyond[0].note(u)
            else:
                depth = u.display(max(p.reach for p in beyond))
                description += f"\n{len(beyond)} sections extend up to {depth:.8g} {u.value} beyond an opening. Check undercut access."
        summary = f"At toolpath end · {area_text(area)} {u.value}² remaining"
        self.total_text = description + "\n" + summary
        self.info.setText(self.total_text)
        if len(self.parts) > 1:
            with QSignalBlocker(self.section):
                self.section.addItem(f"All remaining sections ({len(self.parts)})")
                for i, piece in enumerate(self.parts, 1):
                    self.section.addItem(
                        piece.label(i, u) + (" · Beyond opening" if piece.direction else "")
                    )
            self.section.show()
        self.overlay(residual if present else None, "#ffd36b", "#e89a36")

    def snapshots(self, result, selected, changes=None):
        self.reset()
        self.changes = stock_changes(result) if changes is None else changes
        self.axial = axial_depths(result)
        residuals = dict(result.residuals)
        self.add_records(
            result.job, ((key, stock, residuals.get(key)) for key, stock in result.end_stock)
        )
        with QSignalBlocker(self.choice):
            if selected and selected.id in self.records:
                self.choice.setCurrentIndex(self.choice.findData(selected.id))
            else:
                for key, view in self.changes.items():
                    if view.counts and key in self.records:
                        self.choice.setCurrentIndex(self.choice.findData(key))
                        break
        if self.records:
            self.show_snapshot(self.choice.currentIndex())
        else:
            self.info.setText("These toolpaths have no modeled residual section.")

    def draw_stock(self, stock):
        if stock is not None:
            self.view.solid(stock, "#a2b4c6", "#334758", -2)

    def overlay(self, shape, color, fill):
        self.detail = None
        self.info.setToolTip("")
        for depth in self.axial.get(self.choice.currentData(), ()):
            self.info.setText(self.info.text() + "\nGold · " + depth.description(self.job))
            self.view.draw(path([depth.point_edge()]), "#ffd37a", 2, z=7)
        lost = QPainterPath()
        change = self.changes.get(self.choice.currentData())
        if change:
            message = change.message(self.units)
            if len(change.spans) > 3:
                self.info.setToolTip(message)
                message = "\n".join(
                    [line for line in message.splitlines() if not line.startswith("Pink")]
                    + [
                        f"Pink · Removed contours from {len(change.spans)} earlier toolpaths. Hover for details."
                    ]
                )
            self.info.setText(self.info.text() + "\n" + message)
            for _, spans in change.spans:
                for span in spans:
                    lost.addPath(path([span]))
            if not lost.isEmpty():
                self.view.draw(lost, "#ff79bd", 2, z=8)
        rect = None
        if change and change.quick:
            removed = QPainterPath()
            for _, part in change.quick.cuts:
                removed.addPath(section(part))
            if not removed.isEmpty():
                self.view.draw(removed, "#71e6ab", 1, "#286b55", 4)
                rect = removed.boundingRect()
            if change.quick.zone is not None:
                zone = section(change.quick.zone)
                self.view.draw(zone, "#bde4ff", 1.5, z=5, boundary=True)
                if rect is None:
                    rect = zone.boundingRect()
        if shape is not None and k.faces(shape):
            item = self.view.solid(shape, color, fill, 6)
            # Pen bounds in model units would swamp a narrow witness.
            rect = item.path().boundingRect()
        elif not lost.isEmpty():
            rect = lost.boundingRect() if rect is None else rect.united(lost.boundingRect())
        if rect is not None:
            pad = max(rect.width(), rect.height(), 0.01) * 0.25
            self.detail = rect.adjusted(-pad, -pad, pad, pad)
        self.zoom.setEnabled(self.detail is not None)
        bounds = self.view.scene().itemsBoundingRect()
        pad = max(bounds.width(), bounds.height(), 1) * 0.05
        self.view.bounds = bounds.adjusted(-pad, -pad, pad, pad)
        self.view.scene().setSceneRect(
            self.view.bounds.adjusted(-pad * 6, -pad * 6, pad * 6, pad * 6)
        )
        self.view.fit()

    def add_records(self, job, records):
        self.job = job
        self.units = job.units
        self.view.units = job.units
        self.operations = {op.id: op for op in job.operations}
        lookup = {o.id: (i, o.name) for i, o in enumerate(job.operations, 1)}
        with QSignalBlocker(self.choice):
            for key, stock, residual in records:
                i, name = lookup[key]
                self.records[key] = stock, residual
                tag = "Partial plan · " if self.failure else ""
                suffix = " · Wall check" if key in self.changes and self.changes[key].counts else ""
                self.choice.addItem(f"{tag}{i}   {name}{suffix}", key)

    def rejected(self, job, error):
        self.reset()
        self.failure = error
        self.review_positions.setVisible(getattr(error, "change_keys", None) is not None)
        self.add_records(job, error.completed)
        op = next((o for o in job.operations if o.id == error.operation), None)
        self.edit_tool.setText(f"Review T{error.tool}…")
        stage = error.stage.removeprefix(error.operation + "/")
        if op and op.family == Family.PROFILE:
            if stage.startswith(("finish", "spring", "face-finish")):
                self.recovery_page = "Finish"
            elif stage.startswith(("rough", "z-", "x-", "contour-", "cleanup", "face-rough")):
                self.recovery_page = "Rough"
        self.edit_path.setText(
            {"Rough": "Edit roughing…", "Finish": "Edit finishing…"}.get(
                self.recovery_page, "Edit toolpath…"
            )
        )
        title = op.name if op else "Plan"
        if error.tool is not None:
            title += f"   ·   T{error.tool}   ·   {error.stage.removeprefix(error.operation + '/')}   ·   {error.movement}"
        with QSignalBlocker(self.choice):
            self.choice.addItem("Rejected   ·   " + title)
            self.choice.setCurrentIndex(self.choice.count() - 1)
        self.show_snapshot(self.choice.currentIndex())

    def show_failure(self, job, error):
        self.draw_stock(error.stock)
        lines = [error.reason]
        if error.mount is None and error.stock is not None:
            lines.append(
                "Stock before the proposed level."
                if error.stage
                else "Stock at toolpath entry. No specific tool contact was identified."
            )
        if error.mount and error.curve:
            m, c = error.mount, error.curve
            self.view.draw(path([c]), "#ffc77f", 2, z=2)
            # Axial tools only cut on center, but park and change travel may
            # start off center. Position the drawing as in playback.
            self.view.solid(m.insert.at(0j), "#fff0b5", "#90cd8d30", 3).setPos(xy(c.a))
            if m.holder:
                self.view.solid(m.holder.at(c.a), "#7097b4", "#3047849a", 2)
            u = job.units

            def coords(p):
                control = p + m.control
                return f"X{u.display(control.imag * 2):.7g} Z{u.display(control.real):.7g}"

            lines.append(f"Controlled move · {coords(c.a)} → {coords(c.b)} {u.value}")
            body = "axial tool" if isinstance(m, CenterMount) else "insert"
            lines.append(f"Gold shows the {body} at segment start and its anchor path.")
            if m.holder:
                lines.append("Blue shows the simplified bar.")
            lines.append("Check full holders, jaws and fixtures separately.")
            if error.contact_point is not None:
                p = error.contact_point
                lines.append(
                    f"Stock contact · XØ{u.display(p.imag * 2):.10g} Z{u.display(p.real):.10g} {u.value}"
                )
            if error.reason == "Off-center axial envelope meets material":
                lines.append("The travel check uses the full tool diameter through the tip.")
        if error.limiting_edge is not None:
            detail = side_contact(error)
            edge = error.limiting_edge
            if detail:
                limit, reach = detail.limit, detail.reach
                units = job.units
                message = (
                    f"{limit.side.capitalize()} usable length {units.display(limit.usable):.6g} {units.value} "
                    "from nose tangency."
                )
                if reach is not None:
                    edge = edge.translate(detail.translation)
                    if limit.usable > k.EPS:
                        nose = error.curve.a + detail.translation + limit.tangent
                        usable = k.Curve(nose, nose + limit.direction * limit.usable)
                        self.view.draw(path([usable]), "#56e3d2", 3, z=7)
                    message += f" Contact on this segment reaches {units.display(reach):.6g} {units.value}."
                    if reach > limit.usable + k.EPS:
                        message += (
                            f" Over by {units.display(reach - limit.usable):.5g} {units.value}."
                        )
                    legend = (
                        "Teal usable · Pink noncutting"
                        if limit.usable > k.EPS
                        else "Pink noncutting"
                    )
                    lines.append(f"Edge at farthest contact on this segment · {legend}")
                else:
                    lines.append("Pink marks the noncutting section at segment start.")
                lines.insert(1, message)
                lines.append(
                    "Verify the measured length and mount, or review the cut and tool choice."
                )
            else:
                lines.append(
                    "Pink marks the noncutting edge. Check cutting geometry and orientation."
                )
            self.view.draw(path([edge]), "#ff79bd", 4, z=8)
        if error.witness is not None:
            lines.append(
                "Red shows the conflicting section. " + extent_text(error.witness, job.units)
            )
            if "Outside stage permission" in error.reason:
                lines.append(
                    "Check the selected zones, stage leave and stock left by earlier toolpaths."
                )
        self.info.setText("\n".join(lines))
        self.overlay(error.witness, "#ffd1cc", "#ef5546")
