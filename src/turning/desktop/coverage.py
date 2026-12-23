"""Profile-space picking for operation scope. Only authored IDs leave the view."""

from PySide6.QtCore import QSignalBlocker, Qt, QRectF, QPointF
from PySide6.QtGui import QBrush, QColor, QPainterPathStroker
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget, QListWidget, QCheckBox

from ..domain import Family, Role
from ..geometry import incoming
from .scene import ACTIVE, CONTOUR, FINISH, INACTIVE, Preview, edge_captions, path


class ScopeMap(Preview):
    def __init__(self, region, edge_mode, captions, *, read_only=False):
        super().__init__()
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumHeight(200)
        self.setMaximumHeight(270)
        self.read_only = read_only
        self.edge_mode = edge_mode
        self.current_zone = None
        self.zones = {}
        self.edges = {}
        self.setMouseTracking(True)
        p = region.profile
        for i, (key, shape) in enumerate(region.zones.items(), 1):
            item = self.solid(shape, "#6a8ba7", INACTIVE)
            item.setToolTip(f"Zone {i}")
            self.zones[key] = item
        for i, v in enumerate(p.vertices):
            item = self.draw(
                path([incoming(p, i)]), "#728a9e", 1, z=1, boundary=v.role == Role.BOUNDARY
            )
            if v.role == Role.CONTOUR:
                item.setToolTip(captions[v.id][1])
                self.edges[v.id] = item
        rect = self.scene().itemsBoundingRect()
        margin = max(rect.width(), rect.height()) * 0.055
        self.bounds = rect.adjusted(-margin, -margin, margin, margin)
        self.scene().setSceneRect(rect.adjusted(-margin * 5, -margin * 5, margin * 5, margin * 5))

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        if self.edge_mode:
            return
        painter.save()
        painter.resetTransform()
        font = painter.font()
        font.setBold(True)
        font.setPixelSize(12)
        painter.setFont(font)
        used = []
        for n, (key, item) in enumerate(self.zones.items(), 1):
            shape = self.viewportTransform().map(item.path())
            bounds = shape.boundingRect().intersected(QRectF(self.viewport().rect()))
            if bounds.isEmpty():
                continue
            badge = QRectF(0, 0, max(18, 9 * len(str(n)) + 6), 18)
            best = None
            score = -1
            for x in (5, 3, 7, 1, 9):
                for y in (5, 3, 7, 1, 9):
                    point = bounds.topLeft() + QPointF(bounds.width()*x/10, bounds.height()*y/10)
                    if not shape.contains(point):
                        continue
                    badge.moveCenter(point)
                    rank = 2 * int(not any(badge.intersects(b) for b in used)) + int(shape.contains(badge))
                    if rank > score:
                        best, score = point, rank
                    if score == 3:
                        break
                if score == 3:
                    break
            if best is None:
                continue
            badge.moveCenter(best)
            used.append(QRectF(badge))
            active = key == self.current_zone
            painter.setPen(QColor("#ffc562" if active else "#a6f1e2"))
            painter.setBrush(QColor("#ffc562" if active else "#0c1925"))
            painter.drawRoundedRect(badge, 5, 5)
            painter.setPen(QColor("#0c1925" if active else "#ffffff"))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(n))
        painter.restore()

    def mark(self, zones, edges, conflicts):
        for key, item in self.zones.items():
            item.setBrush(QBrush(QColor(ACTIVE if key in zones else INACTIVE)))
        for key, item in self.edges.items():
            pen = item.pen()
            pen.setColor(
                QColor("#ff877e" if key in conflicts else FINISH if key in edges else CONTOUR)
            )
            pen.setWidthF(3.5 if key in edges else 1.5)
            item.setPen(pen)

    def hit(self, point):
        if not self.edge_mode:
            hits = [
                key
                for key, item in self.zones.items()
                if item.path().contains(self.mapToScene(point))
            ]
        else:
            # Use device pixels so zoom does not change the mouse target.
            stroke = QPainterPathStroker()
            stroke.setWidth(14)
            hits = [
                key
                for key, item in self.edges.items()
                if stroke.createStroke(self.viewportTransform().map(item.path())).contains(point)
            ]
        return hits[0] if len(hits) == 1 else None

    def click_at(self, at):
        if self.read_only:
            return
        key = self.hit(at)
        if key:
            self.picked.emit(key)


