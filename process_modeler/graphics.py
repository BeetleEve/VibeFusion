from __future__ import annotations

import math
import copy
from functools import lru_cache
from PySide6.QtCore import Qt, QPointF, QRectF, Signal, QTimer
from PySide6.QtGui import QColor, QPen, QBrush, QFont, QPainterPath, QPolygonF, QPainter, QTextOption, QFontMetricsF
from PySide6.QtWidgets import QGraphicsScene, QGraphicsObject, QGraphicsItem, QGraphicsTextItem, QGraphicsView

from .model import Node, Arrow, Endpoint, uid, next_number

PAPER = QColor('#fffbee')
from .geometry import point, route, DIRECTIONS, WORK, PORTS, boundary_side, slide, move_segment


from .typography import diagram_font, word_lines, balanced_word_lines, metrics


def rounded_path(points):
    path = QPainterPath(points[0])
    for i in range(1, len(points)-1):
        prev, cur, nxt = points[i-1:i+2]
        dist1, dist2 = (cur-prev).manhattanLength(), (nxt-cur).manhattanLength()
        radius = min(6, dist1/2, dist2/2)
        if not dist1 or not dist2:
            continue
        before, after = cur+(prev-cur)*(radius/dist1), cur+(nxt-cur)*(radius/dist2)
        path.lineTo(before)
        path.quadTo(cur, after)
    path.lineTo(points[-1])
    return path


