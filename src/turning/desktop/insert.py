"""Editable reference suggestions and a live view of mounted insert geometry."""

from dataclasses import replace

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QPainterPath
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..designations import REFERENCES, lookup
from ..domain import Kind
from ..tooling import EdgeLengthError, mount
from .scene import Preview, path


class Suggestion(QWidget):
    def __init__(self, form):
        super().__init__()
        self.form = form
        self.original = form.readers.copy()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.code = QComboBox()
        self.code.setEditable(True)
        self.code.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.code.setCompleter(None)
        self.code.addItems([item.label for item in REFERENCES])
        self.code.setMaxVisibleItems(len(REFERENCES))
        self.code.setCurrentIndex(-1)
        self.code.lineEdit().setPlaceholderText("ISO / ANSI or custom")
        self.code.setToolTip(
            "Enter a reference such as DNMG442 and press Enter. Fill fields replaces name, IC, included angle and nose radius."
        )
        row.addWidget(self.code, 1)
        self.use = QPushButton("Fill fields")
        self.use.setAutoDefault(False)
        row.addWidget(self.use)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.code.currentTextChanged.connect(self.update_hint)
        self.code.installEventFilter(self)
        self.code.lineEdit().installEventFilter(self)
        self.use.clicked.connect(self.fill)
        self.update_hint()

    def eventFilter(self, watched, event):
        if (
            event.type() == QEvent.Type.KeyPress
            and event.key()
            in (
                Qt.Key.Key_Return,
                Qt.Key.Key_Enter,
            )
            and not self.code.view().isVisible()
        ):
            self.use.click()
            return True
        return super().eventFilter(watched, event)

    def update_hint(self):
        text = self.code.currentText().strip()
        ref = lookup(text)
        self.use.setEnabled(ref is not None)
        if ref is None:
            family = text.upper()
            count = sum(r.iso.split()[0] == family for r in REFERENCES)
            if count:
                self.note.setText(
                    f"{count} {family} sizes available. Choose a full designation in the list, then click Fill fields."
                )
                return
            self.note.setText(
                "No exact reference. Enter custom dimensions below."
                if text
                else "Choose a reference or enter dimensions below."
            )
            return
        u = self.form.u
        self.note.setText(
            f"{ref.label}  /  {ref.ansi}\nIC {u.display(ref.ic):.7g}   {ref.included:g}°   R{u.display(ref.nose):.7g} {u.value}"
        )

    def fill(self):
        code = self.code.currentText().strip()
        ref = lookup(code)
        if ref is None:
            return
        f = self.form
        f.controls["name"].setText(code.upper())
        for key, x in (("ic", ref.ic), ("included", ref.included), ("nose", ref.nose)):
            text = f"{x if key == 'included' else f.u.display(x):.14g}"
            field = f.controls[key]
            field.setText(text)
            # Preserve the published mm value when the inch text is unchanged.
            read = self.original[key]
            f.readers[key] = lambda x=x, text=text, field=field, read=read: (
                x if field.text().strip() == text else read()
            )
        self.code.setCurrentIndex(-1)
        self.code.clearEditText()
        self.note.setText("Filled name, IC, angle and nose. Check measured lengths and mount.")


