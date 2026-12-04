"""A small, local PlantUML-like language. No Java, server, or code execution."""
import json
import re
import shlex

from .model import Model, Diagram, Node, Arrow, Endpoint, uid, next_number


EXAMPLE_IDEF0 = '''@startidef0
model "Выдача вещей"
author "Автор модели"
currency "₽"
diagram A-0 "Организовать выдачу вещей"
activity "Организовать выдачу\\nвещей жителям" as A0 at 310,310 size 590,290 number 0 cost 1200
left(25,420) --> A0.left : "Принесённые вещи"
top(520,125) --> A0.top : "Правила выдачи"
bottom(570,745) --> A0.bottom : "Работники и волонтёры"
A0.right --> right(1170,450) : "Выданные вещи"

diagram A0 "Организовать выдачу вещей" parent A-0
activity "Принять и осмотреть\\nвещи" as A1 at 190,230 cost 500
activity "Разобрать и\\nразложить вещи" as A2 at 485,390 cost 300
activity "Помочь выбрать\\nи выдать вещи" as A3 at 800,550 cost 400
left(25,280) --> A1.left : "Принесённые вещи"
A1.right --> A2.left : "Принятые вещи"
A2.right --> A3.left : "Подготовленные вещи"
A3.right --> right(1170,600) : "Выданные вещи"
@end
'''

EXAMPLE_DFD = '''@startdfd
model "Обработка заказов"
currency "₽"
diagram A-0 "Обработка заказов"
external "Покупатель" as E1 at 85,270 size 180,105
process "Принять заказ" as P1 at 420,260 number 1 cost 150
store "Заказы" as D1 at 820,270 size 220,100
process "Подготовить ответ" as P2 at 430,520 number 2
E1.right --> P1.left : "Заказ"
P1.right --> D1.left : "Данные заказа"
D1.bottom --> P2.right : "Статус заказа"
P2.left --> E1.bottom : "Подтверждение"
@end
'''