class NodeItem(QGraphicsObject):
    def __init__(self, node, scene):
        super().__init__()
        self.node, self.editor = node, scene
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemSendsGeometryChanges)
        self.setPos(node.x, node.y)
        self.setZValue(3)
        self.setAcceptHoverEvents(True)
        self.resizing = False

    def boundingRect(self):
        return QRectF(-5, -5, self.node.w+10, self.node.h+10)

    def paint(self, p, option, widget=None):
        n = self.node
        selected = self.isSelected() and not self.editor.exporting
        p.setPen(QPen(QColor(n.color), 1.8))
        p.setBrush(QColor(n.fill))
        rect = QRectF(0, 0, n.w, n.h)
        if n.kind == 'process':
            p.drawRoundedRect(rect, 10, 10)
        elif n.kind == 'store':
            p.drawLine(0, 0, int(n.w), 0)
            p.drawLine(0, int(n.h), int(n.w), int(n.h))
            p.drawLine(0, 0, 0, int(n.h))
            column = max(14, metrics(n, n.meta_font_size).horizontalAdvance(n.number)+6)
            p.drawLine(QPointF(column, 0), QPointF(column, n.h))
        else:
            p.drawRect(rect)
            if n.kind == 'external':
                # The heavy top and left edges are the external-entity symbol,
                # not a drop shadow. There is deliberately no right/bottom shadow.
                p.setPen(QPen(QColor(n.color), 4, Qt.SolidLine, Qt.FlatCap))
                p.drawLine(QPointF(0, 0), QPointF(n.w, 0))
                p.drawLine(QPointF(0, 0), QPointF(0, n.h))
                p.setPen(QPen(QColor(n.color), 1.8))
        if not n.child and n.kind in ('activity', 'process'):
            p.drawLine(0, 12, 12, 0)
        p.setPen(QColor(n.text_color or n.color))
        band = max(26, metrics(n, n.meta_font_size).height()+8)
        p.setFont(diagram_font(n.font_size, n))
        area = rect.adjusted(8, 8, -8, -band)
        if n.kind == 'process':
            area = rect.adjusted(8, band, -8, -8)
        elif n.kind == 'store':
            area = rect.adjusted(column+6, 5, -5, -5)
        elif n.kind == 'external':
            area = rect.adjusted(8, band, -8, -6)
        lines = balanced_word_lines(n.name, p.fontMetrics(), area.width())
        p.drawText(area, Qt.AlignHCenter | (Qt.AlignTop if n.kind == 'external' else Qt.AlignVCenter), '\n'.join(lines))
        p.setFont(diagram_font(n.meta_font_size, n))
        if n.kind == 'process':
            p.drawText(QRectF(6, 4, n.w-12, band), Qt.AlignRight | Qt.AlignTop, n.number)
        elif n.kind == 'store':
            p.drawText(QRectF(0, 0, column, n.h), Qt.AlignCenter, n.number)
        elif n.kind == 'external':
            p.drawText(QRectF(5, 5, n.w-10, band), Qt.AlignLeft | Qt.AlignTop, n.number)
        elif n.kind == 'activity':
            p.drawText(rect.adjusted(5, 0, -5, -3), Qt.AlignRight | Qt.AlignBottom, n.number)
        if self.editor.model.show_costs and n.kind in ('activity', 'process'):
            cost = self.editor.model.total(n)
            if n.kind == 'process':
                cost_rect, alignment = QRectF(6, 4, n.w-35, band), Qt.AlignLeft | Qt.AlignTop
            else:
                cost_rect, alignment = rect.adjusted(5, 0, -30, -3), Qt.AlignLeft | Qt.AlignBottom
            p.drawText(cost_rect, alignment, f'{cost:,.2f}'.rstrip('0').rstrip('.') + ' ' + self.editor.model.currency)
        if selected:
            p.setPen(QPen(QColor('#000080'), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(rect.adjusted(-3, -3, 3, 3))
            p.setBrush(Qt.black)
            for x, y in ((0, 0), (n.w, 0), (0, n.h), (n.w, n.h),
                         (n.w/2, 0), (n.w/2, n.h), (0, n.h/2), (n.w, n.h/2)):
                p.drawRect(QRectF(x-3, y-3, 6, 6))

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and self.scene() and not self.resizing:
            return QPointF(max(15, min(1170-self.node.w, round(value.x()/5)*5)),
                           max(125, min(755-self.node.h, round(value.y()/5)*5)))
        if change == QGraphicsItem.ItemPositionHasChanged and self.scene():
            self.node.x, self.node.y = self.pos().x(), self.pos().y()
            self.editor.refresh_arrows()
        return super().itemChange(change, value)

    def resize_edges(self, pos):
        if not self.isSelected():
            return ''
        views = self.editor.views()
        scale = views[0].transform().m11() if views else 1
        margin = 7/max(.1, scale)
        n = self.node
        horizontal = 'l' if abs(pos.x()) <= margin else 'r' if abs(pos.x()-n.w) <= margin else ''
        vertical = 't' if abs(pos.y()) <= margin else 'b' if abs(pos.y()-n.h) <= margin else ''
        return horizontal+vertical

    def hoverMoveEvent(self, e):
        edges = self.resize_edges(e.pos())
        cursor = Qt.SizeAllCursor
        if len(edges) == 2:
            cursor = Qt.SizeFDiagCursor if edges in ('lt', 'rb') else Qt.SizeBDiagCursor
        elif edges in ('l', 'r'):
            cursor = Qt.SizeHorCursor
        elif edges:
            cursor = Qt.SizeVerCursor
        self.setCursor(cursor)
        super().hoverMoveEvent(e)

    def mousePressEvent(self, e):
        edges = self.resize_edges(e.pos())
        if e.button() == Qt.LeftButton and edges:
            self.resizing = edges
            self.resize_origin = (QPointF(e.scenePos()), self.node.x, self.node.y, self.node.w, self.node.h)
            e.accept()
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.resizing:
            press, x, y, w, h = self.resize_origin
            delta = e.scenePos()-press
            dx, dy = round(delta.x()/5)*5, round(delta.y()/5)*5
            left, top, right, bottom = x, y, x+w, y+h
            if 'l' in self.resizing:
                left = max(15, min(right-90, x+dx))
            if 'r' in self.resizing:
                right = max(left+90, min(1180, x+w+dx))
            if 't' in self.resizing:
                top = max(125, min(bottom-60, y+dy))
            if 'b' in self.resizing:
                bottom = max(top+60, min(760, y+h+dy))
            self.prepareGeometryChange()
            self.node.w, self.node.h = right-left, bottom-top
            self.setPos(left, top)
            self.node.x, self.node.y = left, top
            self.update()
            self.editor.refresh_arrows()
            e.accept()
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.resizing:
            self.resizing = False
            e.accept()
        else:
            super().mouseReleaseEvent(e)
        self.editor.committed.emit()

    def mouseDoubleClickEvent(self, e):
        self.editor.properties.emit(self.node)
        e.accept()


class LabelItem(QGraphicsTextItem):
    def __init__(self, arrow, editor):
        super().__init__(arrow.name)
        self.arrow, self.editor = arrow, editor
        self.setFont(diagram_font(arrow.font_size, arrow))
        self.setDefaultTextColor(QColor(arrow.text_color or arrow.color))
        self.document().setUseDesignMetrics(True)
        self.document().setDefaultTextOption(QTextOption(Qt.AlignLeft))
        option = self.document().defaultTextOption()
        option.setWrapMode(QTextOption.WordWrap)
        self.document().setDefaultTextOption(option)
        self.setTextWidth(arrow.label_width)
        self.document().setDocumentMargin(1)
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable)
        self.setZValue(6)
        self.setCursor(Qt.SizeAllCursor)
        self.setAcceptHoverEvents(True)
        self.resizing = False

    def minimum_width(self):
        return max([QFontMetricsF(self.font()).horizontalAdvance(w) for w in self.arrow.name.split()]+[30])+4

    def paint(self, p, option, widget=None):
        super().paint(p, option, widget)
        if self.isSelected() and not self.editor.exporting:
            p.setPen(QPen(Qt.black, .7))
            p.setBrush(Qt.NoBrush)
            p.drawRect(self.boundingRect())
            p.setBrush(Qt.white)
            r = self.boundingRect()
            p.drawRect(QRectF(r.right()-3, r.center().y()-3, 6, 6))

    def hoverMoveEvent(self, e):
        self.setCursor(Qt.SizeHorCursor if abs(e.pos().x()-self.boundingRect().right()) < 8 else Qt.SizeAllCursor)
        super().hoverMoveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and abs(e.pos().x()-self.boundingRect().right()) < 8:
            self.setSelected(True)
            self.resizing = True
            e.accept()
        else:
            super().mousePressEvent(e)
        if e.button() == Qt.LeftButton:
            self.select_arrow()

    def select_arrow(self):
        item = self.editor.arrows.get(self.arrow.id)
        if item is not None:
            item.setSelected(True)

    def mouseMoveEvent(self, e):
        if self.resizing:
            self.arrow.label_width = max(self.minimum_width(), min(1000, e.pos().x()))
            self.setTextWidth(self.arrow.label_width)
            e.accept()
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self.resizing = False
        super().mouseReleaseEvent(e)
        if e.button() == Qt.LeftButton:
            self.select_arrow()
        self.arrow.label = [self.pos().x(), self.pos().y()]
        self.arrow.label_leader = False
        self.editor.refresh_arrows()
        self.editor.committed.emit()

    def mouseDoubleClickEvent(self, e):
        self.editor.properties.emit(self.arrow)
        e.accept()


class NoteItem(QGraphicsTextItem):
    def __init__(self, note, editor):
        super().__init__(note['text'])
        self.note, self.editor = note, editor
        self.document().setUseDesignMetrics(True)
        self.setFont(diagram_font(note.get('font_size', 14), note))
        option = self.document().defaultTextOption()
        option.setWrapMode(QTextOption.WordWrap)
        self.document().setDefaultTextOption(option)
        self.setDefaultTextColor(QColor(note.get('text_color', '#000000')))
        self.setTextWidth(note.get('width', 300))
        self.setPos(note['x'], note['y'])
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable)
        self.setZValue(7)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        self.note['x'], self.note['y'] = self.pos().x(), self.pos().y()
        self.editor.committed.emit()

    def mouseDoubleClickEvent(self, e):
        self.editor.properties.emit(self.note)
        e.accept()


