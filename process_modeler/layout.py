"""Deterministic, text-aware layout for imported and explicitly arranged pages.

No QApplication is created here: batch import can use conservative font metrics.
Callers edit a copy and commit only after the complete layout succeeds.
"""
import math
import heapq
from types import SimpleNamespace
from PySide6.QtCore import QRectF, QPointF
from .geometry import PORTS, route, point, DIRECTIONS, boundary_side, simplify
from .typography import metrics, longest_word, text_height

AREA = QRectF(24, 124, 1152, 622)
NODES = QRectF(90, 180, 1020, 510)


class LayoutError(ValueError):
    """The valid graph cannot be packed readably onto this fixed-size page."""


def fail(d):
    raise LayoutError(f'Диаграмма {d.id}: текст и блоки не помещаются на листе. '
                     'Уменьшите шрифт или разделите схему на уровни декомпозиции.')


def node_size(n, width, model=None):
    metric, meta = metrics(n), metrics(n, n.meta_font_size)
    column = max(14, meta.horizontalAdvance(n.number)+6) if n.kind == 'store' else 0
    padding = column+18 if column else 20
    minimum = longest_word(n.name, metric)+padding
    if model is not None and n.kind in ('activity', 'process') and model.show_costs:
        cost = f'{model.total(n):,.2f}'.rstrip('0').rstrip('.')+' '+model.currency
        minimum = max(minimum, meta.horizontalAdvance(cost)+meta.horizontalAdvance(n.number)+28)
    width = max(width, minimum, 90)
    band = max(26, meta.height()+8) if n.kind != 'store' else 0
    height = text_height(n.name, n, width-padding, balanced=True)+band+18
    return width, max(65, height)


def clear(rect, obstacles, gap=5):
    return all(not rect.adjusted(-gap, -gap, gap, gap).intersects(r) for r in obstacles)


def distance(p, a, b):
    delta = b-a
    length = delta.x()**2+delta.y()**2
    t = max(0, min(1, ((p-a).x()*delta.x()+(p-a).y()*delta.y())/length)) if length else 0
    return (p-(a+delta*t)).manhattanLength()


def segment_hits(a, b, rect):
    # Touching an edge is allowed; crossing the interior is not.
    r = rect.adjusted(.1, .1, -.1, -.1)
    if abs(a.x()-b.x()) < .01:
        return r.left() < a.x() < r.right() and max(a.y(), b.y()) > r.top() and min(a.y(), b.y()) < r.bottom()
    return r.top() < a.y() < r.bottom() and max(a.x(), b.x()) > r.left() and min(a.x(), b.x()) < r.right()


def avoid_blocks(scene, arrow):
    """Route through a rectilinear visibility grid, retaining endpoint normals."""
    pts = route(scene, arrow)
    others = [QRectF(n.x, n.y, n.w, n.h) for n in scene.diagram.nodes
              if n.id not in (arrow.source.node, arrow.target.node)]
    if not any(segment_hits(a, b, r) for a, b in zip(pts, pts[1:]) for r in others):
        return
    blocks = [QRectF(n.x, n.y, n.w, n.h) for n in scene.diagram.nodes]
    def stub(e, p, other):
        if e.node:
            return p+DIRECTIONS[e.side]*18
        if boundary_side(e):
            return p-DIRECTIONS[boundary_side(e)]*18
        return p
    start, finish = stub(arrow.source, pts[0], pts[-1]), stub(arrow.target, pts[-1], pts[0])
    xs = sorted({20., 1180., start.x(), finish.x(), *[v for r in blocks for v in (r.left()-12, r.right()+12) if 20 <= v <= 1180]})
    ys = sorted({120., 750., start.y(), finish.y(), *[v for r in blocks for v in (r.top()-12, r.bottom()+12) if 120 <= v <= 750]})
    source, target = (xs.index(start.x()), ys.index(start.y())), (xs.index(finish.x()), ys.index(finish.y()))
    queue, best, previous = [(0., source[0], source[1], -1)], {(source[0], source[1], -1): 0}, {}
    goal = None
    while queue:
        cost, x, y, direction = heapq.heappop(queue)
        state = (x, y, direction)
        if cost != best[state]:
            continue
        if (x, y) == target:
            goal = state
            break
        a = QPointF(xs[x], ys[y])
        for nx, ny, nd in ((x-1, y, 0), (x+1, y, 0), (x, y-1, 1), (x, y+1, 1)):
            if not (0 <= nx < len(xs) and 0 <= ny < len(ys)):
                continue
            b = QPointF(xs[nx], ys[ny])
            if any(segment_hits(a, b, r) for r in blocks):
                continue
            nc = cost+(b-a).manhattanLength()+(24 if direction not in (-1, nd) else 0)
            key = (nx, ny, nd)
            if nc < best.get(key, float('inf')):
                best[key], previous[key] = nc, state
                heapq.heappush(queue, (nc, nx, ny, nd))
    if goal is None:
        fail(scene.diagram)
    result = []
    while goal:
        result.append(QPointF(xs[goal[0]], ys[goal[1]]))
        goal = previous.get(goal)
    result = simplify([pts[0], *reversed(result), pts[-1]])
    arrow.via = [[p.x(), p.y()] for p in result[1:-1]]


