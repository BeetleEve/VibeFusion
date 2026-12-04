"""Editable example reconstructed from the supplied visual reference."""
from .model import Model, Diagram, Node, Arrow, Endpoint


def example_model():
    title = 'Организовать бесплатное получение вещей жителями'
    root = Diagram('A-0', title)
    root.nodes = [Node('A0', title, 280, 300, 670, 330, number='0', child='A0')]
    root.nodes[0].font_size = 20
    def boundary(id, name, x, y, node, side, ratio=.5, output=False):
        free = Endpoint('', side, .5, x, y)
        attached = Endpoint(node, side, ratio)
        return Arrow(id, name, attached if output else free, free if output else attached)
    root.arrows = [
        boundary('i1', 'Вещи, принесённые\nв «Тепло»', 25, 355, 'A0', 'left', .2),
        boundary('i2', 'Просьбы подобрать вещи', 25, 555, 'A0', 'left', .78),
        boundary('c1', 'Круг получателей\nи бесплатная\nвыдача', 365, 125, 'A0', 'top', .13),
        boundary('c2', 'Часы работы\n«Тепла»', 620, 125, 'A0', 'top', .51),
        boundary('c3', 'Перечень\nнужных вещей', 850, 125, 'A0', 'top', .85),
        boundary('m1', 'Работники и волонтёры «Тепла»', 385, 745, 'A0', 'bottom', .16),
        boundary('m2', 'Помещение и оснащение «Тепла»', 835, 745, 'A0', 'bottom', .83),
        boundary('o1', 'Вещи у получателей', 1170, 330, 'A0', 'right', .1, True),
        boundary('o2', 'Непринятые вещи', 1170, 395, 'A0', 'right', .3, True),
        boundary('o3', 'Ответы посетителям\n«Тепла»', 1170, 480, 'A0', 'right', .55, True),
        boundary('o4', 'Сведения о приёме\nи выдаче вещей', 1170, 580, 'A0', 'right', .85, True),
    ]
    a0 = Diagram('A0', title, parent='A-0')
    names = ['Принять и осмотреть вещи', 'Разобрать и разложить вещи', 'Помочь выбрать и забрать вещи']
    for i, name in enumerate(names):
        a0.nodes.append(Node(f'A{i+1}', name, 190+i*300, 230+i*160, 220, 110, number=str(i+1), child=f'A{i+1}'))
    a0.arrows = [boundary('in', 'Вещи, принесённые в «Тепло»', 25, 285, 'A1', 'left'),
                 Arrow('flow1', 'Принятые вещи', Endpoint('A1', 'right'), Endpoint('A2', 'left')),
                 Arrow('flow2', 'Вещи для выдачи', Endpoint('A2', 'right'), Endpoint('A3', 'left')),
                 boundary('out', 'Вещи у получателей', 1170, 605, 'A3', 'right', .5, True)]
    a1 = Diagram('A1', names[0], parent='A0')
    child_names = ['Осмотреть\nпринесённые вещи', 'Отобрать вещи\nдля приёма', 'Принять вещи и\nотметить поступление']
    for i, name in enumerate(child_names):
        a1.nodes.append(Node(f'A1{i+1}', name, 205+i*280, 220+i*160, 210 if i < 2 else 235, 110,
                             number=str(i+1), font_size=14))
    a1.arrows = [
        boundary('things', 'Вещи, принесённые\nв «Тепло»', 25, 276, 'A11', 'left'),
        Arrow('inspected', 'Осмотренные\nвещи', Endpoint('A11', 'right', .48), Endpoint('A12', 'left', .4)),
        Arrow('accepted', 'Вещи, подходящие\nдля приёма', Endpoint('A12', 'right', .76), Endpoint('A13', 'left', .4)),
        boundary('rejected', 'Непринятые вещи', 1170, 403, 'A12', 'right', .2, True),
        boundary('result', 'Принятые вещи', 1170, 562, 'A13', 'right', .2, True),
        boundary('records', 'Сведения о приёме\nи выдаче вещей', 1170, 614, 'A13', 'right', .68, True),
        boundary('list', 'Перечень нужных вещей', 540, 125, 'A12', 'top', .27),
        boundary('hours', 'Часы работы «Тепла»', 730, 125, 'A11', 'top', .42),
        boundary('workers', 'Работники и волонтёры «Тепла»', 115, 745, 'A11', 'bottom', .17),
        boundary('room', 'Помещение и оснащение «Тепла»', 530, 745, 'A11', 'bottom', .4),
    ]
    a1.arrows[0].label = [22, 300]
    a1.arrows[1].label = [305, 340]
    a1.arrows[2].label = [590, 505]
    a1.arrows[3].label = [970, 372]
    a1.arrows[4].label = [1005, 530]
    a1.arrows[5].label = [1000, 620]
    a1.arrows[6].label = [295, 110]
    a1.arrows[7].via = [[730, 185], [293, 185]]
    a1.arrows[7].label = [743, 140]
    a1.arrows[8].via = [[115, 685], [241, 685]]
    a1.arrows[8].label = [125, 711]
    a1.arrows[9].via = [[530, 730], [289, 730]]
    a1.arrows[9].label = [550, 727]
    for i in (1, 2):
        n = a1.nodes[i]
        a1.arrows += [Arrow(f'hours{i}', '', Endpoint('', 'right', .5, junction='hours', segment=1), Endpoint(n.id, 'top', .6)),
                      Arrow(f'workers{i}', '', Endpoint('', 'right', .8, junction='workers', segment=1), Endpoint(n.id, 'bottom', .25)),
                      Arrow(f'room{i}', '', Endpoint('', 'right', .2, junction='room', segment=1), Endpoint(n.id, 'bottom', .7))]
    a2 = Diagram('A2', names[1], parent='A0')
    a3 = Diagram('A3', names[2], parent='A0')
    for d, labels in [(a2, ['Разобрать вещи по видам', 'Сгруппировать вещи', 'Разместить вещи для выдачи']),
                      (a3, ['Уточнить, что нужно', 'Подобрать вещи', 'Отдать вещи и отметить выдачу'])]:
        for i, label in enumerate(labels):
            d.nodes.append(Node(f'{d.id}{i+1}', label, 185+i*300, 220+i*165, 230, 115, number=str(i+1), font_size=15))
        for i in range(2):
            d.arrows.append(Arrow(f'{d.id}f{i}', 'Вещи', Endpoint(d.nodes[i].id, 'right'), Endpoint(d.nodes[i+1].id, 'left')))
    model = Model('NORDSEC 2.0 AS-IS', 'Голобоков Владимир Викторович', diagrams=[root, a0, a1, a2, a3])
    model.validate()
    return model
