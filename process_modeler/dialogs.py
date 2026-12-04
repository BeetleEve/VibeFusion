from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit,
    QTextEdit, QPlainTextEdit, QTabWidget, QWidget, QDialogButtonBox, QDoubleSpinBox,
    QSpinBox, QComboBox, QPushButton, QColorDialog, QCheckBox, QLabel, QGroupBox,
    QRadioButton, QMessageBox, QFileDialog, QSplitter)
from .model import Node
from . import dsl


def buttons(dialog, layout):
    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    layout.addWidget(box)
    return box


def number(value, maximum=1e12, decimals=2):
    w = QDoubleSpinBox()
    w.setRange(0, maximum)
    w.setDecimals(decimals)
    w.setValue(value)
    w.setGroupSeparatorShown(True)
    return w


class NewDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Process Modeler')
        self.setFixedWidth(390)
        layout = QVBoxLayout(self)
        group = QGroupBox('I would like to')
        form = QVBoxLayout(group)
        self.create = QRadioButton('Create model')
        self.create.setChecked(True)
        form.addWidget(self.create)
        self.name = QLineEdit('Untitled')
        row = QFormLayout()
        row.addRow('Name:', self.name)
        form.addLayout(row)
        types = QGroupBox('Type')
        tl = QVBoxLayout(types)
        self.idef = QRadioButton('Business Process (IDEF0)')
        self.idef.setChecked(True)
        tl.addWidget(self.idef)
        idef3 = QRadioButton('Process Flow (IDEF3)')
        idef3.setEnabled(False)
        idef3.setToolTip('IDEF3 исключён из реализации по заданию.')
        tl.addWidget(idef3)
        self.dfd = QRadioButton('Data Flow (DFD)')
        tl.addWidget(self.dfd)
        form.addWidget(types)
        self.open = QRadioButton('Open model (.pmjson)')
        form.addWidget(self.open)
        layout.addWidget(group)
        layout.addWidget(QLabel('IDEF0 / DFD • Python edition'))
        buttons(self, layout)


