from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date
import json
import math
from pathlib import Path
from uuid import uuid4


def uid():
    return uuid4().hex[:12]


@dataclass
class Node:
    id: str
    name: str = 'Activity'
    x: float = 300
    y: float = 250
    w: float = 210
    h: float = 115
    kind: str = 'activity'
    number: str = '1'
    cost: float = 0
    frequency: float = 1
    duration: float = 0
    definition: str = ''
    author: str = ''
    fill: str = '#fffbee'
    color: str = '#000000'
    font_size: int = 14
    child: str = ''
    font_family: str = 'Arial'
    font_bold: bool = False
    font_italic: bool = False
    text_color: str = ''
    meta_font_size: int = 14


@dataclass
class Endpoint:
    node: str = ''
    side: str = 'right'
    ratio: float = .5
    x: float = 50
    y: float = 300
    junction: str = ''
    segment: int = 0
    boundary: str = ''


@dataclass
class Arrow:
    id: str
    name: str
    source: Endpoint
    target: Endpoint
    via: list = field(default_factory=list)
    label: list | None = None
    definition: str = ''
    color: str = '#000000'
    dashed: bool = False
    tunnel_start: bool = False
    tunnel_end: bool = False
    label_width: float = 190
    font_size: int = 14
    font_family: str = 'Arial'
    font_bold: bool = False
    font_italic: bool = False
    text_color: str = ''
    label_leader: bool = False


@dataclass
class Diagram:
    id: str
    title: str
    notation: str = 'IDEF0'
    parent: str = ''
    nodes: list[Node] = field(default_factory=list)
    arrows: list[Arrow] = field(default_factory=list)
    notes: list = field(default_factory=list)
    font_size: int = 14
    font_family: str = 'Arial'
    font_bold: bool = False
    font_italic: bool = False
    text_color: str = '#000000'

    def node(self, id):
        return next((n for n in self.nodes if n.id == id), None)


def next_number(diagram, kind):
    numbers = [int(n.number) for n in diagram.nodes if n.kind == kind and n.number.isdigit()]
    return str(max(numbers, default=0)+1)


TEXT_FIELDS = ('font_family', 'font_size', 'font_bold', 'font_italic', 'text_color')


def text_style(obj):
    get = obj.get if isinstance(obj, dict) else lambda k, default=None: getattr(obj, k, default)
    return {'font_family': get('font_family', 'Arial'), 'font_size': get('font_size', 14),
            'font_bold': get('font_bold', False), 'font_italic': get('font_italic', False),
            'text_color': get('text_color') or get('color', '#000000')}


def validate_text_style(obj):
    style = text_style(obj)
    if not isinstance(style['font_family'], str) or not style['font_family'].strip() or len(style['font_family']) > 200:
        raise ValueError('Неверная гарнитура текста.')
    if not isinstance(style['font_size'], int) or not 7 <= style['font_size'] <= 48:
        raise ValueError('Размер шрифта должен быть от 7 до 48.')
    if any(not isinstance(style[k], bool) for k in ('font_bold', 'font_italic')) or not isinstance(style['text_color'], str):
        raise ValueError('Неверное оформление текста.')


