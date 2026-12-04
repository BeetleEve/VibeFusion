"""Editable DFD example based on the user's NordSec visual references, without shadows."""
from .model import Model, Diagram, Node, Arrow, Endpoint


def example_dfd_model():
    title = 'Работа системы NordSec'
    context = Diagram('A-0', title, 'DFD')
    context.nodes = [
        Node('P0', title, 445, 300, 340, 270, 'process', '0', font_size=20, child='A0'),
        Node('E1', 'Пользователь', 20, 280, 140, 290, 'external', '1'),
        Node('E2', 'Волонтёр', 150, 675, 190, 65, 'external', '2'),
        Node('E3', 'Помещение', 875, 600, 205, 65, 'external', '3'),
        Node('E4', 'Благотворительные\nорганизации', 830, 160, 190, 115, 'external', '4'),
    ]
    context.notes = [
        {'text': 'Цель: моделирование существующих\nинформационных потоков (AS-IS)\nпередачи б/у вещей', 'x': 25, 'y': 120, 'width': 430},
        {'text': 'Точка зрения: администратор системы', 'x': 25, 'y': 225, 'width': 435},
    ]
    def connect(d, id, name, src, dst, label=None, via=None):
        d.arrows.append(Arrow(id, name, Endpoint(*src), Endpoint(*dst), via=via or [], label=label))
    for i, (name, y) in enumerate([('Запрос на размещение вещи', 317), ('Вещь, переданная пользователем', 350), ('Запрос на выдачу вещи', 385)]):
        connect(context, f'request{i}', name, ('E1', 'right', (y-280)/290), ('P0', 'left', (y-300)/270), [176, y-25])
    for i, (name, y) in enumerate([('Отказ в выдаче вещи', 465), ('Отчёт', 500), ('Отказ в приёме вещи', 535), ('Подтверждение в приёме вещи', 565)]):
        connect(context, f'response{i}', name, ('P0', 'left', (y-300)/270), ('E1', 'right', (y-280)/290), [180, y-24])
    connect(context, 'accounting', 'Данные для учёта', ('P0', 'top', .5), ('E4', 'left', .5), [635, 185], [[615, 217.5]])
    connect(context, 'summary', 'Сводные данные', ('E4', 'bottom', .38), ('P0', 'right', .25), [915, 305])
    connect(context, 'place', 'Команда на размещение вещи', ('P0', 'right', .52), ('E3', 'top', .82), [805, 408], [[1043, 440.4]])
    connect(context, 'issue', 'Команда на выдачу вещи', ('P0', 'right', .75), ('E3', 'top', .35), [805, 475], [[946.75, 502.5]])
    connect(context, 'placed', 'Статус размещения', ('E3', 'left', .68), ('P0', 'bottom', .8), [720, 675])
    connect(context, 'issued', 'Статус выдачи', ('E3', 'left', .23), ('P0', 'bottom', .94), [775, 585])
    connect(context, 'task', 'Задание на проверку вещи', ('P0', 'bottom', .38), ('E2', 'right', .5), [435, 700])
    connect(context, 'checked', 'Результат\nпроверки', ('E2', 'top', .85), ('P0', 'bottom', .15), [250, 600])

    level = Diagram('A0', title, 'DFD', 'A-0')
    level.nodes = [
        Node('P1', 'Приём вещей', 180, 260, 200, 105, 'process', '1', child='A1'),
        Node('P2', 'Хранение и\nраспределение', 300, 545, 235, 105, 'process', '2', child='A2'),
        Node('P3', 'Выдача вещей', 750, 505, 195, 105, 'process', '3', child='A3'),
        Node('P4', 'Формирование\nотчётов', 865, 170, 210, 105, 'process', '4'),
        Node('D1', 'Список вещей', 435, 240, 205, 65, 'store', '1'),
        Node('D2', 'Журнал\nопераций', 510, 405, 185, 70, 'store', '2'),
        Node('D3', 'Готовые\nотчёты', 975, 390, 180, 75, 'store', '3'),
    ]
    def boundary(d, id, name, p, node, side, ratio, output=False, label=None):
        edge = 'left' if p[0] == 20 else 'right' if p[0] == 1180 else 'top' if p[1] == 120 else 'bottom'
        free = Endpoint('', edge, .5, *p, boundary=edge)
        port = Endpoint(node, side, ratio)
        d.arrows.append(Arrow(id, name, port if output else free, free if output else port, label=label))
    boundary(level, 'request_place', 'Запрос на размещение вещи', (20, 280), 'P1', 'left', .2, label=[25, 235])
    boundary(level, 'supplied', 'Вещь, переданная\nпользователем', (20, 325), 'P1', 'left', .65, label=[25, 335])
    boundary(level, 'request_issue', 'Запрос на выдачу вещи', (20, 575), 'P2', 'left', .3, label=[25, 550])
    boundary(level, 'confirm', 'Подтверждение\nприёма', (20, 425), 'P1', 'bottom', .25, True, [25, 430])
    boundary(level, 'reject', 'Отказ в приёме', (20, 480), 'P1', 'bottom', .1, True, [25, 485])
    boundary(level, 'result', 'Результат проверки', (245, 750), 'P1', 'bottom', .55, label=[220, 715])
    boundary(level, 'report', 'Отчёт', (20, 150), 'P4', 'left', .2, True, [115, 124])
    boundary(level, 'accounting', 'Данные для учёта', (1005, 120), 'P4', 'top', .67, True, [1020, 120])
    boundary(level, 'status', 'Статус размещения', (450, 750), 'P2', 'bottom', .65, label=[460, 690])
    boundary(level, 'issued_status', 'Статус выдачи', (810, 750), 'P3', 'bottom', .3, label=[820, 690])
    connect(level, 'inventory', 'Данные принятой вещи', ('P1', 'right', .3), ('D1', 'left', .5), [390, 200])
    connect(level, 'operation', 'Запись о приёме', ('P1', 'right', .8), ('D2', 'left', .5), [375, 370])
    connect(level, 'stock', 'Готовые к выдаче вещи', ('D1', 'bottom', .25), ('P2', 'top', .65), [405, 475])
    connect(level, 'distribution', 'Подготовленная вещь', ('P2', 'right', .5), ('P3', 'left', .55), [555, 570])
    connect(level, 'update_status', 'Обновление статуса', ('P3', 'top', .25), ('D1', 'right', .7), [700, 310], [[798.75, 285.5]])
    connect(level, 'issue_record', 'Запись о выдаче', ('P3', 'left', .15), ('D2', 'bottom', .6), [680, 475])
    connect(level, 'report_data', 'Накопленные данные', ('D2', 'right', .5), ('P4', 'left', .65), [710, 365])
    connect(level, 'summary', 'Сводка по вещам', ('D1', 'top', .6), ('P4', 'left', .4), [650, 185])
    connect(level, 'ready_report', 'Сформированный отчёт', ('P4', 'bottom', .75), ('D3', 'top', .5), [1070, 305])

    acceptance = Diagram('A1', 'Приём вещей', 'DFD', 'A0')
    for i, name in enumerate(('Проверка вещи', 'Регистрация вещи', 'Сортировка')):
        acceptance.nodes.append(Node(f'P1{i+1}', name, 190+i*290, 220+i*165, 215, 110, 'process', str(i+1)))
    boundary(acceptance, 'supplied', 'Вещь, переданная\nпользователем', (20, 255), 'P11', 'left', .3, label=[25, 210])
    boundary(acceptance, 'request', 'Запрос на\nразмещение вещи', (20, 300), 'P11', 'left', .72, label=[25, 300])
    boundary(acceptance, 'reject', 'Отказ в приёме вещи', (1180, 255), 'P11', 'right', .3, True, [985, 220])
    boundary(acceptance, 'confirm', 'Подтверждение приёма', (1180, 300), 'P11', 'right', .72, True, [975, 305])
    boundary(acceptance, 'data', 'Данные принятой вещи', (1180, 420), 'P12', 'right', .32, True, [985, 385])
    boundary(acceptance, 'record', 'Запись о приёме вещи', (1180, 585), 'P13', 'right', .32, True, [985, 550])
    boundary(acceptance, 'command', 'Команда на размещение', (1180, 630), 'P13', 'right', .73, True, [985, 635])
    boundary(acceptance, 'result', 'Результат\nпроверки', (245, 750), 'P11', 'bottom', .25, label=[255, 695])
    connect(acceptance, 'checked', 'Данные о принятых вещах', ('P11', 'bottom', .65), ('P12', 'left', .5), [310, 340])
    connect(acceptance, 'registered', 'Данные о зарегистрированных вещах', ('P12', 'bottom', .55), ('P13', 'left', .5), [590, 510])
    extra = []
    for id, title, labels in [('A2', 'Хранение и распределение', ('Хранение вещей', 'Подготовка вещей к выдаче', 'Передача в зону выдачи')),
                              ('A3', 'Выдача вещей', ('Проверка условий выдачи', 'Выдача вещи', 'Обновление статуса'))]:
        d = Diagram(id, title, 'DFD', 'A0')
        for i, name in enumerate(labels):
            d.nodes.append(Node(f'{id}P{i+1}', name, 190+i*290, 220+i*165, 220, 110, 'process', str(i+1)))
        for i in range(2):
            connect(d, f'flow{i}', 'Данные вещи', (d.nodes[i].id, 'right', .5), (d.nodes[i+1].id, 'left', .5))
        extra.append(d)
    model = Model('NordSec · DFD', 'Александров Андрей', diagrams=[context, level, acceptance]+extra)
    for d in model.diagrams:
        for a in d.arrows:
            a.font_size = 12
            if d is context:
                a.label_width = 270
    model.validate()
    return model
