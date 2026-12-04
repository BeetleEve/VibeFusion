"""Orthogonal routes and sliding ports, independent of graphics event ownership."""
from copy import deepcopy
from PySide6.QtCore import QPointF, QRectF
from .model import Endpoint

DIRECTIONS = {'left': QPointF(-1, 0), 'right': QPointF(1, 0), 'top': QPointF(0, -1), 'bottom': QPointF(0, 1)}
WORK = QRectF(0, 100, 1200, 670)
PORTS = QRectF(20, 120, 1160, 630)


def boundary_side(e):
    if e.node or e.junction:
        return ''
    if e.boundary:
        return e.boundary
    # Read v1 models: the old examples used 25/125/1170/745 as boundary ports.
    if e.side in ('left', 'right') and abs(e.x-(20 if e.side == 'left' else 1180)) <= 12:
        return e.side
    if e.side in ('top', 'bottom') and abs(e.y-(120 if e.side == 'top' else 750)) <= 12:
        return e.side
    return ''


def point(scene, e, visited=()):
    if e.junction:
        parent = next((a for a in scene.diagram.arrows if a.id == e.junction), None)
        if parent and parent.id not in visited:
            pts = route(scene, parent, visited)
            i = min(e.segment, len(pts)-2)
            return pts[i]+(pts[i+1]-pts[i])*e.ratio
    n = scene.diagram.node(e.node)
    if n:
        return {'left': QPointF(n.x, n.y+n.h*e.ratio), 'right': QPointF(n.x+n.w, n.y+n.h*e.ratio),
                'top': QPointF(n.x+n.w*e.ratio, n.y), 'bottom': QPointF(n.x+n.w*e.ratio, n.y+n.h)}[e.side]
    side = boundary_side(e)
    return QPointF(20 if side == 'left' else 1180 if side == 'right' else e.x,
                   120 if side == 'top' else 750 if side == 'bottom' else e.y)


def simplify(points):
    result = []
    for p in points:
        p = QPointF(p)
        if result and (result[-1]-p).manhattanLength() < .001:
            continue
        while len(result) > 1:
            a, b = result[-2:]
            # Remove collinear bends, including a short backtrack left by a segment drag.
            if abs(a.x()-b.x()) < .001 and abs(b.x()-p.x()) < .001 or abs(a.y()-b.y()) < .001 and abs(b.y()-p.y()) < .001:
                result.pop()
            else:
                break
        result.append(p)
    if len(result) == 1:
        result.append(QPointF(result[0]))
    return result


def can_slide(scene, e, axis, value):
    if e.junction:
        return False
    n = scene.diagram.node(e.node)
    if n:
        if axis == 'x':
            return e.side in ('top', 'bottom') and n.x+5 <= value <= n.x+n.w-5
        return e.side in ('left', 'right') and n.y+5 <= value <= n.y+n.h-5
    side = boundary_side(e)
    return not side or (axis == 'x' and side in ('top', 'bottom') or axis == 'y' and side in ('left', 'right'))


def slide(scene, e, axis, value):
    if not can_slide(scene, e, axis, value):
        return False
    n = scene.diagram.node(e.node)
    if n:
        e.ratio = (value-n.x)/n.w if axis == 'x' else (value-n.y)/n.h
    else:
        setattr(e, axis, value)
    return True


