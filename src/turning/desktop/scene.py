"""Draw analytic section boundaries as Qt paths. Rendering never drives stock."""

from math import ceil, floor, log10, pi, tan

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QGraphicsPathItem, QGraphicsScene, QGraphicsView

from .. import kernel as k
from ..advisory import CHUCK_MARGIN
from ..center import Drill
from ..domain import Family, Role
from ..engagement import edge_ribbons, linear_hull
from ..geometry import incoming, resolve, stock_face
from ..tooling import dot
from .corners import authored
from .edge_trace import PassTrace

ACTIVE = "#23696c"
INACTIVE = "#192e3c"
FINISH = "#ffcc77"
CONTOUR = "#73c4ca"


def vertex_label(index, vertex):
    """Keep meaningful names and reserve # for long IDs identified by row."""
    return vertex.id if len(vertex.id) <= 16 and not vertex.id.startswith("#") else f"#{index + 1}"


def edge_captions(profile, units):
    """One entry per machined edge, expressed in the editor's vertex names."""
    draft, breaks = authored(profile)
    vs = draft.vertices
    short = [vertex_label(i, v) for i, v in enumerate(vs)]
    names = {}
    for i, v in enumerate(vs):
        names[v.id] = (f"{short[i - 1]} → {short[i]}", f"{vs[i - 1].id} → {v.id}")
        if i in breaks:
            key, spec = breaks[i]
            kind, code = ("Radius blend", "R") if spec.rounded else ("Chamfer", "C")
            size = f"{units.display(spec.size):.8g}"
            names[key] = (f"{short[i]} · {code} {size}", f"{kind} at {v.id} · {size} {units.value}")
    return draft, names


def grid_step(scale, factor):
    """Choose a 1/2/5 interval in display units at the current pixels per mm."""
    minimum = 74 / (scale * factor)
    base = 10 ** floor(log10(minimum))
    return next(base * n for n in (1, 2, 5, 10) if base * n >= minimum)


def tick_text(index, step, diameter):
    value = index * step * (2 if diameter else 1)
    return ("XØ " if diameter else "Z ") + f"{value:.12g}"


def draw_ticks(painter, bounds, origin, pitch, step, occupied):
    """Label grid intersections at the viewport edges in screen pixels."""
    painter.save()
    painter.resetTransform()
    font = painter.font()
    font.setPixelSize(12)
    painter.setFont(font)
    metrics = painter.fontMetrics()
    painter.setPen(QColor("#9db8c8"))
    w, h = bounds.width(), bounds.height()
    height = metrics.height() + 2
    for diameter, zero, span in ((False, origin.x(), w), (True, origin.y(), h)):
        for i in range(ceil(-zero / pitch), ceil((span - zero) / pitch)):
            pos = zero + i * pitch
            text = tick_text(i, step, diameter)
            width = metrics.horizontalAdvance(text) + 8
            if diameter:
                box = QRectF(w - width - 2, pos - height / 2, width, height)
            else:
                box = QRectF(pos - width / 2, h - height - 2, width, height)
            if not bounds.contains(box) or any(box.intersects(tag) for tag in occupied):
                continue
            painter.fillRect(box, QColor("#db0b151f"))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
            occupied.append(box)
    painter.restore()


def xy(z):
    return QPointF(z.real, z.imag)


