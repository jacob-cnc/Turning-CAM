"""Draw exact section boundaries as Qt paths. Rendering never drives stock."""

from cmath import phase
from math import degrees

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsScene, QGraphicsView

from .. import kernel as k
from ..domain import Family, Role
from ..geometry import incoming, resolve, stock_face

ACTIVE = "#23696c"
INACTIVE = "#192e3c"
FINISH = "#ffcc77"
CONTOUR = "#73c4ca"


def xy(z):
    return QPointF(z.real, -z.imag)


def path(curves):
    q = QPainterPath()
    q.moveTo(xy(curves[0].a))
    for c in curves:
        if c.center is None:
            q.lineTo(xy(c.b))
        else:
            r = abs(c.a - c.center)
            q.arcTo(
                QRectF(c.center.real - r, -c.center.imag - r, r * 2, r * 2),
                degrees(phase(c.a - c.center)),
                degrees(c.sweep),
            )
    return q


class Preview(QGraphicsView):
    picked = Signal(str)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(self.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(self.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QColor("#0b151f"))
        self.auto = True
        self.frame_items = []
        self.show_paths = False
        self.highlight = None
        self.bounds = QRectF()

    def wheelEvent(self, event):
        self.auto = False
        f = 1.18 ** (event.angleDelta().y() / 120)
        self.scale(f, f)

    def mousePressEvent(self, event):
        for item in self.items(event.position().toPoint()):
            if item.data(0):
                self.picked.emit(item.data(0))
                return
        super().mousePressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.auto:
            self.fit()

    def fit(self):
        self.auto = True
        if not self.bounds.isEmpty():
            self.fitInView(self.bounds, Qt.AspectRatioMode.KeepAspectRatio)

    def draw(self, q, color, width=1, fill=None, z=0):
        pen = QPen(QColor(color))
        pen.setCosmetic(True)
        pen.setWidthF(width)
        item = self.scene().addPath(q, pen, QBrush(QColor(fill)) if fill else QBrush())
        item.setZValue(z)
        return item

    def solid(self, s, color, fill, z=0):
        q = QPainterPath()
        for loop in k.loops(s):
            q.addPath(path(loop))
        return self.draw(q, color, 1, fill, z)

    def show_job(self, j, idx, labels=False, result=None, operation=None):
        self.scene().clear()
        self.frame_items = []
        stock = stock_face(j.stock)
        self.solid(stock, "#6a8096", "#233443" if result is None else "#101b26", -4)
        if result and self.show_paths:
            for rec in result.stock.history:
                c = rec.command
                self.draw(path([c.path]), "#738798" if c.allowed is None else "#5fb7cf", 1, z=1)
        if result:
            from ..threading import contour

            for op in j.operations:
                if op.thread:
                    self.draw(path(contour(op.thread, op.internal)), "#ffd37a", 1.5, z=3)
        if j.profiles:
            p = j.profiles[idx]
            region = resolve(p)
            selected = set()
            finish = set()
            if operation is not None and operation.profile == p.id:
                selected = set(region.zones if operation.zones is None else operation.zones)
                if operation.finish and operation.family == Family.PROFILE:
                    finish = {
                        key
                        for key, owner in region.contour_owners().items()
                        if owner in selected
                        and (operation.finish_edges is None or key in operation.finish_edges)
                    }
            if not result:
                for i, (key, s) in enumerate(region.zones.items()):
                    item = self.solid(s, "#54768b", ["#184453", "#18394a"][i % 2])
                    if operation is not None:
                        item.setBrush(QBrush(QColor(ACTIVE if key in selected else INACTIVE)))
                    if self.highlight == key:
                        item.setBrush(QBrush(QColor("#396585")))
                    item.setToolTip(f"Zone {i + 1}")
                    item.setData(0, key)
            for i, v in enumerate(p.vertices):
                e = incoming(p, i)
                edge_item = self.draw(
                    path([e]),
                    FINISH
                    if v.id in finish
                    else "#66e4c5"
                    if v.role == Role.CONTOUR
                    else "#8facbd",
                    3.5 if v.id in finish else 2 if v.role == Role.CONTOUR else 1,
                    z=2,
                )
                if v.id in finish:
                    title = (
                        "Requested finish" if operation.finish_edges else "Profile in finish region"
                    )
                    edge_item.setToolTip(f"{title} · {p.vertices[i - 1].id} → {v.id}")
                if labels:
                    txt = self.scene().addSimpleText(v.id[:8])
                    txt.setBrush(QColor("#53ffc8" if self.highlight == v.id else "#ffe3a5"))
                    txt.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
                    txt.setPos(xy(v.point.zx))
                    txt.setZValue(5)
                    txt.setData(0, v.id)
            points = {v.id: v.point.zx for v in p.vertices}
            for d in p.divisions:
                self.draw(path([k.Curve(points[d.start], points[d.end])]), "#e9b966", 1.5, z=3)
        self.bounds = self.scene().itemsBoundingRect()
        pad = self.bounds.width() * 0.07
        self.bounds = self.bounds.adjusted(-pad, -pad, pad, pad)
        self.scene().setSceneRect(self.bounds.adjusted(-pad * 4, -pad * 4, pad * 4, pad * 4))
        if self.auto:
            self.fit()
        if result and result.stock.history:
            self.frame(result, 0, 0)

    def frame(self, result, index, fraction):
        for item in self.frame_items:
            self.scene().removeItem(item)
        self.frame_items = []
        rec = result.stock.history[index]
        m = rec.command.tool
        pos = rec.command.path.point(fraction)
        self.frame_items.append(self.solid(rec.frame(fraction), "#a2b4c6", "#334758", -2))
        self.frame_items.append(self.solid(m.insert.at(pos), "#ffe39e", "#cd8d30", 4))
        if m.holder:
            self.frame_items.append(self.solid(m.holder.at(pos), "#555fa6c4", "#1947849a", 3))
