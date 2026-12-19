"""Profile-space picking for operation scope. Only authored IDs leave the view."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QBrush, QColor, QPainterPathStroker
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton

from ..domain import Role
from ..geometry import incoming
from .scene import ACTIVE, CONTOUR, FINISH, INACTIVE, Preview, path


class ScopeMap(Preview):
    def __init__(self, region, edge_mode):
        super().__init__()
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumHeight(200)
        self.setMaximumHeight(270)
        self.edge_mode = edge_mode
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
                item.setToolTip(f"{p.vertices[i - 1].id} → {v.id}")
                self.edges[v.id] = item
        rect = self.scene().itemsBoundingRect()
        margin = max(rect.width(), rect.height()) * 0.055
        self.bounds = rect.adjusted(-margin, -margin, margin, margin)
        self.scene().setSceneRect(rect.adjusted(-margin * 5, -margin * 5, margin * 5, margin * 5))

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

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            key = self.hit(event.position().toPoint())
            if key:
                self.picked.emit(key)
                event.accept()
                return
        super().mousePressEvent(event)


class Coverage:
    def __init__(self, region, zones, edges):
        self.owners = region.contour_owners()
        self.forms = (zones, edges)
        self.maps = []
        self.labels = []
        for i, form in enumerate(self.forms):
            view = ScopeMap(region, bool(i))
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
            form.insertRow(1, view)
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
