"""Static review of known stock snapshots, independent of playback and machine state."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import kernel as k
from ..domain import Family
from ..longitudinal import extrema
from .scene import Preview, path


def extent_text(shape, units):
    points = tuple(extrema(shape))
    if not points:
        return ""
    x = [units.display(p.imag * 2) for p in points]
    z = [units.display(p.real) for p in points]
    return f"Section bounds · XØ {min(x):.8g} to {max(x):.8g}   Z {min(z):.8g} to {max(z):.8g} {units.value}"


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
        self.zoom = QPushButton("Focus area")
        row.addWidget(self.zoom)
        fit = QPushButton("Fit all")
        row.addWidget(fit)
        layout.addLayout(row)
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
        self.records = {}
        self.detail = None
        self.choice.clear()
        self.zoom.setEnabled(False)
        self.info.setText("Generate a review to inspect remaining material or a rejected move.")

    def focus_area(self):
        if self.detail is not None:
            self.view.auto = False
            self.view.fitInView(self.detail, Qt.AspectRatioMode.KeepAspectRatio)

    def show_snapshot(self, index):
        if index < 0:
            return
        key = self.choice.itemData(index)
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
                self.info.setText("Stock after Quick Moves. No target residual is inferred.")
            self.overlay(None, "#ffd36b", "#e89a36")
            return
        area = k.area(residual) / u.mm(1) ** 2
        present = bool(k.faces(residual))
        description = (
            "Amber shows material left in this operation’s target. It may include intentional allowance or corner stock."
            if present
            else "No remaining section detected in this target at kernel resolution."
        )
        if present:
            description += "\n" + extent_text(residual, u)
        self.info.setText(f"At operation end · {area:.8g} {u.value}² remaining\n" + description)
        self.overlay(residual if present else None, "#ffd36b", "#e89a36")

    def snapshots(self, result, selected):
        self.reset()
        self.job = result.job
        self.units = result.job.units
        self.operations = {op.id: op for op in result.job.operations}
        residuals = dict(result.residuals)
        lookup = {o.id: (i, o.name) for i, o in enumerate(result.job.operations, 1)}
        with QSignalBlocker(self.choice):
            for key, stock in result.end_stock:
                i, name = lookup[key]
                self.records[key] = stock, residuals.get(key)
                self.choice.addItem(f"{i}   {name}", key)
            if selected and selected.id in self.records:
                self.choice.setCurrentIndex(self.choice.findData(selected.id))
        if self.records:
            self.show_snapshot(self.choice.currentIndex())
        else:
            self.info.setText("These operations have no modeled residual section.")

    def draw_stock(self, stock):
        if stock is not None:
            self.view.solid(stock, "#a2b4c6", "#334758", -2)

    def overlay(self, shape, color, fill):
        self.detail = None
        if shape is not None and k.faces(shape):
            item = self.view.solid(shape, color, fill, 6)
            # Pen bounds in model units would swamp a narrow witness.
            rect = item.path().boundingRect()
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

    def rejected(self, job, error):
        self.reset()
        op = next((o for o in job.operations if o.id == error.operation), None)
        title = op.name if op else "Plan"
        if error.tool is not None:
            title += f"   ·   T{error.tool}   ·   {error.stage.removeprefix(error.operation + '/')}   ·   {error.movement}"
        with QSignalBlocker(self.choice):
            self.choice.addItem("Rejected   ·   " + title)
        self.draw_stock(error.stock)
        lines = [error.reason]
        if error.mount is None and error.stock is not None:
            lines.append(
                "Stock before the proposed level."
                if error.stage
                else "Stock at operation entry. No specific tool contact was identified."
            )
        if error.mount and error.curve:
            m, c = error.mount, error.curve
            self.view.draw(path([c]), "#ffc77f", 2, z=2)
            self.view.solid(m.insert.at(c.a), "#fff0b5", "#90cd8d30", 3)
            if m.holder:
                self.view.solid(m.holder.at(c.a), "#7097b4", "#3047849a", 2)
            u = job.units

            def coords(p):
                control = p + m.control
                return f"X{u.display(control.imag * 2):.7g} Z{u.display(control.real):.7g}"

            lines.append(f"Controlled move · {coords(c.a)} → {coords(c.b)} {u.value}")
            lines.append("Gold shows the insert at segment start and its anchor path.")
        if error.limiting_edge is not None:
            self.view.draw(path([error.limiting_edge]), "#ff79bd", 4, z=5)
            lines.append(
                "Pink marks the noncutting edge. Check usable edge lengths and orientation."
            )
        if error.witness is not None:
            lines.append(
                "Red shows the conflicting section. " + extent_text(error.witness, job.units)
            )
            if "Outside stage permission" in error.reason:
                lines.append(
                    "Check the selected zones, stage leave and stock left by earlier operations."
                )
        self.info.setText("\n".join(lines))
        self.overlay(error.witness, "#ffd1cc", "#ef5546")
