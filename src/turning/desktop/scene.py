"""Draw exact section boundaries as Qt paths. Rendering never drives stock."""

from cmath import phase
from math import ceil, degrees, pi

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QGraphicsItem, QGraphicsPathItem, QGraphicsScene, QGraphicsView

from .. import kernel as k
from ..advisory import CHUCK_MARGIN
from ..center import Drill
from ..domain import Family, Role
from ..engagement import edge_ribbons, linear_hull
from ..geometry import incoming, resolve, stock_face
from ..tooling import dot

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


def display_sweep(insert, c):
    """Cover the moving boundary with consistently wound analytic patches."""
    if isinstance(insert, Drill):
        return section(insert.sweep(c))
    if c.center is None:
        if len(insert.core) == 1:
            return section(k.disk_sweep(c.translate(insert.core[0]), insert.radius))
        return path(linear_hull(insert, c).outline())

    # Every new occupied point is first crossed by a flat or a corner.
    # The end poses close tight arcs. Full corner disks lie within the body.
    outline = insert.outline()
    mask = QPainterPath()
    mask.setFillRule(Qt.FillRule.WindingFill)
    for pose in (c.a, c.b):
        mask.addPath(path([edge.translate(pose) for edge in outline]))
    n = ceil(abs(c.sweep) / pi)
    for i in range(n):
        part = c.portion(i / n, (i + 1) / n)
        for vertex in insert.core:
            patch, _ = k.disk_arc_patch(part.translate(vertex), insert.radius)
            q = path(patch)
            mask.addPath(q if part.sweep > 0 else q.toReversed())
        if i:
            mask.addPath(path([edge.translate(part.a) for edge in outline]))
        for edge in outline:
            if edge.center is None:
                for ribbon in edge_ribbons(edge, part):
                    q = path(ribbon)
                    ccw = dot(1j * edge.tangent(0), ribbon[1].tangent(0.5)) > 0
                    mask.addPath(q if ccw else q.toReversed())
    return mask


class StockItem(QGraphicsPathItem):
    """Clip the transient cut at paint time. Path subtraction is unstable
    when a blade overlaps the boundary of a previous plunge.
    """

    def __init__(self):
        super().__init__()
        self.cut = QPainterPath()
        pen = QPen(QColor("#a2b4c6"))
        pen.setCosmetic(True)
        self.setPen(pen)
        self.setBrush(QBrush(QColor("#334758")))
        self.setZValue(-2)

    def display(self, stock, cut):
        self.cut = cut
        self.setPath(stock)
        self.update()

    def paint(self, painter, option, widget=None):
        super().paint(painter, option, widget)
        if not self.cut.isEmpty():
            painter.save()
            painter.setClipPath(self.path(), Qt.ClipOperation.IntersectClip)
            painter.setBrush(QColor("#101b26"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPath(self.cut)
            painter.restore()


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

    def chuck_guides(self, job):
        # Draw after setting fit bounds. An off-screen face must never shrink the work.
        face = job.chuck_z
        if face is None:
            return
        for z, label, style in (
            (face, "Chuck face", Qt.PenStyle.SolidLine),
            (face + CHUCK_MARGIN, "Chuck advisory", Qt.PenStyle.DashLine),
        ):
            if not self.scene().sceneRect().left() <= z <= self.scene().sceneRect().right():
                continue
            q = QPainterPath(QPointF(z, 0))
            q.lineTo(z, -job.stock.diameter / 2)
            guide = self.draw(q, "#ffa968", 1.5, z=3)
            pen = guide.pen()
            pen.setStyle(style)
            guide.setPen(pen)
            guide.setToolTip(f"{label} Z{job.units.display(z):.9g} {job.units.value}")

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
        self.chuck_guides(j)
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
            self.stock_item = StockItem()
            self.scene().addItem(self.stock_item)
        if self.record is not rec:
            self.record = rec
            self.before = section(rec.before)
            self.cutting = bool(k.faces(rec.removed))
        cut = QPainterPath()
        if fraction == 1:
            stock = section(rec.after)
        elif not self.cutting or fraction * rec.command.path.length <= k.EPS:
            stock = self.before
        elif playing:
            try:
                cut = display_sweep(m.insert, rec.command.path.portion(0, fraction))
                stock = self.before
            except k.GeometryError:
                stock = section(rec.frame(fraction))
        else:
            stock = section(rec.frame(fraction))
        self.stock_item.display(stock, cut)
        self.stock_item.show()
        for item in self.tool_items:
            item.show()