class MountView(QWidget):
    def __init__(self, tool, form):
        super().__init__()
        self.tool = tool
        self.form = form
        self.setMinimumWidth(275)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Mounted insert    +X ↓    +Z →"), 1)
        fit = QPushButton("Fit")
        fit.setAutoDefault(False)
        bar.addWidget(fit)
        layout.addLayout(bar)
        self.view = Preview()
        self.view.setMinimumHeight(245)
        fit.clicked.connect(self.view.fit)
        self.view.picked.connect(self.focus_edge)
        layout.addWidget(self.view, 1)
        self.legend = QLabel()
        self.legend.setWordWrap(True)
        layout.addWidget(self.legend)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        for name, w in form.controls.items():
            if name == "cutting_arcs":
                for box in w.boxes:
                    box.toggled.connect(self.refresh)
            elif hasattr(w, "textChanged"):
                w.textChanged.connect(self.refresh)
            elif hasattr(w, "toggled"):
                w.toggled.connect(self.refresh)
            else:
                w.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def focus_edge(self, key):
        field = self.form.controls[key]
        field.setFocus()
        field.selectAll()

    def refresh(self, *args):
        view = self.view
        view.scene().clear()
        self.legend.clear()
        self.status.clear()
        kind = self.form.readers["kind"]()
        self.setVisible(kind not in (Kind.DRILL, Kind.TAP))
        if kind in (Kind.DRILL, Kind.TAP):
            return
        try:
            t = replace(self.tool, **self.form.values())
            m = mount(t)
            if kind in (Kind.TURN, Kind.BORE) and not (t.primary > 0 or t.secondary > 0):
                raise ValueError("Enter at least one measured cutting length.")
        except EdgeLengthError as exc:
            u = self.form.u
            self.status.setText(
                f"Check dimensions. {exc.role.capitalize()} usable length must be between 0 and {u.display(exc.limit):.9g} {u.value}. Measure from nose tangency."
            )
            return
        except (ValueError, RuntimeError, OverflowError) as exc:
            self.status.setText("Check dimensions. " + str(exc))
            return
        if m.holder:
            view.draw(path(m.holder.outline()), "#61748b", 1, "#1f3040")
        view.draw(path(m.insert.outline()), "#94a7bb", 1, "#26394b")
        for edge in m.edges:
            if edge.role == "body":
                continue
            item = view.draw(
                path([edge.curve]), "#56e3d2" if edge.role == "secondary" else "#ffca70", 4, z=2
            )
            item.setToolTip(edge.role)
            if edge.role in ("primary", "secondary"):
                item.setData(0, edge.role)
                item.setCursor(Qt.CursorShape.PointingHandCursor)
        bounds = view.scene().itemsBoundingRect()
        size = max(bounds.width(), bounds.height()) * 0.016
        marker = QPainterPath()
        z, x = m.control.real, m.control.imag
        for dz, dx in ((size, 0), (0, size)):
            marker.moveTo(z - dz, x - dx)
            marker.lineTo(z + dz, x + dx)
        view.draw(marker, "#ff85bb", 2, z=4)
        margin = size * 5
        view.bounds = view.scene().itemsBoundingRect().adjusted(-margin, -margin, margin, margin)
        view.scene().setSceneRect(view.bounds)
        view.fit()
        if kind in (Kind.TURN, Kind.BORE):
            self.legend.setText(
                '<font color="#ffca70">Primary and nose</font>   ·   <font color="#56e3d2">Secondary</font><br>Click a colored straight edge to edit its usable length from nose tangency.'
            )
        elif kind == Kind.FACE_BLADE:
            low, high = t.first_cut_min, t.first_cut_max
            if low is None and high is None:
                detail = "No first-cut range set."
            elif low is None or high is None or not t.width <= low <= high:
                detail = (
                    "Enter both center limits in order. Minimum must be at least the blade width."
                )
            else:
                d = self.form.u.display
                detail = (
                    f"Inner edge Ø{d(low - t.width):.8g} to {d(high - t.width):.8g}\n"
                    f"Outer edge Ø{d(low + t.width):.8g} to {d(high + t.width):.8g} {self.form.u.value}"
                )
            self.legend.setText(
                f"Gold may cut. Gray must clear material.\nFirst cut uses blade center regardless of Q.\n{detail}\nVerify shank curvature separately."
            )
        else:
            self.legend.setText("Gold may cut. Gray must clear material.")
        u = self.form.u
        self.status.setText(
            f"Pink cross   Q{t.q} control relative to anchor\nX diameter {u.display(2 * m.control.imag):.7g}   Z {u.display(m.control.real):.7g} {u.value}"
        )