class PropertiesDialog(QDialog):
    def __init__(self, obj, model, parent=None):
        super().__init__(parent)
        self.obj = obj
        self.is_node = isinstance(obj, Node)
        self.setWindowTitle({'activity': 'Activity Properties', 'process': 'Activity Properties (DFD)', 'external': 'External Reference Properties', 'store': 'Data Store Properties'}[obj.kind] if self.is_node else 'Arrow Properties')
        self.resize(620, 560)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        def tab(name):
            w = QWidget()
            f = QFormLayout(w)
            f.setContentsMargins(15, 20, 15, 20)
            tabs.addTab(w, name)
            return f
        name = tab('Name')
        self.name = QTextEdit(obj.name)
        self.name.setAcceptRichText(False)
        name.addRow({'activity': 'Activity Name:', 'process': 'Activity Name:', 'external': 'External Reference Name:', 'store': 'Data Store Name:'}[obj.kind] if self.is_node else 'Arrow Name:', self.name)
        if self.is_node:
            self.author = QLineEdit(obj.author or model.author)
            self.number = QLineEdit(obj.number)
            name.addRow('Author:', self.author)
            name.addRow('Number:', self.number)
        definition = tab('Definition')
        self.definition = QTextEdit(obj.definition)
        self.definition.setAcceptRichText(False)
        definition.addRow('Definition / Note:', self.definition)
        style = tab('Font / Color' if self.is_node else 'Style / Color')
        if not self.is_node:
            self.arrow_font_size = QSpinBox()
            self.arrow_font_size.setRange(7, 48)
            self.arrow_font_size.setValue(obj.font_size)
            style.addRow('Arial Regular size:', self.arrow_font_size)
            self.label_width = number(obj.label_width, 2000, 0)
            self.label_width.setMinimum(30)
            style.addRow('Label width:', self.label_width)
        self.color = obj.color
        color_button = QPushButton(obj.color)
        def choose_color():
            color = QColorDialog.getColor(QColor(self.color), self)
            if color.isValid():
                self.color = color.name()
                color_button.setText(self.color)
        color_button.clicked.connect(choose_color)
        style.addRow('Line / text color:', color_button)
        if self.is_node:
            self.fill = obj.fill
            fill_button = QPushButton(obj.fill)
            def choose_fill():
                color = QColorDialog.getColor(QColor(self.fill), self)
                if color.isValid():
                    self.fill = color.name()
                    fill_button.setText(self.fill)
            fill_button.clicked.connect(choose_fill)
            style.addRow('Box fill:', fill_button)
            self.font_size = QSpinBox()
            self.font_size.setRange(7, 48)
            self.font_size.setValue(obj.font_size)
            style.addRow('Arial size:', self.font_size)
            if obj.kind in ('activity', 'process'):
                costs = tab('Costs')
                self.cost = number(obj.cost)
                self.frequency = number(obj.frequency)
                self.duration = number(obj.duration)
                costs.addRow(f'Cost per execution ({model.currency}):', self.cost)
                costs.addRow('Frequency:', self.frequency)
                costs.addRow('Duration (hours):', self.duration)
                self.total = QLabel()
                def update_total():
                    total = model.total(obj) if obj.child else self.cost.value()*self.frequency.value()
                    self.total.setText(f'{total:,.2f} {model.currency}')
                self.cost.valueChanged.connect(update_total)
                self.frequency.valueChanged.connect(update_total)
                update_total()
                costs.addRow('Total:', self.total)
                costs.addRow(QLabel('Стоимость = цена × частота. Для декомпозированного блока\nпоказывается сумма стоимостей дочерних работ.'))
        else:
            self.dashed = QCheckBox('Dashed line')
            self.dashed.setChecked(obj.dashed)
            self.tunnel_start = QCheckBox('Tunnel at source')
            self.tunnel_start.setChecked(obj.tunnel_start)
            self.tunnel_end = QCheckBox('Tunnel at destination')
            self.tunnel_end.setChecked(obj.tunnel_end)
            for w in (self.dashed, self.tunnel_start, self.tunnel_end):
                style.addRow(w)
        buttons(self, layout)

    def accept(self):
        if not self.name.toPlainText().strip():
            QMessageBox.warning(self, 'Name', 'Укажите название элемента.')
            return
        o = self.obj
        o.name, o.definition, o.color = self.name.toPlainText().strip(), self.definition.toPlainText(), self.color
        if self.is_node:
            o.author, o.number = self.author.text(), self.number.text()
            if o.kind in ('activity', 'process'):
                o.cost, o.frequency, o.duration = self.cost.value(), self.frequency.value(), self.duration.value()
            o.fill, o.font_size = self.fill, self.font_size.value()
        else:
            o.dashed, o.tunnel_start, o.tunnel_end = self.dashed.isChecked(), self.tunnel_start.isChecked(), self.tunnel_end.isChecked()
            o.font_size, o.label_width = self.arrow_font_size.value(), self.label_width.value()
        super().accept()


class ModelDialog(QDialog):
    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.model = model
        self.setWindowTitle('Model Properties')
        self.resize(470, 340)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name, self.author = QLineEdit(model.name), QLineEdit(model.author)
        self.currency = QComboBox()
        self.currency.setEditable(True)
        self.currency.addItems(['?', '₽', '$', '€', 'RUB', 'USD', 'EUR', 'KZT', 'CNY'])
        self.currency.setCurrentText(model.currency)
        self.status = QComboBox()
        self.status.addItems(['WORKING', 'DRAFT', 'RECOMMENDED', 'PUBLICATION'])
        self.status.setCurrentText(model.status)
        self.show_costs = QCheckBox('Display costs in activity boxes')
        self.show_costs.setChecked(model.show_costs)
        for label, w in [('Name:', self.name), ('Author:', self.author), ('Currency:', self.currency), ('Status:', self.status)]:
            form.addRow(label, w)
        form.addRow(self.show_costs)
        layout.addLayout(form)
        layout.addStretch()
        buttons(self, layout)

    def accept(self):
        m = self.model
        m.name, m.author = self.name.text().strip() or 'Untitled', self.author.text()
        m.currency, m.status = self.currency.currentText(), self.status.currentText()
        m.show_costs = self.show_costs.isChecked()
        super().accept()