@dataclass
class Model:
    name: str = 'Untitled'
    author: str = ''
    currency: str = '?'
    created: str = field(default_factory=lambda: date.today().strftime('%d.%m.%Y'))
    revision: str = field(default_factory=lambda: date.today().strftime('%d.%m.%Y'))
    status: str = 'WORKING'
    diagrams: list[Diagram] = field(default_factory=list)
    show_costs: bool = True

    def diagram(self, id):
        return next((d for d in self.diagrams if d.id == id), None)

    def dumps(self):
        return json.dumps({'format': 'process-modeler', 'version': 1, 'rendering': 2, **asdict(self)}, ensure_ascii=False, indent=2)

    def apply_text_style(self, style, scope, diagram_id, obj=None):
        validate_text_style(style)
        diagrams = self.diagrams if scope == 'model' else [self.diagram(diagram_id)]
        if scope not in ('element', 'page', 'model') or any(d is None for d in diagrams):
            raise ValueError('Неверная область применения текста.')
        for d in diagrams:
            targets = [obj] if scope == 'element' else [d, *d.nodes, *d.arrows, *d.notes]
            for target in targets:
                if target is None:
                    raise ValueError('Выберите элемент текста.')
                for key in TEXT_FIELDS:
                    if isinstance(target, dict):
                        target[key] = style[key]
                    else:
                        setattr(target, key, style[key])
                if isinstance(target, Node):
                    target.meta_font_size = style['font_size']
        return {d.id for d in diagrams}

    def rename_arrows(self, old, new):
        # Explicit line breaks are a formatting choice, not a different flow name.
        key = ' '.join(old.split())
        changed = set()
        for d in self.diagrams:
            for a in d.arrows:
                if ' '.join(a.name.split()) == key:
                    a.name = new
                    changed.add(d.id)
        return changed

    def accept_edits(self, candidate):
        """Commit a checked property transaction while retaining item identities."""
        import copy
        for d in self.diagrams:
            updated = candidate.diagram(d.id)
            for n in d.nodes:
                n.__dict__.update(copy.deepcopy(updated.node(n.id).__dict__))
            for a in d.arrows:
                other = next(item for item in updated.arrows if item.id == a.id)
                a.__dict__.update(copy.deepcopy(other.__dict__))
            for key, value in updated.__dict__.items():
                if key not in ('nodes', 'arrows'):
                    setattr(d, key, copy.deepcopy(value))

    @classmethod
    def loads(cls, text):
        try:
            return cls._loads(text)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError, RecursionError) as e:
            raise ValueError(f'Некорректная модель: {e}') from e

    @classmethod
    def _loads(cls, text):
        data = json.loads(text)
        if not isinstance(data, dict) or data.pop('format', '') != 'process-modeler' or data.pop('version', 0) != 1:
            raise ValueError('Ожидается модель Process Modeler версии 1 (.pmjson).')
        rendering = data.pop('rendering', 1)
        diagrams = []
        for raw in data.pop('diagrams'):
            nodes = [Node(**n) for n in raw.pop('nodes')]
            arrows = []
            for a in raw.pop('arrows'):
                a['source'], a['target'] = Endpoint(**a['source']), Endpoint(**a['target'])
                arrows.append(Arrow(**a))
            diagrams.append(Diagram(**raw, nodes=nodes, arrows=arrows))
        result = cls(**data, diagrams=diagrams)
        if rendering < 2:
            for d in result.diagrams:
                for n in d.nodes:
                    if n.font_size in (15, 17):
                        n.font_size = 20 if not d.parent and len(d.nodes) == 1 else 14
        result.validate()
        return result

    def validate(self):
        if not all(isinstance(s, str) for s in (self.name, self.author, self.currency, self.created, self.revision, self.status)):
            raise ValueError('Поля модели должны быть текстовыми.')
        if not self.diagrams:
            raise ValueError('Модель должна содержать диаграмму.')
        ids = [d.id for d in self.diagrams]
        if len(set(ids)) != len(ids):
            raise ValueError('Повтор идентификатора диаграммы.')
        for d in self.diagrams:
            validate_text_style(d)
            if not all(isinstance(s, str) for s in (d.id, d.title, d.notation, d.parent)):
                raise ValueError('Неверные поля диаграммы.')
            if not isinstance(d.notes, list):
                raise ValueError('Неверный список примечаний.')
            for note in d.notes:
                validate_text_style(note)
                if not isinstance(note, dict) or not isinstance(note.get('text'), str) or not all(isinstance(note.get(k), (int, float)) and math.isfinite(note[k]) for k in ('x', 'y')):
                    raise ValueError('Неверное примечание.')
                if 'width' in note and (not isinstance(note['width'], (int, float)) or not math.isfinite(note['width']) or not 30 <= note['width'] <= 2000):
                    raise ValueError('Неверная ширина примечания.')
            if d.notation not in ('IDEF0', 'DFD'):
                raise ValueError('Поддерживаются только IDEF0 и DFD.')
            if d.parent and d.parent not in ids:
                raise ValueError('Родительская диаграмма не найдена.')
            seen, current = set(), d
            while current:
                if current.id in seen:
                    raise ValueError('Циклическая декомпозиция.')
                seen.add(current.id)
                current = self.diagram(current.parent)
            node_ids = {n.id for n in d.nodes}
            if len(node_ids) != len(d.nodes) or len({a.id for a in d.arrows}) != len(d.arrows):
                raise ValueError('Повтор идентификатора элемента.')
            for n in d.nodes:
                validate_text_style(n)
                if not isinstance(n.meta_font_size, int) or not 7 <= n.meta_font_size <= 48:
                    raise ValueError('Неверный размер номера и стоимости.')
                if not all(isinstance(s, str) for s in (n.id, n.name, n.kind, n.number, n.definition, n.author, n.fill, n.color, n.child)) or not isinstance(n.font_size, int) or not 7 <= n.font_size <= 48:
                    raise ValueError('Неверные свойства блока.')
                if n.kind not in ('activity', 'process', 'external', 'store') or n.child and n.child not in ids:
                    raise ValueError('Неверный тип блока или ссылка декомпозиции.')
                if n.child and self.diagram(n.child).parent != d.id:
                    raise ValueError('Декомпозиция должна ссылаться на непосредственную дочернюю диаграмму.')
                if any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in (n.x, n.y, n.w, n.h, n.cost, n.frequency, n.duration)) or n.w < 40 or n.h < 35 or min(n.cost, n.frequency, n.duration) < 0:
                    raise ValueError('Неверные размеры или стоимость блока.')
            for a in d.arrows:
                validate_text_style(a)
                if not all(isinstance(s, str) for s in (a.id, a.name, a.definition, a.color)):
                    raise ValueError('Неверные свойства стрелки.')
                for e in (a.source, a.target):
                    if e.boundary not in ('', 'left', 'right', 'top', 'bottom'):
                        raise ValueError('Неверная граница стрелки.')
                    if e.node and e.node not in node_ids or e.side not in ('left', 'right', 'top', 'bottom'):
                        raise ValueError('Неверная привязка стрелки.')
                    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (e.x, e.y, e.ratio)) or not 0 <= e.ratio <= 1:
                        raise ValueError('Неверная координата стрелки.')
                    if e.junction and (e.node or e.junction not in {other.id for other in d.arrows} or not isinstance(e.segment, int) or e.segment < 0):
                        raise ValueError('Неверное разветвление стрелки.')
                for p in a.via + ([a.label] if a.label is not None else []):
                    if len(p) != 2 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in p):
                        raise ValueError('Неверная точка стрелки.')
                if not isinstance(a.label_width, (int, float)) or not math.isfinite(a.label_width) or not 30 <= a.label_width <= 2000 or not isinstance(a.font_size, int) or not 7 <= a.font_size <= 48:
                    raise ValueError('Неверные размеры подписи стрелки.')
            def visit_arrow(a, trail):
                if a.id in trail:
                    raise ValueError('Циклическая привязка стрелок.')
                for e in (a.source, a.target):
                    if e.junction:
                        visit_arrow(next(other for other in d.arrows if other.id == e.junction), trail | {a.id})
            for a in d.arrows:
                visit_arrow(a, set())

    def save(self, path):
        self.validate()
        path = Path(path)
        temp = path.with_suffix(path.suffix + '.tmp')
        temp.write_text(self.dumps(), encoding='utf-8')
        temp.replace(path)

    def total(self, node):
        child = self.diagram(node.child)
        return sum(self.total(n) for n in child.nodes if n.kind in ('activity', 'process')) if child else node.cost * node.frequency

    def decompose(self, diagram, node, count=3, notation=None):
        if node.kind not in ('activity', 'process'):
            raise ValueError('Декомпозиция доступна только для работ и процессов.')
        if node.child:
            return self.diagram(node.child)
        base = 'A0' if diagram.id == 'A-0' else ('A' if diagram.id == 'A0' else diagram.id) + node.number
        id = base
        i = 2
        while self.diagram(id):
            id = base + '_' + str(i)
            i += 1
        child = Diagram(id, node.name, notation or diagram.notation, diagram.id)
        for i in range(count):
            columns = min(count, 3)
            child.nodes.append(Node(uid(), f'Activity {i+1}', 150+(i%columns)*330, 200+(i//columns)*175+(i%columns)*25, 205, 110,
                                    'activity' if child.notation == 'IDEF0' else 'process', str(i+1)))
        # Preserve all four sides for ICOM and DFD data flows alike.
        def boundary(e):
            side, r = e.side, e.ratio
            return Endpoint('', side, r,
                            20 if side == 'left' else 1180 if side == 'right' else 120+960*r,
                            120 if side == 'top' else 750 if side == 'bottom' else 180+500*r,
                            boundary=side)
        vectors = {'left': (110, 0), 'right': (-110, 0), 'top': (0, 90), 'bottom': (0, -90)}
        for arrow in diagram.arrows:
            if arrow.target.node == node.id:
                source = boundary(arrow.target)
                dx, dy = vectors[source.side]
                target = Endpoint('', source.side, .5, source.x+dx, source.y+dy)
                child.arrows.append(Arrow(uid(), arrow.name, source, target))
            if arrow.source.node == node.id:
                target = boundary(arrow.source)
                dx, dy = vectors[target.side]
                source = Endpoint('', target.side, .5, target.x+dx, target.y+dy)
                child.arrows.append(Arrow(uid(), arrow.name, source, target))
        node.child = id
        self.diagrams.append(child)
        return child


def new_model(name='Untitled', notation='IDEF0'):
    d = Diagram('A-0', name, notation)
    d.nodes.append(Node('A0', name, 310, 310, 590, 290, 'activity' if notation == 'IDEF0' else 'process', '0'))
    d.nodes[0].font_size = 20
    return Model(name=name, diagrams=[d])