def parse(text, auto_layout=True):
    model = Model()
    notation, diagram = 'IDEF0', None
    pending = []
    routing = []
    explicit_fonts = set()
    lines = text.splitlines()
    for lineno, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith(("'", '#', '//')):
            continue
        try:
            if line.lower() in ('@startidef0', '@startuml', '@startdfd'):
                notation = 'DFD' if line.lower() == '@startdfd' else 'IDEF0'
                continue
            if line.lower() in ('@end', '@enduml', '@endidef0', '@enddfd'):
                continue
            t = shlex.split(line)
            command = t[0].lower()
            if command in ('model', 'author', 'currency'):
                if len(t) != 2:
                    raise ValueError(f'{command} требует строку в кавычках')
                setattr(model, 'name' if command == 'model' else command, t[1])
            elif command == 'diagram':
                if len(t) < 3:
                    raise ValueError('diagram A-0 "Название" [parent A-0] [type DFD]')
                diagram = Diagram(t[1], t[2], notation)
                if 'parent' in t:
                    diagram.parent = t[t.index('parent')+1]
                if 'type' in t:
                    diagram.notation = t[t.index('type')+1].upper()
                model.diagrams.append(diagram)
            elif command in ('activity', 'rectangle', 'process', 'external', 'store', 'database'):
                if diagram is None:
                    diagram = Diagram('A-0', model.name, notation)
                    model.diagrams.append(diagram)
                if len(t) < 4 or t[2] != 'as':
                    raise ValueError('activity "Название" as A1 [at 200,250] [size 210,115]')
                kind = {'rectangle': 'activity', 'database': 'store'}.get(command, command)
                if diagram.notation == 'DFD' and kind == 'activity':
                    kind = 'process'
                i = len(diagram.nodes)
                n = Node(t[3], t[1].replace('\\n', '\n'), 180+(i%3)*310, 220+(i%3)*145+(i//3)*160,
                         kind=kind, number=next_number(diagram, kind))
                j = 4
                while j < len(t):
                    key, val = t[j:j+2]
                    if key == 'at':
                        n.x, n.y = map(float, val.split(','))
                    elif key == 'size':
                        n.w, n.h = map(float, val.split(','))
                    elif key in ('cost', 'frequency', 'duration'):
                        setattr(n, key, float(val))
                    elif key == 'font':
                        n.font_size = int(val)
                        explicit_fonts.add((diagram.id, n.id))
                    elif key in ('number', 'child', 'fill', 'color'):
                        setattr(n, key, val)
                    else:
                        raise ValueError(f'Неизвестный параметр: {key}')
                    j += 2
                diagram.nodes.append(n)
            elif command in ('route', 'label', 'note'):
                if diagram is None:
                    raise ValueError('Сначала укажите diagram')
                if command == 'note':
                    if len(t) != 4 or t[2] != 'at':
                        raise ValueError('note "Примечание" at 200,250')
                    x, y = map(float, t[3].split(','))
                    diagram.notes.append({'text': t[1].replace('\\n', '\n'), 'x': x, 'y': y})
                else:
                    routing.append((lineno, diagram, command, t[1], [list(map(float, s.split(','))) for s in t[2:]]))
            elif '-->' in line or '->' in line:
                if diagram is None:
                    raise ValueError('Сначала укажите diagram')
                aid = uid()
                if line.startswith('arrow '):
                    _, aid, line = line.split(None, 2)
                m = re.fullmatch(r'(.+?)\s*-+>\s*([^:]+?)(?:\s*:\s*(.*))?', line)
                if not m:
                    raise ValueError('Стрелка: A1.right --> A2.left : "Название"')
                name = (m[3] or '').strip()
                if name.startswith('"'):
                    name = json.loads(name)
                pending.append((lineno, diagram, aid, m[1].strip(), m[2].strip(), name.replace('\\n', '\n')))
            else:
                raise ValueError(f'Неизвестная команда: {t[0]}')
        except (ValueError, IndexError, TypeError) as e:
            raise ValueError(f'Строка {lineno}: {e}') from e
    for lineno, d, aid, src, dst, name in pending:
        try:
            def endpoint(value, source):
                branch = re.fullmatch(r'junction\(([\w-]+),(\d+),([\d.]+)\)', value)
                if branch:
                    return Endpoint('', 'right', float(branch[3]), junction=branch[1], segment=int(branch[2]))
                m = re.fullmatch(r'(left|right|top|bottom)\((-?[\d.]+),\s*(-?[\d.]+)\)', value)
                if m:
                    return Endpoint('', m[1], .5, float(m[2]), float(m[3]))
                m = re.fullmatch(r'([\w-]+)(?:\.(left|right|top|bottom)(?:\(([\d.]+)\))?)?', value)
                if not m or not d.node(m[1]):
                    raise ValueError(f'Блок {value} не найден в {d.id}')
                return Endpoint(m[1], m[2] or ('right' if source else 'left'), float(m[3] or .5))
            d.arrows.append(Arrow(aid, name, endpoint(src, True), endpoint(dst, False)))
        except ValueError as e:
            raise ValueError(f'Строка {lineno}: {e}') from e
    for lineno, d, command, aid, coords in routing:
        arrow = next((a for a in d.arrows if a.id == aid), None)
        if arrow is None or any(len(p) != 2 for p in coords) or command == 'label' and len(coords) != 1:
            raise ValueError(f'Строка {lineno}: неверная стрелка или координаты {command}')
        if command == 'route':
            arrow.via = coords
        else:
            arrow.label = coords[0]
    for d in model.diagrams:
        if not d.parent and d.notation == 'IDEF0' and len(d.nodes) == 1 and (d.id, d.nodes[0].id) not in explicit_fonts:
            d.nodes[0].font_size = 20
        if d.parent:
            parent = model.diagram(d.parent)
            if parent:
                n = parent.node(d.id)
                if n:
                    n.child = d.id
    model.validate()
    if auto_layout:
        from copy import deepcopy
        from .layout import arrange, LayoutError
        model.layout_warnings = []
        for i, original in enumerate(model.diagrams):
            candidate = deepcopy(original)
            try:
                arrange(candidate, model=model)
            except LayoutError:
                # Import the original geometry, never a partially packed page.
                model.layout_warnings.append(original.id)
            else:
                model.diagrams[i] = candidate
        model.validate()
    return model


def dump(model):
    quote = lambda s: json.dumps(s, ensure_ascii=False)
    result = ['@startuml', f'model {quote(model.name)}', f'author {quote(model.author)}', f'currency {quote(model.currency)}']
    for d in model.diagrams:
        result += ['', f'diagram {d.id} {quote(d.title)} type {d.notation}' + (f' parent {d.parent}' if d.parent else '')]
        for n in d.nodes:
            result.append(f'{n.kind} {quote(n.name)} as {n.id} at {n.x:g},{n.y:g} size {n.w:g},{n.h:g} number {quote(n.number)} cost {n.cost:g} frequency {n.frequency:g} duration {n.duration:g} font {n.font_size} fill {quote(n.fill)} color {quote(n.color)}' + (f' child {n.child}' if n.child else ''))
        def ep(e):
            if e.junction:
                return f'junction({e.junction},{e.segment},{e.ratio:g})'
            return f'{e.node}.{e.side}({e.ratio:g})' if e.node else f'{e.side}({e.x:g},{e.y:g})'
        for a in d.arrows:
            result.append(f'arrow {a.id} {ep(a.source)} --> {ep(a.target)} : {quote(a.name)}')
            if a.via:
                result.append(f'route {a.id} ' + ' '.join(f'{x:g},{y:g}' for x, y in a.via))
            if a.label is not None:
                result.append(f'label {a.id} {a.label[0]:g},{a.label[1]:g}')
        for note in d.notes:
            result.append(f'note {quote(note["text"])} at {note["x"]:g},{note["y"]:g}')
    result.append('@enduml')
    return '\n'.join(result)