def comparison(old, op, units, view, fit):
    """Show the original toolpath request without transferring any selection."""
    _, captions = edge_captions(old.profile, units)
    before = ScopeMap(old, view.edge_mode, captions, read_only=True)
    before.units = units
    zones = set(old.zones if op.zones is None else op.zones)
    edges = set()
    if op.family == Family.PROFILE and op.finish is not None:
        owners = old.contour_owners()
        edges = (
            {key for key, zone in owners.items() if zone in zones}
            if op.finish_edges is None
            else set(op.finish_edges)
        )
    before.mark(zones, edges, set())
    pair = QHBoxLayout()
    common = view.bounds.united(before.bounds)
    margin = max(common.width(), common.height())
    for panel, title in ((before, "Original · read only"), (view, "Edited · select here")):
        panel.bounds = common
        panel.scene().setSceneRect(common.adjusted(-margin, -margin, margin, margin))
        column = QVBoxLayout()
        column.addWidget(QLabel(title))
        column.addWidget(panel)
        pair.addLayout(column, 1)
    fit.setText("Fit both")
    fit.clicked.connect(before.fit)
    return pair, before


class ZoneOrder(QWidget):
    """Separate the order of roughing from finish scope and zone permission."""
    def __init__(self, region, form, op):
        super().__init__()
        self.form = form
        self.keys = tuple(region.zones)
        self.order = [key for key in op.rough_zone_order if key in self.keys]
        self.order.extend(key for key in self.keys if key not in self.order)
        self.labels = {}
        from ..longitudinal import extrema
        for n, (key, shape) in enumerate(region.zones.items(), 1):
            points = tuple(extrema(shape))
            z = [form.u.display(v.real) for v in points]
            x = [form.u.display(2*v.imag) for v in points]
            self.labels[key] = f"Zone {n}    Z{max(z):.6g} to Z{min(z):.6g}   XØ{min(x):.5g}–{max(x):.5g} {form.u.value}"
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.enabled = QCheckBox("Custom roughing order")
        self.enabled.setChecked(bool(op.rough_zone_order))
        box.addWidget(self.enabled)
        row = QHBoxLayout()
        self.list = QListWidget()
        self.list.setMaximumHeight(130)
        row.addWidget(self.list)
        arrows = QVBoxLayout()
        for label, step in (("Move up", -1), ("Move down", 1)):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(lambda checked=False, delta=step: self.move_zone(delta))
            arrows.addWidget(b)
        row.addLayout(arrows)
        self.arrows = arrows
        box.addLayout(row)
        self.note = QLabel()
        self.note.setWordWrap(True)
        box.addWidget(self.note)
        for w in (*form.controls.values(), self.enabled):
            w.toggled.connect(self.refresh)
        self.list.currentRowChanged.connect(self.buttons)
        self.refresh()

    def buttons(self, *_):
        i = self.list.currentRow()
        for n, ok in enumerate((i > 0, 0 <= i < self.list.count() - 1)):
            self.arrows.itemAt(n).widget().setEnabled(self.enabled.isChecked() and ok)

    def refresh(self, *_):
        controls = self.form.controls
        self.active = [k for k in self.order if controls["all"].isChecked() or controls[k].isChecked()]
        self.list.clear()
        for i, key in enumerate(self.active, 1):
            self.list.addItem(f"{i}.   {self.labels[key]}")
        self.list.setCurrentRow(0)
        self.list.setEnabled(self.enabled.isChecked())
        self.enabled.setEnabled(len(self.active) > 1)
        self.note.setText("Select at least two zones or divide the profile first." if len(self.active) < 2 else
                          "Facing runs first. Each zone opens in the listed order. Shared edges are cleared with remaining stock before finishing." if self.enabled.isChecked() else
                          "Automatic order uses the settings on the Rough tab.")
        self.buttons()

    def move_zone(self, delta):
        i = self.list.currentRow()
        j = i + delta
        if i < 0 or not 0 <= j < len(self.active):
            return
        a, b = self.order.index(self.active[i]), self.order.index(self.active[j])
        self.order[a], self.order[b] = self.order[b], self.order[a]
        self.refresh()
        self.list.setCurrentRow(j)

    def value(self):
        return tuple(self.active) if self.enabled.isChecked() and len(self.active) > 1 else ()