class DecomposeDialog(QDialog):
    def __init__(self, notation, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Activity Box Count')
        self.setFixedWidth(340)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.notation = QComboBox()
        self.notation.addItems(['IDEF0', 'DFD'])
        self.notation.setCurrentText(notation)
        self.count = QSpinBox()
        self.count.setRange(0, 8)
        self.count.setValue(3)
        form.addRow('Notation:', self.notation)
        form.addRow('Number of Activities (0–8):', self.count)
        layout.addLayout(form)
        buttons(self, layout)


class CodeDialog(QDialog):
    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Вставить код — IDEF0 / DFD')
        self.resize(1080, 730)
        self.result_model = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Код создаёт редактируемую модель. Применение заменяет текущую модель; изменение можно отменить (Ctrl+Z).'))
        row = QHBoxLayout()
        self.editor = QPlainTextEdit(dsl.dump(model))
        self.editor.setFont(QFont('Consolas', 11))
        for title, example in [('Пример IDEF0', dsl.EXAMPLE_IDEF0), ('Пример DFD', dsl.EXAMPLE_DFD)]:
            b = QPushButton(title)
            b.clicked.connect(lambda checked=False, s=example: self.editor.setPlainText(s))
            row.addWidget(b)
        load, save = QPushButton('Открыть текст…'), QPushButton('Сохранить текст…')
        load.clicked.connect(self.load_text)
        save.clicked.connect(self.save_text)
        row.addWidget(load)
        row.addWidget(save)
        row.addStretch()
        layout.addLayout(row)
        splitter = QSplitter()
        splitter.addWidget(self.editor)
        help = QTextEdit()
        help.setReadOnly(True)
        help.setMaximumWidth(320)
        help.setPlainText('Локальный язык в стиле PlantUML\n\nЭто подмножество синтаксиса, не полный PlantUML. Код не исполняется.\n\n@startidef0 / @startdfd\nmodel "Название"\nauthor "Автор"\ncurrency "₽"\n\ndiagram A-0 "Контекст"\nactivity "Работа" as A0\n\nТипы блоков:\nactivity, process, external, store\nТакже rectangle и database.\n\nПараметры блока:\nat 200,250\nsize 210,115\nnumber 1\ncost 150\nfrequency 2\n\nСтрелки:\nA1.right --> A2.left : "Данные"\n\nСтороны: left, right, top, bottom.\nA1.top(0.3) — точка на 30% ширины.\n\nГраница листа:\nleft(25,300) --> A0.left : "Вход"\ntop(500,125) --> A0.top : "Управление"\nbottom(500,745) --> A0.bottom : "Механизм"\nA0.right --> right(1170,400) : "Выход"\n\nДекомпозиция:\ndiagram A0 "Дочерняя" parent A-0\nИдентификатор дочерней диаграммы совпадает с ID родительского блока.\n\n\\n внутри названия — новая строка.\n\nПолную модель с ручными изгибами стрелок и свойствами сохраняйте в .pmjson. Текстовый экспорт передаёт структуру, размещение и стоимость.')
        splitter.addWidget(help)
        layout.addWidget(splitter)
        self.message = QLabel('')
        self.message.setWordWrap(True)
        self.message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.message)
        row = QHBoxLayout()
        check, apply, cancel = QPushButton('Проверить код'), QPushButton('Применить'), QPushButton('Отмена')
        check.clicked.connect(self.check)
        apply.clicked.connect(self.apply)
        cancel.clicked.connect(self.reject)
        row.addWidget(check)
        row.addStretch()
        row.addWidget(apply)
        row.addWidget(cancel)
        layout.addLayout(row)

    def check(self):
        try:
            result = dsl.parse(self.editor.toPlainText())
            self.message.setStyleSheet('color: #006000')
            self.message.setText(f'Код корректен: {len(result.diagrams)} диаграмм, {sum(len(d.nodes) for d in result.diagrams)} блоков, {sum(len(d.arrows) for d in result.diagrams)} стрелок.')
            return result
        except (ValueError, KeyError) as e:
            self.message.setStyleSheet('color: #a00000')
            self.message.setText(str(e))
            return None

    def apply(self):
        self.result_model = self.check()
        if self.result_model:
            self.accept()

    def load_text(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Открыть код', '', 'Diagram text (*.puml *.txt);;All files (*)')
        if path:
            try:
                from pathlib import Path
                self.editor.setPlainText(Path(path).read_text(encoding='utf-8-sig'))
            except OSError as e:
                QMessageBox.warning(self, 'Read error', str(e))

    def save_text(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Сохранить код', 'diagram.puml', 'Diagram text (*.puml)')
        if path:
            try:
                from pathlib import Path
                Path(path).write_text(self.editor.toPlainText(), encoding='utf-8')
            except OSError as e:
                QMessageBox.warning(self, 'Write error', str(e))