class Handle(QGraphicsObject):
    def __init__(self, owner, index, pos):
        super().__init__(owner)
        self.owner, self.index = owner, index
        self.setPos(pos)
        self.setZValue(10)
        self.setFlags(QGraphicsItem.ItemIsMovable)
        self.setCursor(Qt.CrossCursor)

    def boundingRect(self):
        return QRectF(-5, -5, 10, 10)

    def paint(self, p, option, widget=None):
        if self.owner.editor.exporting:
            return
        p.setBrush(Qt.white)
        p.setPen(QPen(QColor('#000080'), 1))
        p.drawRect(QRectF(-3, -3, 6, 6))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.owner.begin_drag(self.index, e.scenePos())
            e.accept()
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        self.owner.drag_to(e.scenePos(), e.modifiers())
        e.accept()

    def mouseReleaseEvent(self, e):
        self.owner.finish_drag()
        e.accept()


class ArrowItem(QGraphicsObject):
    def __init__(self, arrow, editor):
        super().__init__()
        self.arrow, self.editor = arrow, editor
        self.setFlag(QGraphicsItem.ItemIsSelectable)
        self.setAcceptHoverEvents(True)
        self.setZValue(2)
        self.label = LabelItem(arrow, editor)
        self.label.setVisible(bool(arrow.name.strip()))
        editor.addItem(self.label)
        self.handles = []
        self.drag_state = None
        self.update_route()

    def update_route(self):
        self.prepareGeometryChange()
        self.leader = None
        self.points = route(self.editor, self.arrow)
        self.path = rounded_path(self.points)
        self.label.setTextWidth(max(self.arrow.label_width, self.label.minimum_width()))
        if self.arrow.label is None:
            pairs = list(zip(self.points, self.points[1:]))
            a, b = max(pairs, key=lambda pair: (pair[1]-pair[0]).manhattanLength()) if pairs else (self.points[0], self.points[0])
            if abs(a.y()-b.y()) < 1:
                self.label.setPos(min(a.x(), b.x())+8, a.y()-self.label.boundingRect().height()-4)
            else:
                self.label.setPos(a.x()+9, (a.y()+b.y())/2-20)
        else:
            self.label.setPos(*self.arrow.label)
        if self.arrow.label_leader:
            box = self.label.sceneBoundingRect()
            center = box.center()
            candidates = []
            for start, end in zip(self.points, self.points[1:]):
                delta = end-start
                length = delta.x()**2+delta.y()**2
                t = max(0, min(1, ((center-start).x()*delta.x()+(center-start).y()*delta.y())/length)) if length else 0
                q = start+delta*t
                candidates.append(((q-center).manhattanLength(), q))
            if candidates:
                q = min(candidates, key=lambda pair: pair[0])[1]
                edge = QPointF(max(box.left(), min(box.right(), q.x())), max(box.top(), min(box.bottom(), q.y())))
                self.leader = (q, edge)
        if not self.drag_state:
            self.update_handles()
        self.update()

    def update_handles(self):
        if self.drag_state:
            return
        for h in self.handles:
            if h.scene():
                h.scene().removeItem(h)
            h.setParentItem(None)
        self.handles = []
        if self.isSelected():
            self.handles = [Handle(self, 'source', self.points[0]), Handle(self, 'target', self.points[-1])]
            self.handles += [Handle(self, i, (a+b)/2) for i, (a, b) in enumerate(zip(self.points, self.points[1:])) if (b-a).manhattanLength() > 30]

    def boundingRect(self):
        rect = self.path.boundingRect()
        if self.leader:
            rect = rect.united(QRectF(*self.leader).normalized())
        return rect.adjusted(-12, -12, 12, 12)

    def shape(self):
        from PySide6.QtGui import QPainterPathStroker
        stroker = QPainterPathStroker()
        stroker.setWidth(12)
        return stroker.createStroke(self.path)

    def paint(self, p, option, widget=None):
        a = self.arrow
        selected = self.isSelected() and not self.editor.exporting
        color = QColor(a.color)
        if selected:
            p.setPen(QPen(QColor('#00030c'), 4))
            p.setBrush(Qt.NoBrush)
            p.drawPath(self.path)
            p.setPen(QPen(Qt.white, 1))
            p.drawPath(self.path)
        p.setPen(QPen(color, .9 if selected else 1.1, Qt.DashLine if a.dashed else Qt.SolidLine))
        p.setBrush(Qt.NoBrush)
        p.drawPath(self.path)
        if self.leader:
            p.setPen(QPen(QColor(a.text_color or a.color), .6))
            p.drawLine(*self.leader)
        if len(self.points) > 1:
            tip, prev = self.points[-1], self.points[-2]
            angle = math.atan2(tip.y()-prev.y(), tip.x()-prev.x())
            v, normal = QPointF(math.cos(angle), math.sin(angle)), QPointF(-math.sin(angle), math.cos(angle))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawPolygon(QPolygonF([tip, tip-v*11+normal*3.8, tip-v*11-normal*3.8]))
        p.setPen(QPen(color, 1))
        p.setBrush(Qt.NoBrush)
        for enabled, pos in ((a.tunnel_start, self.points[0]), (a.tunnel_end, self.points[-1])):
            if enabled:
                p.drawEllipse(pos, 6, 6)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemSelectedHasChanged and hasattr(self, 'points'):
            self.setZValue(8 if value else 2)
            self.update_handles()
        return super().itemChange(change, value)

    def mouseDoubleClickEvent(self, e):
        self.editor.properties.emit(self.arrow)
        e.accept()

    def nearest_segment(self, p):
        def distance(pair):
            a, b = pair
            if abs(a.x()-b.x()) < .001:
                return abs(p.x()-a.x())+max(min(a.y(), b.y())-p.y(), p.y()-max(a.y(), b.y()), 0)
            return abs(p.y()-a.y())+max(min(a.x(), b.x())-p.x(), p.x()-max(a.x(), b.x()), 0)
        return min(range(len(self.points)-1), key=lambda i: distance(self.points[i:i+2]))

    def hoverMoveEvent(self, e):
        i = self.nearest_segment(e.scenePos())
        a, b = self.points[i:i+2]
        self.setCursor(Qt.SizeVerCursor if abs(a.y()-b.y()) < .001 else Qt.SizeHorCursor)
        super().hoverMoveEvent(e)

    def begin_drag(self, index, pos):
        self.drag_state = (copy.deepcopy(self.arrow), [QPointF(p) for p in self.points], QPointF(pos), index)

    def drag_to(self, pos, modifiers=Qt.NoModifier):
        if not self.drag_state:
            return
        original, pts, press, index = self.drag_state
        a = self.arrow
        a.source, a.target, a.via, a.label = copy.deepcopy((original.source, original.target, original.via, original.label))
        if index in ('source', 'target'):
            other = a.target if index == 'source' else a.source
            e = self.editor.endpoint_at(pos, exclude=a.id, reference=point(self.editor, other))
            setattr(a, index, e)
            self.editor.hover_connection(pos, exclude=a.id, reference=point(self.editor, other))
        else:
            p1, p2 = pts[index:index+2]
            axis = 'y' if abs(p1.y()-p2.y()) < .001 else 'x'
            old = getattr(p1, axis)()
            value = old+getattr(pos-press, axis)()
            if not modifiers & Qt.AltModifier:
                value = self.editor.snap_coordinate(axis, value, old, a.id)
                candidates = [getattr(p, axis)() for i, p in enumerate(pts) if i not in (index, index+1)]
                if candidates and min(abs(v-value) for v in candidates) <= self.editor.tolerance():
                    value = min(candidates, key=lambda v: abs(v-value))
            if move_segment(self.editor, a, pts, index, value) and a.label is not None:
                a.label[0 if axis == 'x' else 1] += value-old
        self.editor.refresh_arrows()

    def finish_drag(self):
        self.drag_state = None
        self.editor.clear_hover()
        self.editor.refresh_arrows()
        self.editor.committed.emit()

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        if e.button() == Qt.LeftButton:
            self.begin_drag(self.nearest_segment(e.scenePos()), e.scenePos())
            e.accept()

    def mouseMoveEvent(self, e):
        if self.drag_state:
            self.drag_to(e.scenePos(), e.modifiers())
            e.accept()
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.drag_state:
            self.finish_drag()
            e.accept()
        else:
            super().mouseReleaseEvent(e)