def path(curves):
    q = QPainterPath()
    q.moveTo(xy(curves[0].a))
    for c in curves:
        if c.center is None:
            q.lineTo(xy(c.b))
        else:
            # Qt arcTo can introduce a short connector and shift the end of
            # a partial arc. Anchor tangent cubics to the actual endpoints.
            # This subdivision is confined to drawing, including the live mask.
            count = ceil(abs(c.sweep) / (pi / 12))
            handle = 1j * (4 / 3) * tan(c.sweep / (4 * count))
            a = c.a
            for i in range(1, count + 1):
                b = c.b if i == count else c.point(i / count)
                q.cubicTo(
                    xy(a + handle * (a - c.center)),
                    xy(b - handle * (b - c.center)),
                    xy(b),
                )
                a = b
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
        self.setPen(QPen(Qt.PenStyle.NoPen))
        self.setBrush(QBrush(QColor("#334758")))
        self.setZValue(-2)
        self.setToolTip("Simulated stock · current surface")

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
    pointer = Signal(str)
    picked = Signal(str)
    crowded = Signal()

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setViewportUpdateMode(self.ViewportUpdateMode.FullViewportUpdate)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.pan_origin = None
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self.setTransformationAnchor(self.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QColor("#0b151f"))
        self.grid = False
        self.units = None
        self.setMouseTracking(True)
        self.auto = True
        self.mounted = None
        self.tool_items = []
        self.control_marker = None
        self.stock_item = None
        self.record = None
        self.path_mode = "Nose center"
        self.hidden_paths = set()
        self.hidden_moves = set()
        self.edge_item = None
        self.edge_history = None
        self.highlight = None
        self.bounds = QRectF()
        self.points = {}
        self.names = {}
        self.labels = {}

    def wheelEvent(self, event):
        self.auto = False
        f = 1.18 ** (event.angleDelta().y() / 120)
        self.scale(f, f)

    def grid_step(self):
        return grid_step(max(1e-10, self.transform().m11()), self.units.mm(1))

    def pan_to(self, point):
        delta = point - self.pan_origin
        if delta.isNull() or (not self.dragging and delta.manhattanLength() < 4):
            return
        self.dragging = True
        self.auto = False
        self.pan_origin = point
        # Scroll ranges normally vanish when the fitted scene fills only
        # one axis. Give the camera room around the desired viewport, even
        # when dragging beyond the model or zoomed out to a tiny section.
        target = self.mapToScene(self.viewport().rect().translated(-delta)).boundingRect()
        w, h = target.width(), target.height()
        if (
            not self.sceneRect().contains(target)
            or self.sceneRect().width() <= w
            or self.sceneRect().height() <= h
        ):
            self.setSceneRect(target.adjusted(-w, -h, w, h).united(self.bounds))
        self.centerOn(target.center())
        self.viewport().update()

    def mouseMoveEvent(self, event):
        if self.pan_origin is not None:
            self.pan_to(event.position().toPoint())
            event.accept()
        else:
            super().mouseMoveEvent(event)
        if self.units:
            p = self.mapToScene(event.position().toPoint())
            u = self.units
            self.pointer.emit(
                f"Cursor   XØ {u.display(2 * p.y()):.5f}   Z {u.display(p.x()):.5f}   {u.value}"
            )

    def leaveEvent(self, event):
        self.pointer.emit("")
        super().leaveEvent(event)

    def draw_axes(self, painter):
        """Work datums are screen-sized and independent of the minor grid."""
        painter.save()
        painter.resetTransform()
        origin = self.mapFromScene(QPointF(0, 0))
        w, h = self.viewport().width(), self.viewport().height()
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        metric = painter.fontMetrics()
        tags = []
        for vertical, pos, text, color, pattern in (
            (False, origin.y(), "X0  CL", "#72ceff", [12, 4, 2, 4]),
            (True, origin.x(), "Z0", "#d1abff", [6, 4]),
        ):
            if not 0 <= pos < (w if vertical else h):
                continue
            pen = QPen(QColor(color), 1.6)
            pen.setDashPattern(pattern)
            painter.setPen(pen)
            if vertical:
                painter.drawLine(pos, 0, pos, h)
            else:
                painter.drawLine(0, pos, w, pos)
            tw, th = metric.horizontalAdvance(text) + 12, metric.height() + 4
            x = max(2, min(w - tw - 2, pos + 5)) if vertical else 5
            y = 5 if vertical else max(2, min(h - th - 2, pos - th - 4))
            box = QRectF(x, y, tw, th)
            if any(box.intersects(tag) for tag in tags):
                box.moveBottom(h - 5)
            tags.append(box)
            painter.fillRect(box, QColor("#ed0b151f"))
            painter.setPen(QColor(color))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()
        return tags

    def drawForeground(self, painter, rect):
        if self.grid and self.units:
            interval = self.grid_step()
            step = self.units.mm(interval)
            painter.save()
            for vertical, lo, hi in (
                (True, rect.left(), rect.right()),
                (False, rect.top(), rect.bottom()),
            ):
                first = ceil(lo / step)
                for i in range(first, min(first + 300, floor(hi / step) + 1)):
                    if i == 0:
                        continue
                    pen = QPen(QColor("#264d859b"))
                    pen.setCosmetic(True)
                    painter.setPen(pen)
                    v = i * step
                    if vertical:
                        painter.drawLine(QPointF(v, rect.top()), QPointF(v, rect.bottom()))
                    else:
                        painter.drawLine(QPointF(rect.left(), v), QPointF(rect.right(), v))
            painter.restore()
        tags = self.draw_axes(painter) if self.units else []
        if self.stock_item is not None and self.stock_item.isVisible() and not self.names:
            painter.save()
            painter.resetTransform()
            x = 12
            entries = [("Profile", "#66e4c5", Qt.PenStyle.SolidLine)]
            if self.path_mode != "Off":
                entries.extend(
                    [
                        (self.path_mode, "#52a2ff", Qt.PenStyle.DashLine),
                        ("Rapid", "#ff7896", Qt.PenStyle.DashLine),
                    ]
                )
            for label, color, style in entries:
                width = 40 + painter.fontMetrics().horizontalAdvance(label)
                if x + width > self.viewport().width():
                    break
                painter.fillRect(x, 10, width, 24, QColor("#ed0b151f"))
                painter.setPen(QPen(QColor(color), 1.75, style))
                painter.drawLine(x + 5, 22, x + 25, 22)
                painter.setPen(QColor("#dbe8f4"))
                painter.drawText(x + 31, 27, label)
                x += width
            painter.restore()
        if self.grid and self.units:
            transform = self.viewportTransform()
            draw_ticks(
                painter,
                QRectF(self.viewport().rect()),
                transform.map(QPointF()),
                step * transform.m11(),
                interval,
                tags,
            )
        if self.highlight in self.points:
            painter.save()
            painter.resetTransform()
            at = self.mapFromScene(xy(self.points[self.highlight]))
            painter.setBrush(QColor("#ffbd52"))
            painter.setPen(QPen(QColor("#0b151f"), 2))
            painter.drawEllipse(at, 6, 6)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#ffdb83"), 1.5))
            painter.drawEllipse(at, 8, 8)
            painter.restore()
        if not self.names:
            self.labels = {}
            return
        # Place readable IDs in viewport pixels after every zoom, pan or resize.
        painter.save()
        painter.resetTransform()
        self.labels = {}
        painter.setPen(QColor("#ffe2a8"))
        font = painter.fontMetrics()
        points = {i: self.mapFromScene(xy(p)) for i, p in self.points.items()}
        occupied = tags + [QRectF(p.x() - 5, p.y() - 5, 10, 10) for p in points.values()]
        for i, text in self.names.items():
            p = points[i]
            if not self.viewport().rect().contains(p):
                continue
            painter.setPen(QColor("#53ffc8" if self.highlight == i else "#ffe2a8"))
            if self.highlight != i:
                painter.drawEllipse(p, 2, 2)
            w, h = font.horizontalAdvance(text) + 4, font.height() + 2
            for x, y in ((6, 5), (-w - 6, 5), (6, -h - 5), (-w - 6, -h - 5)):
                r = QRectF(p.x() + x, p.y() + y, w, h)
                if not self.viewport().rect().contains(r.toAlignedRect()) or any(
                    r.intersects(a) for a in occupied
                ):
                    continue
                painter.drawLine(
                    p.x(),
                    p.y(),
                    int(r.left() if x > 0 else r.right()),
                    int(r.top() if y > 0 else r.bottom()),
                )
                painter.fillRect(r, QColor("#dc0b151f"))
                painter.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
                self.labels[i] = r
                occupied.append(r)
                break
        painter.restore()

    def click_at(self, at):
        labels = [i for i, r in self.labels.items() if r.contains(QPointF(at)) and i in self.points]
        hits = labels or [
            row
            for row, p in self.points.items()
            if (self.mapFromScene(xy(p)) - at).manhattanLength() <= 10
        ]
        if len(hits) > 1:
            self.crowded.emit()
        elif hits:
            self.pick_vertex(hits[0])
        else:
            for item in self.items(at):
                if item.data(0):
                    self.picked.emit(item.data(0))
                    return

    def mousePressEvent(self, event):
        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self.pan_origin = event.position().toPoint()
            self.pan_button = event.button()
            self.dragging = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.pan_origin is not None and event.button() == self.pan_button:
            self.pan_to(event.position().toPoint())
            at = self.pan_origin
            self.pan_origin = None
            event.accept()
            if not self.dragging and event.button() == Qt.MouseButton.LeftButton:
                self.click_at(at)
            return
        super().mouseReleaseEvent(event)

    def pick_vertex(self, key):
        self.picked.emit(key)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.auto:
            self.fit()

    def fit(self):
        self.auto = True
        self.setSceneRect(QRectF())
        if not self.bounds.isEmpty():
            self.fitInView(self.bounds, Qt.AspectRatioMode.KeepAspectRatio)

    def draw(self, q, color, width=1, fill=None, z=0, *, boundary=False):
        pen = QPen(QColor(color))
        pen.setCosmetic(True)
        pen.setWidthF(width)
        if boundary:
            pen.setStyle(Qt.PenStyle.DashLine)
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
            q.lineTo(z, job.stock.diameter / 2)
            guide = self.draw(q, "#ffa968", 1.5, z=3)
            pen = guide.pen()
            pen.setStyle(style)
            guide.setPen(pen)
            guide.setToolTip(f"{label} Z{job.units.display(z):.9g} {job.units.value}")

    def show_job(self, j, idx, labels=False, result=None, operation=None):
        self.units = j.units
        self.scene().clear()
        self.points = {}
        self.names = {}
        self.labels = {}
        self.mounted = None
        self.tool_items = []
        self.control_marker = None
        self.stock_item = None
        self.record = None
        stock = stock_face(j.stock)
        self.solid(stock, "#6a8096", "#233443" if result is None else "#101b26", -4)
        self.edge_item = None
        self.edge_history = None
        self.hidden_moves = set()
        if result and self.hidden_paths:
            for i in self.hidden_paths:
                first, stop = result.stroke_ranges[i]
                for stroke in result.strokes[first:stop]:
                    self.hidden_moves.update(range(stroke.first, stroke.stop))
        if result and self.path_mode != "Off":
            if self.path_mode == "Cutting edge":
                self.edge_history = PassTrace(result.stock.history, self.hidden_moves)
                self.edge_item = self.draw(QPainterPath(), "#52a2ff", 2.3, z=1, boundary=True)
                self.edge_item.setToolTip("Surface generated by each feed pass")
            for index, rec in enumerate(result.stock.history):
                if index in self.hidden_moves:
                    continue
                c = rec.command
                feed = c.feed_motion
                if feed and self.path_mode == "Cutting edge":
                    continue
                center = self.path_mode == "Nose center"
                travel = c.path if center else c.path.translate(c.tool.control)
                item = self.draw(
                    path([travel]), "#52a2ff" if feed else "#ff7896", 1.5, z=1, boundary=True
                )
                item.setToolTip(
                    ("Mount anchor" if center else "Programmed X/Z")
                    + (" · feed" if feed else " · rapid")
                )
        if result:
            from ..threading import contour

            for i, op in enumerate(j.operations):
                if op.thread and i not in self.hidden_paths:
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
            draft, captions = edge_captions(p, j.units)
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
                    boundary=v.role == Role.BOUNDARY,
                )
                if v.id in finish:
                    title = (
                        "Requested finish" if operation.finish_edges else "Profile in finish region"
                    )
                    edge_item.setToolTip(f"{title} · {captions[v.id][1]}")
            if labels:
                for i, v in enumerate(draft.vertices):
                    self.names[v.id] = vertex_label(i, v)
                    self.points[v.id] = v.point.zx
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
        if self.edge_item is not None:
            self.edge_item.hide()
        if self.stock_item is not None:
            self.stock_item.hide()
        if self.control_marker is not None:
            self.control_marker.hide()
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
        visible = index % len(result.stock.history) not in self.hidden_moves
        if visible and self.path_mode in ("Programmed X/Z", "Nose center"):
            if self.control_marker is None:
                pen = QPen(QColor("#f4fbff"))
                pen.setWidthF(1.5)
                marker = self.scene().addEllipse(-5, -5, 10, 10, pen)
                marker.setFlag(marker.GraphicsItemFlag.ItemIgnoresTransformations)
                marker.setZValue(5)
                marker.setToolTip("Programmed X/Z · tool control point")
                self.control_marker = marker
            center = self.path_mode == "Nose center"
            self.control_marker.setToolTip("Mount anchor" if center else "Programmed X/Z")
            self.control_marker.setPos(xy(pos if center else pos + m.control))
            self.control_marker.show()
        elif self.control_marker is not None:
            self.control_marker.hide()
        if self.stock_item is None:
            self.stock_item = StockItem()
            self.scene().addItem(self.stock_item)
        if self.record is not rec:
            self.record = rec
            self.before = section(rec.before)
            self.cutting = bool(k.faces(rec.removed))
        cut = QPainterPath()
        if self.edge_item is not None:
            shape = rec.frame(fraction)
            stock = section(shape)
            self.edge_item.setPath(self.edge_history.frame(index, shape))
            self.edge_item.show()
        elif fraction == 1:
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
            item.setVisible(visible)