def arrange(d, force=False, model=None):
    old = [(n.x, n.y, n.w, n.h) for n in d.nodes]
    for n in d.nodes:
        n.w, needed = node_size(n, min(n.w, 760), model)
        n.h = max(min(n.h, 380), needed)
    rectangles = [QRectF(n.x, n.y, n.w, n.h) for n in d.nodes]
    repack = force or any(not AREA.contains(r) or not clear(r, rectangles[:i], 18)
                          for i, r in enumerate(rectangles))
    if repack and d.nodes:
        options = []
        count = len(d.nodes)
        for cols in range(1, min(6, count)+1):
            rows = math.ceil(count/cols)
            cw = (NODES.width()-(cols-1)*60)/cols
            ch = (NODES.height()-(rows-1)*70)/rows
            sizes = [node_size(n, min(n.w, cw), model) for n in d.nodes]
            if all(w <= cw and h <= ch for w, h in sizes):
                # Prefer compact, near-square cells and shorter text blocks.
                score = sum(h for w, h in sizes)+abs(cw/max(ch, 1)-1.9)*30
                options.append((score, cols, rows, cw, ch, sizes))
        if not options:
            fail(d)
        _, cols, rows, cw, ch, sizes = min(options)
        for i, (n, (w, h)) in enumerate(zip(d.nodes, sizes)):
            n.w, n.h = w, min(ch, max(h, min(n.h, ch)))
            n.x = NODES.x()+(i%cols)*(cw+60)+(cw-n.w)/2
            n.y = NODES.y()+(i//cols)*(ch+70)+(ch-n.h)/2
    moved = old != [(n.x, n.y, n.w, n.h) for n in d.nodes]
    obstacles = [QRectF(n.x, n.y, n.w, n.h) for n in d.nodes]
    for note in d.notes:
        w = max(min(note.get('width', 300), 550), longest_word(note['text'], metrics(note))+10)
        h = text_height(note['text'], note, w-8)+10
        r = QRectF(note['x'], note['y'], w, h)
        if not AREA.contains(r) or not clear(r, obstacles):
            candidates = [QRectF(x, y, w, h) for y in range(124, 740, 12) for x in range(24, 1160, 16)]
            r = next((r for r in candidates if AREA.contains(r) and clear(r, obstacles)), None)
            if r is None:
                fail(d)
        note.update(x=r.x(), y=r.y(), width=w)
        obstacles.append(r)
    # Separate default ports shared by multiple flows, preserving deliberate ports.
    groups = {}
    for a in d.arrows:
        for e in (a.source, a.target):
            if e.node:
                groups.setdefault((e.node, e.side), []).append(e)
            elif not e.junction:
                e.x = max(20, min(1180, e.x))
                e.y = max(120, min(750, e.y))
        if moved or force:
            a.via, a.label = [], None
        else:
            a.via = [[max(20, min(1180, x)), max(120, min(750, y))] for x, y in a.via]
    for ends in groups.values():
        if len(ends) > 1 and max(e.ratio for e in ends)-min(e.ratio for e in ends) < .05:
            for i, e in enumerate(ends):
                e.ratio = (i+1)/(len(ends)+1)
    scene = SimpleNamespace(diagram=d)
    junctions = {id(e): point(scene, e) for a in d.arrows for e in (a.source, a.target) if e.junction}
    pending = list(d.arrows)
    done = set()
    while pending:
        a = next(a for a in pending if all(not e.junction or e.junction in done for e in (a.source, a.target)))
        for e in (a.source, a.target):
            if not e.junction:
                continue
            parent = next(other for other in d.arrows if other.id == e.junction)
            parent_path = route(scene, parent)
            p = junctions[id(e)]
            candidates = []
            for i, (s, t) in enumerate(zip(parent_path, parent_path[1:])):
                delta = t-s
                length = delta.x()**2+delta.y()**2
                ratio = max(0, min(1, ((p-s).x()*delta.x()+(p-s).y()*delta.y())/length)) if length else 0
                candidates.append(((p-(s+delta*ratio)).manhattanLength(), i, ratio))
            _, e.segment, e.ratio = min(candidates)
        avoid_blocks(scene, a)
        pending.remove(a)
        done.add(a.id)
    paths = {a.id: route(scene, a) for a in d.arrows}
    segments = [QRectF(a, b).normalized().adjusted(-2, -2, 2, 2)
                for pts in paths.values() for a, b in zip(pts, pts[1:])]
    # Largest labels first: reserve scarce spaces before placing short captions.
    occupied = list(obstacles)
    for a in sorted(d.arrows, key=lambda a: -len(a.name)*a.font_size):
        if not a.name.strip():
            continue
        metric = metrics(a)
        minimum = max(40, longest_word(a.name, metric)+5)
        widths = sorted(set(max(minimum, min(420, w)) for w in
                            (a.label_width, 150, 210, 290, metric.horizontalAdvance(a.name)+5)))
        pts = paths[a.id]
        choices = []
        for w in widths:
            h = text_height(a.name, a, w-2)+5
            coords = []
            if a.label is not None:
                coords.append(tuple(a.label))
            for start, end in zip(pts, pts[1:]):
                for t in (.5, .2, .8):
                    p = start+(end-start)*t
                    if abs(start.y()-end.y()) < .1:
                        coords.extend([(p.x()-w/2, p.y()-h-5), (p.x()-w/2, p.y()+5)])
                    else:
                        coords.extend([(p.x()+8, p.y()-h/2), (p.x()-w-8, p.y()-h/2)])
            # Free-space fallback for dense pages; a leader keeps the flow identifiable.
            coords.extend((x, y) for y in range(124, 740, 22) for x in range(24, 1160, 28))
            for x, y in coords:
                r = QRectF(x, y, w, h)
                if not AREA.contains(r) or not clear(r, occupied, 4):
                    continue
                dist = min(distance(r.center(), s, t) for s, t in zip(pts, pts[1:]))
                crossings = sum(r.intersects(s) for s in segments)
                manual = a.label is not None and abs(x-a.label[0])+abs(y-a.label[1]) < 1
                score = dist+crossings*100+h*.22+(0 if manual else 12)
                choices.append((score, x, y, w, h, dist))
        if not choices:
            fail(d)
        _, x, y, w, h, dist = min(choices)
        a.label, a.label_width, a.label_leader = [x, y], w, dist > max(w, h)*.6+20
        occupied.append(QRectF(x, y, w, h))


def layout_model(model, diagram_ids=None, force=False):
    for d in model.diagrams:
        if diagram_ids is None or d.id in diagram_ids:
            arrange(d, force, model)
    model.validate()
    return model
