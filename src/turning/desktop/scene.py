"""Draw exact section boundaries as Qt paths. Rendering never drives stock."""

from cmath import phase
from math import ceil, degrees, pi

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QTransform,
)
from PySide6.QtWidgets import QGraphicsItem, QGraphicsScene, QGraphicsView

from .. import kernel as k
from ..center import Drill
from ..domain import Family, Role
from ..engagement import arc_ribbons, linear_hull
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


def section(shape):
    q = QPainterPath()
    for loop in k.loops(shape):
        q.addPath(path(loop))
    return q


# Qt flattens curves in path operations. Work in enlarged display coordinates.
# Keep rounded polygon ribbons at a lower scale. Qt creates a large
# number of nearly coincident edges if these are stroked at stock scale.
_SCALE = QTransform.fromScale(64, 64)
_CORE = QTransform.fromScale(16, 16)
_TO_STOCK = _CORE.inverted()[0] * _SCALE
_UNSCALE = _SCALE.inverted()[0]


def display_sweep(insert, c):
    """Temporary mask in enlarged Qt coordinates. Never used for planning."""
    if isinstance(insert, Drill):
        return _SCALE.map(section(insert.sweep(c)))
    if len(insert.core) > 1 and c.center is None:
        return _SCALE.map(path(linear_hull(insert, c).outline()))
    rounded = QPainterPathStroker()
    rounded.setWidth(2 * insert.radius * _SCALE.m11())
    rounded.setCapStyle(Qt.PenCapStyle.RoundCap)
    rounded.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    if len(insert.core) == 1:
        rounded.setCurveThreshold(0.001)
        return rounded.createStroke(_SCALE.map(path([c.translate(insert.core[0])])))
    # Use the kernel sweep's own arc boundaries. Combine the core patches
    # before rounding so internal edges never become holes in the mask.
    rounded.setWidth(2 * insert.radius * _CORE.m11())
    core = QPainterPath()
    n = ceil(abs(c.sweep) / (pi / 2))
    for i in range(n):
        part = c.portion(i / n, (i + 1) / n)
        for p in (part.a, part.b):
            end = QPainterPath()
            for j, v in enumerate(insert.core):
                (end.lineTo if j else end.moveTo)(xy(v + p))
            end.closeSubpath()
            core = core.united(_CORE.map(end))
        for ribbon in arc_ribbons(insert, part):
            core = core.united(_CORE.map(path(ribbon)))
    return _TO_STOCK.map(core.united(rounded.createStroke(core)))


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
        self.mounted = None
        self.tool_items = []
        self.stock_item = None
        self.record = None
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
        return self.draw(section(s), color, 1, fill, z)

    def show_job(self, j, idx, labels=False, result=None, operation=None):
        self.scene().clear()
        self.mounted = None
        self.tool_items = []
        self.stock_item = None
        self.record = None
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

    def hide_frame(self):
        if self.stock_item is not None:
            self.stock_item.hide()
        for item in self.tool_items:
            item.hide()
        self.record = None

    def frame(self, result, index, fraction, *, playing=False):
        rec = result.stock.history[index]
        m = rec.command.tool
        pos = rec.command.path.point(fraction)
        if self.mounted != m:
            for item in self.tool_items:
                self.scene().removeItem(item)
            self.tool_items = [self.solid(m.insert.at(0j), "#ffe39e", "#cd8d30", 4)]
            if m.holder:
                self.tool_items.append(self.solid(m.holder.at(0j), "#555fa6c4", "#1947849a", 3))
            self.mounted = m
        for item in self.tool_items:
            item.setPos(xy(pos))
        if self.stock_item is None:
            self.stock_item = self.draw(QPainterPath(), "#a2b4c6", 1, "#334758", -2)
        if self.record is not rec:
            self.record = rec
            self.before = section(rec.before)
            self.cutting = bool(k.faces(rec.removed))
        if fraction == 1:
            stock = section(rec.after)
        elif not self.cutting or fraction * rec.command.path.length <= k.EPS:
            stock = self.before
        elif playing:
            try:
                mask = display_sweep(m.insert, rec.command.path.portion(0, fraction))
                stock = _UNSCALE.map(_SCALE.map(self.before).subtracted(mask))
            except k.GeometryError:
                stock = section(rec.frame(fraction))
        else:
            stock = section(rec.frame(fraction))
        self.stock_item.setPath(stock)
        self.stock_item.show()
        for item in self.tool_items:
            item.show()