def route(scene, arrow, visited=()):
    visited = visited+(arrow.id,)
    a, b = point(scene, arrow.source, visited), point(scene, arrow.target, visited)
    # Correct tiny port misalignments without creating 1–3 px elbows. Sliding is
    # constrained to the actual side, so a connection never leaves its box.
    sa, sb = arrow.source.side, arrow.target.side
    for axis, sides in [('x', ('top', 'bottom')), ('y', ('left', 'right'))]:
        av, bv = getattr(a, axis)(), getattr(b, axis)()
        if arrow.via and any(abs(p[0 if axis == 'x' else 1]-av) > 6 for p in arrow.via):
            continue
        if sa in sides and sb in sides and abs(av-bv) <= 6:
            if not arrow.source.node and can_slide(scene, arrow.source, axis, bv):
                getattr(a, 'set'+axis.upper())(bv)
            elif can_slide(scene, arrow.target, axis, av):
                getattr(b, 'set'+axis.upper())(av)
    def direction(e, delta):
        if e.node:
            return DIRECTIONS[e.side]
        if boundary_side(e):
            return -DIRECTIONS[boundary_side(e)]
        if abs(delta.x()) >= abs(delta.y()):
            return QPointF(1 if delta.x() >= 0 else -1, 0)
        return QPointF(0, 1 if delta.y() >= 0 else -1)
    av, bv = direction(arrow.source, b-a), direction(arrow.target, a-b)
    if arrow.via:
        raw = [a]+[QPointF(*p) for p in arrow.via]+[b]
        # A rounded integer bend next to a fractional box port must not leave
        # a final horizontal hairline on a vertical connection (or vice versa).
        for reverse in (False, True):
            ordered = list(reversed(raw)) if reverse else raw
            endpoint = ordered[0]
            neighbor = ordered[1]
            axis = 'x' if abs(endpoint.x()-neighbor.x()) <= 6 else 'y' if abs(endpoint.y()-neighbor.y()) <= 6 else None
            if axis:
                old, value = getattr(neighbor, axis)(), getattr(endpoint, axis)()
                for p in ordered[1:-1]:
                    if abs(getattr(p, axis)()-old) > .001:
                        break
                    getattr(p, 'set'+axis.upper())(value)
        pts = [a]
        vertical = bool(av.y())
        for index, nxt in enumerate(raw[1:]):
            prev = pts[-1]
            if abs(prev.x()-nxt.x()) > .001 and abs(prev.y()-nxt.y()) > .001:
                if index == len(raw)-2:
                    # Preserve the arrival normal of a connected side.
                    pts.append(QPointF(nxt.x(), prev.y()) if bv.y() else QPointF(prev.x(), nxt.y()))
                else:
                    pts.append(QPointF(prev.x(), nxt.y()) if vertical else QPointF(nxt.x(), prev.y()))
            pts.append(nxt)
            if len(pts) > 1:
                vertical = abs(pts[-1].x()-pts[-2].x()) > .001
        return simplify(pts)
    delta = b-a
    if abs(delta.x()) < .001 and av.y()*delta.y() >= 0 and bv.y()*delta.y() <= 0 or abs(delta.y()) < .001 and av.x()*delta.x() >= 0 and bv.x()*delta.x() <= 0:
        return [a, b]
    aa, bb = a+av*22, b+bv*22
    pts = [a, aa]
    if av.x() and bv.x():
        mid = (aa.x()+bb.x())/2
        if av.x() == bv.x():
            mid = max(aa.x(), bb.x())+30 if av.x() > 0 else min(aa.x(), bb.x())-30
        pts += [QPointF(mid, aa.y()), QPointF(mid, bb.y())]
    elif av.y() and bv.y():
        mid = (aa.y()+bb.y())/2
        if av.y() == bv.y():
            mid = max(aa.y(), bb.y())+30 if av.y() > 0 else min(aa.y(), bb.y())-30
        pts += [QPointF(aa.x(), mid), QPointF(bb.x(), mid)]
    else:
        pts.append(QPointF(bb.x(), aa.y()) if av.x() else QPointF(aa.x(), bb.y()))
    return simplify(pts+[bb, b])


def move_segment(scene, arrow, points, index, value):
    """Move a segment normally; attached endpoints slide along their own sides."""
    pts = [QPointF(p) for p in points]
    a, b = pts[index:index+2]
    axis = 'y' if abs(a.y()-b.y()) < .001 else 'x'
    ends = []
    if index == 0:
        ends.append(arrow.source)
    if index+1 == len(pts)-1:
        ends.append(arrow.target)
    for e in ends:
        n = scene.diagram.node(e.node)
        if n:
            lo, hi = (n.x+5, n.x+n.w-5) if axis == 'x' else (n.y+5, n.y+n.h-5)
            value = max(lo, min(hi, value))
        if not can_slide(scene, e, axis, value):
            return False
    for e in ends:
        slide(scene, e, axis, value)
    for i in (index, index+1):
        getattr(pts[i], 'set'+axis.upper())(value)
    pts = simplify(pts)
    arrow.via = [[p.x(), p.y()] for p in pts[1:-1]]
    return True