class Coverage:
    def __init__(self, region, zones, edges, *, previous=None):
        self.originals = []
        self.owners = region.contour_owners()
        self.forms = (zones, edges)
        self.maps = []
        self.labels = []
        _, captions = edge_captions(region.profile, edges.u)
        for i, form in enumerate(self.forms):
            view = ScopeMap(region, bool(i), captions)
            view.units = edges.u
            self.maps.append(view)
            label = QLabel()
            self.labels.append(label)
            label.setWordWrap(True)
            row = QHBoxLayout()
            row.addWidget(label, 1)
            fit = QPushButton("Fit")
            fit.setAutoDefault(False)
            fit.clicked.connect(view.fit)
            row.addWidget(fit)
            form.insertRow(0, row)
            if previous is None:
                form.insertRow(1, view)
            else:
                pair, before = comparison(*previous, edges.u, view, fit)
                self.originals.append(before)
                form.insertRow(1, pair)
            view.picked.connect(lambda key, i=i: self.pick(i, key))
            for control in form.controls.values():
                control.toggled.connect(self.update)
        self.finish = True
        self.update()

    def pick(self, i, key):
        controls = self.forms[i].controls
        target = "edge:" + key if i else key
        if controls["all"].isChecked():
            # The first click replaces whole scope with an explicit selection.
            for name, w in controls.items():
                if name != "all":
                    with QSignalBlocker(w):
                        w.setChecked(name == target)
            controls["all"].setChecked(False)
        else:
            controls[target].toggle()

    def update(self):
        z, e = self.forms
        for form in self.forms:
            for key, w in form.controls.items():
                if key != "all":
                    w.setEnabled(not form.readers["all"]())
        zones = {
            key
            for key, read in z.readers.items()
            if key != "all" and (z.readers["all"]() or read())
        }
        allowed = {key for key, owner in self.owners.items() if owner in zones}
        edges = (
            allowed
            if e.readers["all"]()
            else {key[5:] for key, read in e.readers.items() if key != "all" and read()}
        )
        for form, active, prefix in ((z, zones, ""), (e, edges, "edge:")):
            if form.readers["all"]():
                for name, w in form.controls.items():
                    if name != "all":
                        with QSignalBlocker(w):
                            w.setChecked(name.removeprefix(prefix) in active)
        if not self.finish:
            edges = set()
        self.conflicts = edges - allowed
        for view in self.maps:
            view.mark(zones, edges, self.conflicts)
        warning = ""
        if not zones:
            warning = "Select at least one zone."
        elif self.conflicts:
            warning = "Red edges fall outside permission. Adjust zones or finish extent."
        elif self.finish and not edges:
            warning = "No finish edge selected."
        for i, label in enumerate(self.labels):
            mode = "edges" if i else "zones"
            msg = f"Teal · Permitted zones {len(zones)}/{len(z.controls) - 1}"
            if self.finish:
                if self.conflicts:
                    msg += f"     Within permission · {len(edges - self.conflicts)}/{len(edges)} requested edges"
                else:
                    description = "Profile edges" if e.readers["all"]() else "Requested edges"
                    msg += f"     Gold · {description} {len(edges)}/{len(self.owners)}"
            hint = (
                f"Click to select {mode}. The first pick replaces All."
                if self.forms[i].readers["all"]()
                else f"Click {mode} to add or remove them."
            )
            label.setText(msg + "\n" + (warning or hint))