class DiagramScene(QGraphicsScene):
    committed = Signal()
    properties = Signal(object)
    tool_changed = Signal(str)

    def __init__(self, model, diagram):
        super().__init__()
        self.model, self.diagram = model, diagram
        self.tool = 'select'
        self.arrow_start = None
        self.grid = False
        self.exporting = False
        self.hover_endpoint = None
        self.pointer = None
        self.setSceneRect(-10, -10, 1220, 860)
        self.setBackgroundBrush(PAPER)
        self.nodes, self.arrows = {}, {}
        self.reload()

    def reload(self):
        self.clear()
        self.nodes, self.arrows = {}, {}
        for n in self.diagram.nodes:
            item = NodeItem(n, self)
            self.addItem(item)
            self.nodes[n.id] = item
        for a in self.diagram.arrows:
            item = ArrowItem(a, self)
            self.addItem(item)
            self.arrows[a.id] = item
        for note in self.diagram.notes:
            self.addItem(NoteItem(note, self))
        self.update()

    def refresh_arrows(self):
        for item in self.arrows.values():
            item.update_route()

    def set_tool(self, tool):
        self.tool = tool
        self.arrow_start = None
        self.clear_hover()
        self.tool_changed.emit(tool)

    def tolerance(self):
        return 7/max(.25, self.views()[0].transform().m11()) if self.views() else 7

    def snap_coordinate(self, axis, value, original=None, exclude=None):
        candidates = [original] if original is not None else []
        for item in self.arrows.values():
            if item.arrow.id != exclude:
                candidates += [getattr(p, axis)() for p in item.points]
        if not candidates:
            return value
        nearest = min(candidates, key=lambda p: abs(p-value))
        return nearest if abs(nearest-value) <= self.tolerance() else value

    def clear_hover(self):
        self.hover_endpoint = None
        self.pointer = None
        self.update()

    def endpoint_at(self, p, exclude=None, reference=None):
        def depends(arrow, id, visited=None):
            visited = (visited or set()) | {arrow.id}
            for e in (arrow.source, arrow.target):
                if e.junction == id:
                    return True
                parent = next((a for a in self.diagram.arrows if a.id == e.junction), None)
                if parent and parent.id not in visited and depends(parent, id, visited):
                    return True
            return False
        def snapped(e):
            q = point(self, e)
            axis = 'x' if e.side in ('top', 'bottom') else 'y'
            value = getattr(q, axis)()
            if reference is not None and abs(value-getattr(reference, axis)()) <= self.tolerance():
                value = getattr(reference, axis)()
            else:
                n = self.diagram.node(e.node)
                centers = ([n.x+n.w*r for r in (.25, .5, .75)] if axis == 'x' else [n.y+n.h*r for r in (.25, .5, .75)]) if n else []
                if centers and min(abs(v-value) for v in centers) <= self.tolerance():
                    value = min(centers, key=lambda v: abs(v-value))
                else:
                    value = self.snap_coordinate(axis, value, exclude=exclude)
            slide(self, e, axis, value)
            return e
        if WORK.adjusted(-6, -6, 6, 6).contains(p):
            distances = {'left': abs(p.x()-WORK.left()), 'right': abs(p.x()-WORK.right()),
                         'top': abs(p.y()-WORK.top()), 'bottom': abs(p.y()-WORK.bottom())}
            side = min(distances, key=distances.get)
            if distances[side] <= 24:
                e = Endpoint('', side, .5,
                             max(PORTS.left(), min(PORTS.right(), p.x())), max(PORTS.top(), min(PORTS.bottom(), p.y())), boundary=side)
                if side in ('left', 'right'):
                    e.x = PORTS.left() if side == 'left' else PORTS.right()
                else:
                    e.y = PORTS.top() if side == 'top' else PORTS.bottom()
                return snapped(e)
        for n in reversed(self.diagram.nodes):
            if QRectF(n.x, n.y, n.w, n.h).adjusted(-6, -6, 6, 6).contains(p):
                x, y = p.x()-n.x, p.y()-n.y
                side = min(('left', 'right', 'top', 'bottom'), key=lambda s: {'left': abs(x)/n.w, 'right': abs(n.w-x)/n.w, 'top': abs(y)/n.h, 'bottom': abs(n.h-y)/n.h}[s])
                ratio = y/n.h if side in ('left', 'right') else x/n.w
                return snapped(Endpoint(n.id, side, max(.025, min(.975, ratio))))
        for item in self.items(p):
            if isinstance(item, ArrowItem) and item.arrow.id != exclude and (not exclude or not depends(item.arrow, exclude)):
                for i, (a, b) in enumerate(zip(item.points, item.points[1:])):
                    delta = b-a
                    length2 = delta.x()**2+delta.y()**2
                    if not length2:
                        continue
                    r = max(0, min(1, ((p-a).x()*delta.x()+(p-a).y()*delta.y())/length2))
                    projection = a+delta*r
                    if (p-projection).manhattanLength() < 9:
                        return Endpoint('', 'right', r, projection.x(), projection.y(), item.arrow.id, i)
        e = Endpoint('', 'right', .5, p.x(), p.y())
        if reference is not None:
            if abs(p.x()-reference.x()) <= self.tolerance():
                e.x, e.side = reference.x(), 'top'
            if abs(p.y()-reference.y()) <= self.tolerance():
                e.y = reference.y()
        return e

    def hover_connection(self, p, exclude=None, reference=None):
        self.pointer = p
        self.hover_endpoint = self.endpoint_at(p, exclude, reference)
        self.update()

    def mouseMoveEvent(self, e):
        if self.tool == 'arrow':
            self.hover_connection(e.scenePos(), reference=point(self, self.arrow_start) if self.arrow_start else None)
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.tool != 'select':
            p = e.scenePos()
            if not (WORK.adjusted(-5, -5, 5, 5) if self.tool == 'arrow' else PORTS).contains(p):
                return
            if self.tool == 'arrow':
                endpoint = self.endpoint_at(p, reference=point(self, self.arrow_start) if self.arrow_start else None)
                if self.arrow_start is None:
                    self.arrow_start = endpoint
                    self.tool_changed.emit('arrow_end')
                else:
                    if (point(self, endpoint)-point(self, self.arrow_start)).manhattanLength() < 2:
                        e.accept()
                        return
                    a = Arrow(uid(), 'Arrow', self.arrow_start, endpoint)
                    self.diagram.arrows.append(a)
                    self.arrow_start = None
                    self.clear_hover()
                    self.reload()
                    self.committed.emit()
                    self.tool_changed.emit('arrow')
                self.update()
            elif self.tool == 'text':
                from PySide6.QtWidgets import QInputDialog
                text, ok = QInputDialog.getMultiLineText(None, 'Text', 'Текст примечания:')
                if ok and text:
                    self.diagram.notes.append({'text': text, 'x': p.x(), 'y': p.y()})
                    self.reload()
                    self.committed.emit()
            else:
                n = Node(uid(), {'activity': 'Activity', 'process': 'Process', 'external': 'External Reference', 'store': 'Data Store'}[self.tool], p.x(), p.y(),
                         kind=self.tool, number=next_number(self.diagram, self.tool))
                if self.tool == 'external':
                    n.w, n.h = 180, 95
                elif self.tool == 'store':
                    n.w, n.h = 205, 65
                n.x, n.y = min(n.x, 1175-n.w), min(n.y, 750-n.h)
                self.diagram.nodes.append(n)
                self.reload()
                self.committed.emit()
            e.accept()
            return
        super().mousePressEvent(e)

    def drawForeground(self, p, rect):
        if self.exporting or not self.hover_endpoint:
            return
        e = self.hover_endpoint
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#00030c'))
        n = self.diagram.node(e.node)
        if n:
            a, b = {'left': (QPointF(n.x, n.y), QPointF(n.x, n.y+n.h)),
                    'right': (QPointF(n.x+n.w, n.y), QPointF(n.x+n.w, n.y+n.h)),
                    'top': (QPointF(n.x, n.y), QPointF(n.x+n.w, n.y)),
                    'bottom': (QPointF(n.x, n.y+n.h), QPointF(n.x+n.w, n.y+n.h))}[e.side]
            p.drawPolygon(QPolygonF([a, b, QPointF(n.x+n.w/2, n.y+n.h/2)]))
        elif e.boundary:
            bands = {'left': QRectF(0, 100, 20, 670), 'right': QRectF(1180, 100, 20, 670),
                     'top': QRectF(0, 100, 1200, 20), 'bottom': QRectF(0, 750, 1200, 20)}
            p.drawRect(bands[e.boundary])
        if self.arrow_start:
            preview = Arrow('_preview', '', self.arrow_start, e)
            p.setPen(QPen(QColor('#555555'), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawPath(rounded_path(route(self, preview)))
        q = point(self, e)
        p.setPen(QPen(Qt.black, .8))
        p.setBrush(Qt.white)
        p.drawRect(QRectF(q.x()-3, q.y()-3, 6, 6))

    def drawBackground(self, p, rect):
        super().drawBackground(p, rect)
        p.fillRect(QRectF(0, 0, 1200, 840), PAPER)
        p.setPen(QPen(Qt.black, .85))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(0, 0, 1200, 840))
        p.drawLine(0, 100, 1200, 100)
        p.drawLine(0, 770, 1200, 770)
        for x in (105, 600, 1025):
            p.drawLine(x, 0, x, 100)
        for x in (805,):
            p.drawLine(x, 0, x, 100)
        for y in (25, 50, 75):
            p.drawLine(600, y, 1025, y)
        for x in (225, 900):
            p.drawLine(x, 770, x, 840)
        p.setFont(diagram_font(self.diagram.font_size, self.diagram))
        def text(x, y, w, h, value, align=Qt.AlignLeft | Qt.AlignTop):
            p.save()
            p.setPen(QColor(self.diagram.text_color))
            size = self.diagram.font_size
            while size > 7:
                p.setFont(diagram_font(size, self.diagram))
                fm = p.fontMetrics()
                lines = word_lines(value, fm, w) if align & Qt.TextWordWrap else [value]
                if len(lines)*fm.height() <= h and (align & Qt.TextWordWrap or fm.horizontalAdvance(value) <= w):
                    break
                size -= 1
            p.setFont(diagram_font(size, self.diagram))
            if not align & Qt.TextWordWrap:
                value = p.fontMetrics().elidedText(value, Qt.ElideRight, int(w))
            else:
                value = '\n'.join(word_lines(value, p.fontMetrics(), w))
                align = align & ~Qt.TextWordWrap
            p.setClipRect(QRectF(x, y, w, h))
            p.drawText(QRectF(x, y, w, h), align, value)
            p.restore()
        text(5, 4, 100, 50, 'USED AT:')
        text(110, 4, 325, 30, 'AUTHOR:  '+self.model.author)
        text(110, 28, 325, 30, 'PROJECT:  '+self.model.name)
        text(440, 4, 158, 30, 'DATE: '+self.model.created)
        text(440, 28, 158, 30, 'REV:   '+self.model.revision)
        text(110, 78, 480, 22, 'NOTES:  1  2  3  4  5  6  7  8  9  10')
        for i, status in enumerate(('WORKING', 'DRAFT', 'RECOMMENDED', 'PUBLICATION')):
            text(630, i*25+2, 175, 24, status)
            if status == self.model.status:
                p.fillRect(QRectF(601, i*25+1, 23, 23), Qt.black)
        text(810, 2, 125, 23, 'READER')
        text(950, 2, 70, 23, 'DATE')
        text(1030, 4, 160, 25, 'CONTEXT:')
        if self.diagram.parent:
            for i in range(3):
                p.setBrush(Qt.black if i == 0 else Qt.NoBrush)
                p.drawRect(QRectF(1047+i*35, 38+i*15, 28, 10))
            p.setBrush(Qt.NoBrush)
            text(1030, 78, 150, 22, self.diagram.parent)
        else:
            text(1030, 36, 160, 40, 'TOP', Qt.AlignCenter)
        text(5, 774, 210, 26, 'NODE:')
        text(5, 806, 210, 30, self.diagram.id, Qt.AlignCenter)
        text(230, 774, 70, 24, 'TITLE:')
        text(300, 774, 590, 60, self.diagram.title, Qt.AlignCenter | Qt.TextWordWrap)
        text(905, 774, 290, 30, 'NUMBER:')
        p.drawRect(QRectF(1115, 818, 85, 22))
        if self.grid and not self.exporting:
            p.setPen(QPen(QColor('#d2cfc4'), .6))
            for x in range(20, 1190, 20):
                for y in range(120, 765, 20):
                    p.drawPoint(x, y)


class DiagramView(QGraphicsView):
    zoom_changed = Signal(int)

    def __init__(self, scene):
        super().__init__(scene)
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setMouseTracking(True)

    def leaveEvent(self, e):
        self.scene().clear_hover()
        super().leaveEvent(e)

    def zoom(self, percent):
        self.resetTransform()
        self.scale(percent/100, percent/100)
        self.zoom_changed.emit(round(percent))

    def fit(self):
        self.fitInView(QRectF(-10, -10, 1220, 860), Qt.KeepAspectRatio)
        self.zoom_changed.emit(round(self.transform().m11()*100))

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.zoom(max(25, min(300, self.transform().m11()*100*(1.12 if e.angleDelta().y() > 0 else 1/1.12))))
            e.accept()
        else:
            super().wheelEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.scene().set_tool('select')
            self.scene().clearSelection()
        else:
            super().keyPressEvent(e)
