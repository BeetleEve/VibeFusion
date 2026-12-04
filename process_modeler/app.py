from __future__ import annotations

import copy
import csv
import os
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QTimer, QSize, QRectF, QPointF
from PySide6.QtGui import QAction, QActionGroup, QIcon, QPixmap, QPainter, QPen, QColor, QFont, QImage, QKeySequence
from PySide6.QtWidgets import (QApplication, QMainWindow, QToolBar, QComboBox, QDockWidget,
    QTabWidget, QTreeWidget, QTreeWidgetItem, QMdiArea, QMdiSubWindow, QFileDialog,
    QMessageBox, QMenu, QInputDialog, QDialog, QVBoxLayout, QTableWidget, QTableWidgetItem,
    QDialogButtonBox, QLabel, QAbstractItemView)
from PySide6.QtPrintSupport import QPrinter, QPrintDialog
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtGui import QPageSize, QPageLayout

from .model import Model, Node, Arrow, uid, new_model, next_number
from .dsl import parse, EXAMPLE_IDEF0, EXAMPLE_DFD
from .demo import example_model
from .dialogs import NewDialog, ModelDialog, PropertiesDialog, CodeDialog, DecomposeDialog, TextSettingsDialog
from .graphics import DiagramScene, DiagramView, NodeItem, ArrowItem, LabelItem, NoteItem


def icon(kind):
    asset = Path(__file__).parent/'assets'/'icons'/(kind+'.png')
    if asset.is_file():
        return QIcon(str(asset))
    pix = QPixmap(22, 22)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, False)
    p.setPen(QPen(Qt.black, 1.4))
    p.setBrush(Qt.white)
    if kind == 'select':
        from PySide6.QtGui import QPolygon
        from PySide6.QtCore import QPoint
        p.setBrush(Qt.black)
        p.drawPolygon(QPolygon([QPoint(5, 2), QPoint(5, 18), QPoint(9, 14), QPoint(12, 21), QPoint(15, 19), QPoint(11, 12), QPoint(18, 12)]))
    elif kind in ('activity', 'external', 'process', 'store'):
        if kind == 'process':
            p.drawRoundedRect(2, 4, 18, 14, 4, 4)
            p.drawLine(2, 9, 20, 9)
        elif kind == 'store':
            p.drawLine(2, 4, 20, 4)
            p.drawLine(2, 18, 20, 18)
            p.drawLine(6, 4, 6, 18)
        else:
            p.drawRect(3, 5, 16, 12)
            if kind == 'external':
                p.drawRect(5, 7, 12, 8)
    elif kind == 'arrow':
        p.drawLine(2, 11, 18, 11)
        p.setBrush(Qt.black)
        from PySide6.QtGui import QPolygonF
        p.drawPolygon(QPolygonF([QPointF(19, 11), QPointF(12, 8), QPointF(12, 14)]))
    elif kind == 'activity_tree':
        p.setBrush(QColor('#00ec00'))
        p.drawRect(2, 4, 18, 14)
        p.setPen(QPen(QColor('#004000'), 1))
        p.drawLine(4, 13, 9, 8)
        p.drawLine(9, 8, 12, 12)
        p.drawLine(12, 12, 18, 7)
    elif kind == 'tree':
        p.setBrush(QColor('#00e400'))
        p.drawRect(2, 2, 8, 5)
        p.drawRect(12, 10, 8, 5)
        p.drawRect(12, 17, 8, 4)
        p.drawLine(6, 7, 6, 19)
        p.drawLine(6, 12, 12, 12)
        p.drawLine(6, 19, 12, 19)
    elif kind == 'new':
        p.drawRect(5, 2, 12, 18)
        p.drawLine(12, 2, 17, 7)
    elif kind == 'open':
        p.setBrush(QColor('#ffff75'))
        p.drawRect(2, 7, 18, 12)
        p.drawLine(2, 7, 7, 3)
        p.drawLine(7, 3, 13, 3)
    elif kind == 'save':
        p.setBrush(QColor('#b2b65b'))
        p.drawRect(3, 2, 16, 18)
        p.setBrush(Qt.white)
        p.drawRect(6, 3, 9, 6)
        p.drawRect(6, 12, 10, 7)
    else:
        glyph = {'text': 'T', 'up': '▲', 'down': '▼', 'undo': '↶', 'redo': '↷', 'code': '{}',
                 'cost': '¤', 'fit': '⊞', 'props': '▤', 'grid': '▦', 'print': '▣', 'check': '✓'}.get(kind, kind)
        p.setFont(QFont('Consolas' if kind == 'code' else 'Arial', 15, QFont.Bold))
        p.drawText(pix.rect(), Qt.AlignCenter, glyph)
    p.end()
    return QIcon(pix)


class MainWindow(QMainWindow):
    def __init__(self, startup=True):
        super().__init__()
        self.resize(1540, 1000)
        self.setWindowIcon(icon('app'))
        self.model = example_model()
        self.current_id = 'A1'
        self.path = None
        self.saved = self.model.dumps()
        self.history = [self.model.dumps()]
        self.history_index = 0
        self.clipboard = None
        self.tree_updating = False
        self.mdi = QMdiArea()
        self.mdi.setBackground(QColor('#a9a9a9'))
        self.setCentralWidget(self.mdi)
        self.sub = QMdiSubWindow()
        self.sub.setWindowIcon(icon('root'))
        self.sub.setWindowFlags(Qt.SubWindow | Qt.CustomizeWindowHint | Qt.WindowTitleHint | Qt.WindowMinMaxButtonsHint)
        self.mdi.addSubWindow(self.sub)
        self.build_actions()
        self.build_menus()
        self.build_toolbars()
        self.build_tree()
        self.status = QLabel('Ready')
        self.statusBar().addWidget(self.status, 1)
        self.statusBar().addPermanentWidget(QLabel(' IDEF0 / DFD   |   NUM '))
        self.show_diagram(self.current_id)
        self.sub.showMaximized()
        QTimer.singleShot(0, self.view.fit)
        if startup:
            QTimer.singleShot(100, self.new)

    def action(self, title, callback, key=None, glyph=None, checkable=False):
        a = QAction(icon(glyph) if glyph else QIcon(), title, self)
        a.triggered.connect(callback)
        if key:
            a.setShortcut(QKeySequence(key))
        a.setCheckable(checkable)
        return a

    def build_actions(self):
        self.new_action = self.action('&New…', self.new, 'Ctrl+N', 'new')
        self.open_action = self.action('&Open…', self.open, 'Ctrl+O', 'open')
        self.save_action = self.action('&Save', self.save, 'Ctrl+S', 'save')
        self.save_as_action = self.action('Save &As…', lambda: self.save(True), 'Ctrl+Shift+S')
        self.undo_action = self.action('&Undo', self.undo, 'Ctrl+Z', 'undo')
        self.redo_action = self.action('&Redo', self.redo, 'Ctrl+Y', 'redo')
        self.cut_action = self.action('Cu&t', self.cut, 'Ctrl+X')
        self.copy_action = self.action('&Copy', self.copy, 'Ctrl+C')
        self.paste_action = self.action('&Paste', self.paste, 'Ctrl+V')
        self.delete_action = self.action('&Delete', self.delete, 'Delete')
        self.props_action = self.action('&Properties…', self.edit_selected, 'Alt+Return', 'props')
        self.decompose_action = self.action('&Decompose…', self.decompose, 'Ctrl+D', 'child')
        self.child_action = self.action('Go to &Child Diagram', self.decompose, 'Alt+Down', 'down')
        self.parent_action = self.action('Go to &Parent', self.go_parent, 'Alt+Up', 'up')
        self.code_action = self.action('Вставить &код…', self.code, 'Ctrl+Shift+K', 'code')
        self.fit_action = self.action('&Fit Diagram', lambda: self.view.fit(), 'Ctrl+0', 'fit')
        self.model_action = self.action('Model &Properties / Currency…', self.model_properties, glyph='cost')
        self.grid_action = self.action('&Grid', self.toggle_grid, 'Ctrl+G', 'grid', True)
        self.check_action = self.action('&Check Model', self.check_model, 'F7', 'check')
        self.print_action = self.action('&Print…', self.print_diagram, 'Ctrl+P', 'print')
        self.tool_group = QActionGroup(self)
        self.tool_actions = {}
        for key, title, shortcut in [('select', 'Pointer Tool', 'Esc'), ('activity', 'Activity Box Tool', 'B'),
                                     ('arrow', 'Arrow Tool', 'A'), ('text', 'Text Tool', 'T'),
                                     ('external', 'External Reference Tool', None), ('store', 'Data Store Tool', None)]:
            a = self.action(title, lambda checked=False, t=key: self.set_tool(t), shortcut, key, True)
            self.tool_group.addAction(a)
            self.tool_actions[key] = a
        self.tool_actions['select'].setChecked(True)

    def build_menus(self):
        bar = self.menuBar()
        f = bar.addMenu('&File')
        for a in (self.new_action, self.open_action, self.save_action, self.save_as_action):
            f.addAction(a)
        f.addSeparator()
        examples = f.addMenu('Examples')
        examples.addAction(self.action('IDEF0 — NordSec', lambda: self.open_example(False)))
        examples.addAction(self.action('DFD — NordSec', lambda: self.open_example(True)))
        export = f.addMenu('Export')
        for fmt in ('PNG', 'SVG', 'PDF'):
            export.addAction(self.action(fmt+'…', lambda checked=False, fmt=fmt: self.export(fmt)))
        export.addAction(self.action('All diagrams to PDF…', self.export_all_pdf))
        export.addAction(self.action('Costs to CSV…', self.export_costs))
        f.addAction(self.print_action)
        f.addSeparator()
        f.addAction(self.action('E&xit', self.close, 'Alt+F4'))
        edit = bar.addMenu('&Edit')
        for a in (self.undo_action, self.redo_action, self.cut_action, self.copy_action, self.paste_action, self.delete_action, self.props_action):
            edit.addAction(a)
        edit.addAction(self.action('Select All', lambda: [i.setSelected(True) for i in self.scene.nodes.values()], 'Ctrl+A'))
        view = bar.addMenu('&View')
        view.addAction(self.fit_action)
        view.addAction(self.action('Actual Size', lambda: self.view.zoom(100), 'Ctrl+1'))
        view.addAction(self.grid_action)
        view.addAction(self.action('Model Explorer', lambda: self.dock.setVisible(not self.dock.isVisible())))
        diagram = bar.addMenu('&Diagram')
        for a in (self.decompose_action, self.parent_action):
            diagram.addAction(a)
        diagram.addAction(self.action('Diagram Title…', self.rename_diagram))
        diagram.addAction(self.action('Авторазмещение', self.auto_layout, 'Ctrl+Shift+L'))
        diagram.addAction(self.action('Настройки текста…', self.text_settings))
        diagram.addAction(self.action('Reset Selected Arrow Routing', self.reset_routing))
        dictionary = bar.addMenu('D&ictionary')
        dictionary.addAction(self.action('Activities…', lambda: self.dictionary(False)))
        dictionary.addAction(self.action('Arrows…', lambda: self.dictionary(True)))
        model = bar.addMenu('&Model')
        model.addAction(self.model_action)
        model.addAction(self.check_action)
        services = bar.addMenu('&Services')
        services.addAction(self.code_action)
        tools = bar.addMenu('&Tools')
        for a in self.tool_actions.values():
            tools.addAction(a)
        window = bar.addMenu('&Window')
        window.addAction(self.action('Maximize Diagram', lambda: self.sub.showMaximized()))
        window.addAction(self.action('Restore Diagram Window', lambda: self.sub.showNormal()))
        help = bar.addMenu('&Help')
        help.addAction(self.action('Quick Reference', self.help, 'F1'))
        help.addAction(self.action('About', lambda: QMessageBox.about(self, 'Process Modeler', 'Process Modeler • Python edition\nРедактор IDEF0 и DFD по визуальным образцам AllFusion R7.\nНезависимая реализация. IDEF3 не реализован.\nФормат .bp1 не поддерживается.')))

    def toolbar(self, name):
        bar = QToolBar(name)
        bar.setIconSize(QSize(16, 16))
        bar.setMovable(True)
        self.addToolBar(bar)
        return bar

    def build_toolbars(self):
        first = self.toolbar('Drawing Tools')
        for key in ('select', 'activity', 'arrow', 'external', 'store', 'text'):
            first.addAction(self.tool_actions[key])
        first.addSeparator()
        for a in (self.decompose_action, self.undo_action, self.parent_action, self.child_action):
            first.addAction(a)
        self.addToolBarBreak()
        second = self.toolbar('Standard')
        for a in (self.new_action, self.open_action, self.save_action, self.print_action):
            second.addAction(a)
        second.addSeparator()
        second.addAction(self.model_action)
        self.zoom_box = QComboBox()
        self.zoom_box.setEditable(True)
        self.zoom_box.addItems(['50%', '75%', '100%', '104%', '125%', '150%', '200%'])
        self.zoom_box.setCurrentText('100%')
        self.zoom_box.setFixedWidth(150)
        self.zoom_box.activated.connect(self.change_zoom)
        self.zoom_box.lineEdit().returnPressed.connect(self.change_zoom)
        second.addWidget(self.zoom_box)
        second.addAction(self.action('Actual Size', lambda: self.view.zoom(100), glyph='zoom'))
        second.addAction(self.fit_action)
        second.addAction(self.check_action)
        second.addSeparator()
        second.addAction(self.action('Model Explorer', lambda: self.dock.setVisible(not self.dock.isVisible()), glyph='tree'))
        second.addAction(self.code_action)
        second.widgetForAction(self.code_action).setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBarBreak()
        third = self.toolbar('Modeling')
        for a in (self.props_action, self.model_action, self.grid_action, self.redo_action):
            third.addAction(a)

    def build_tree(self):
        self.dock = QDockWidget('Model Explorer', self)
        self.dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.tabs = QTabWidget()
        self.tabs.setTabPosition(QTabWidget.South)
        self.trees = []
        for label in ('Activities', 'Diagrams', 'Objects'):
            tree = QTreeWidget()
            tree.setHeaderHidden(True)
            tree.setIndentation(17)
            tree.setAnimated(False)
            tree.setContextMenuPolicy(Qt.CustomContextMenu)
            tree.itemDoubleClicked.connect(self.tree_activate)
            tree.itemClicked.connect(self.tree_click)
            tree.customContextMenuRequested.connect(lambda pos, t=tree: self.tree_context(t, pos))
            self.tabs.addTab(tree, label)
            self.trees.append(tree)
        self.dock.setWidget(self.tabs)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.dock)
        self.dock.setMinimumWidth(220)
        self.resizeDocks([self.dock], [245], Qt.Horizontal)

    def rebuild_tree(self):
        self.tree_updating = True
        for tree in self.trees:
            tree.clear()
        tree = self.trees[0]
        root = QTreeWidgetItem(tree, [self.model.name])
        root.setIcon(0, icon('root'))
        root.setBackground(0, QColor('#ff0000'))
        root.setForeground(0, Qt.black)
        root.setData(0, Qt.UserRole, ('model', '', ''))
        def append(diagram, parent):
            for n in diagram.nodes:
                if n.kind not in ('activity', 'process'):
                    continue
                item = QTreeWidgetItem(parent, [n.name.replace('\n', ' ')])
                item.setIcon(0, icon('process_tree' if n.kind == 'process' else 'activity_tree'))
                item.setData(0, Qt.UserRole, ('node', diagram.id, n.id))
                item.setToolTip(0, f'{diagram.id} / {n.number}: {n.name}')
                if n.child and self.model.diagram(n.child):
                    append(self.model.diagram(n.child), item)
        for d in self.model.diagrams:
            if not d.parent:
                append(d, root)
        tree.expandAll()
        for d in self.model.diagrams:
            item = QTreeWidgetItem(self.trees[1], [f'{d.id}  {d.title}'])
            item.setData(0, Qt.UserRole, ('diagram', d.id, ''))
            item.setIcon(0, icon('process_tree' if d.notation == 'DFD' else 'tree'))
            group = QTreeWidgetItem(self.trees[2], [f'{d.id}  {d.title}'])
            group.setData(0, Qt.UserRole, ('diagram', d.id, ''))
            for n in d.nodes:
                item = QTreeWidgetItem(group, [n.name.replace('\n', ' ')])
                item.setIcon(0, icon({'process': 'process_tree', 'activity': 'activity_tree', 'external': 'external', 'store': 'store'}[n.kind]))
                item.setData(0, Qt.UserRole, ('node', d.id, n.id))
            for a in d.arrows:
                item = QTreeWidgetItem(group, [a.name.replace('\n', ' ')])
                item.setIcon(0, icon('arrow'))
                item.setData(0, Qt.UserRole, ('arrow', d.id, a.id))
        self.trees[2].expandAll()
        self.tree_updating = False

    def tree_click(self, item, column=0):
        data = item.data(0, Qt.UserRole)
        if not data or self.tree_updating:
            return
        kind, diagram_id, id = data
        if kind == 'model':
            return
        if self.current_id != diagram_id:
            self.show_diagram(diagram_id)
        self.scene.clearSelection()
        obj = self.scene.nodes.get(id) if kind == 'node' else self.scene.arrows.get(id)
        if obj:
            obj.setSelected(True)

    def tree_activate(self, item, column=0):
        self.tree_click(item)
        kind, d, id = item.data(0, Qt.UserRole)
        if kind == 'node':
            n = self.model.diagram(d).node(id)
            if n.child:
                self.show_diagram(n.child)
            else:
                self.edit_properties(n)
        elif kind == 'arrow':
            self.edit_selected()
        elif kind == 'model':
            self.model_properties()

    def tree_context(self, tree, pos):
        item = tree.itemAt(pos)
        if not item:
            return
        tree.setCurrentItem(item)
        self.tree_click(item)
        self.context_menu(tree.mapToGlobal(pos))

    def show_diagram(self, id):
        d = self.model.diagram(id) or self.model.diagrams[0]
        self.current_id = d.id
        old_scene = getattr(self, 'scene', None)
        self.scene = DiagramScene(self.model, d)
        self.scene.committed.connect(self.checkpoint)
        self.scene.properties.connect(self.edit_properties)
        self.scene.tool_changed.connect(self.tool_status)
        self.view = DiagramView(self.scene)
        self.view.zoom_changed.connect(lambda value: self.zoom_box.setCurrentText(f'{value}%'))
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(lambda p: self.context_menu(self.view.mapToGlobal(p)))
        self.sub.setWidget(self.view)
        if old_scene:
            old_scene.deleteLater()
        self.scene.grid = self.grid_action.isChecked()
        self.set_tool('select')
        display_id = d.id+('D' if d.notation == 'DFD' else '')
        self.sub.setWindowTitle(f'({display_id}) {d.title} — {self.model.name}')
        self.parent_action.setEnabled(bool(d.parent))
        for key in ('external', 'store'):
            self.tool_actions[key].setEnabled(d.notation == 'DFD')
            self.tool_actions[key].setVisible(d.notation == 'DFD')
        self.tool_actions['activity'].setIcon(icon('process' if d.notation == 'DFD' else 'activity'))
        self.rebuild_tree()
        self.update_title()
        QTimer.singleShot(0, self.view.fit)

    def update_title(self):
        dirty = self.model.dumps() != self.saved
        self.setWindowTitle(f'Process Modeler — {self.model.name}' + (' *' if dirty else '') + (' — '+Path(self.path).name if self.path else ''))
        self.undo_action.setEnabled(self.history_index > 0)
        self.redo_action.setEnabled(self.history_index < len(self.history)-1)

    def checkpoint(self):
        data = self.model.dumps()
        if data != self.history[self.history_index]:
            self.history = self.history[:self.history_index+1] + [data]
            if len(self.history) > 101:
                self.history.pop(0)
            self.history_index = len(self.history)-1
        self.rebuild_tree()
        self.scene.update()
        self.update_title()

    def restore(self):
        self.model = Model.loads(self.history[self.history_index])
        self.show_diagram(self.current_id)

    def undo(self):
        if self.history_index > 0:
            self.history_index -= 1
            self.restore()

    def redo(self):
        if self.history_index < len(self.history)-1:
            self.history_index += 1
            self.restore()

    def can_discard(self):
        if self.model.dumps() == self.saved:
            return True
        answer = QMessageBox.question(self, 'Save model', 'Сохранить изменения текущей модели?', QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if answer == QMessageBox.Save:
            return self.save()
        return answer == QMessageBox.Discard

    def replace_model(self, model, path=None):
        self.model, self.path = model, path
        self.saved = model.dumps()
        self.history, self.history_index = [self.saved], 0
        self.show_diagram(model.diagrams[0].id)

    def new(self):
        dialog = NewDialog(self)
        if dialog.exec() != QDialog.Accepted:
            return
        if dialog.open.isChecked():
            self.open()
        elif self.can_discard():
            self.replace_model(new_model(dialog.name.text().strip() or 'Untitled', 'DFD' if dialog.dfd.isChecked() else 'IDEF0'))

    def open_example(self, dfd=False):
        if self.can_discard():
            if dfd:
                from .dfd_demo import example_dfd_model
                self.replace_model(example_dfd_model())
            else:
                self.replace_model(example_model())

    def open(self):
        if not self.can_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Open model', '', 'Process Modeler (*.pmjson);;All files (*)')
        if path:
            try:
                model = Model.loads(Path(path).read_text(encoding='utf-8-sig'))
                self.replace_model(model, path)
            except (OSError, ValueError, KeyError, TypeError) as e:
                QMessageBox.critical(self, 'Open error', str(e))

    def save(self, save_as=False):
        path = self.path
        if not path or save_as:
            path, _ = QFileDialog.getSaveFileName(self, 'Save model', path or self.model.name+'.pmjson', 'Process Modeler (*.pmjson)')
        if not path:
            return False
        try:
            self.model.save(path)
            self.path, self.saved = path, self.model.dumps()
            self.update_title()
            self.status.setText('Model saved: '+str(path))
            return True
        except (OSError, ValueError) as e:
            QMessageBox.critical(self, 'Save error', str(e))
            return False

    def selected_objects(self):
        result = []
        for item in self.scene.selectedItems():
            obj = item.node if isinstance(item, NodeItem) else item.arrow if isinstance(item, (ArrowItem, LabelItem)) else item.note if isinstance(item, NoteItem) else None
            if obj is not None and obj not in result:
                result.append(obj)
        return result

    def edit_selected(self):
        objects = self.selected_objects()
        if objects:
            self.edit_properties(objects[0])
        else:
            self.status.setText('Выделите блок или стрелку; двойной щелчок открывает свойства.')

    def edit_properties(self, obj):
        if isinstance(obj, dict):
            text, ok = QInputDialog.getMultiLineText(self, 'Text', 'Текст примечания:', obj['text'])
            if ok:
                obj['text'] = text
                self.scene.reload()
                self.checkpoint()
            return
        dialog = PropertiesDialog(obj, self.model, self)
        if dialog.exec() == QDialog.Accepted:
            self.scene.reload()
            self.checkpoint()

    def text_settings(self):
        if TextSettingsDialog(self.model, self.scene.diagram.id, self).exec() == QDialog.Accepted:
            self.scene.reload()
            self.checkpoint()

    def auto_layout(self):
        from copy import deepcopy
        from .layout import layout_model
        candidate = deepcopy(self.model)
        try:
            layout_model(candidate, {self.scene.diagram.id}, force=True)
        except ValueError as e:
            QMessageBox.warning(self, 'Авторазмещение', str(e))
            return
        self.model.accept_edits(candidate)
        self.scene.reload()
        self.checkpoint()

    def model_properties(self):
        if ModelDialog(self.model, self).exec() == QDialog.Accepted:
            self.scene.update()
            self.checkpoint()

    def decompose(self):
        n = next((o for o in self.selected_objects() if isinstance(o, Node) and o.kind in ('activity', 'process')), None)
        if n is None:
            self.status.setText('Выделите блок работы для декомпозиции.')
            return
        if n.child:
            self.show_diagram(n.child)
            return
        dialog = DecomposeDialog(self.scene.diagram.notation, self)
        if dialog.exec() == QDialog.Accepted:
            child = self.model.decompose(self.scene.diagram, n, dialog.count.value(), dialog.notation.currentText())
            self.checkpoint()
            self.show_diagram(child.id)

    def go_parent(self):
        if self.scene.diagram.parent:
            self.show_diagram(self.scene.diagram.parent)

    def code(self):
        dialog = CodeDialog(self.model, self)
        if dialog.exec() == QDialog.Accepted:
            self.model = dialog.result_model
            self.path = None
            self.show_diagram(self.model.diagrams[0].id)
            self.checkpoint()

    def set_tool(self, key):
        actual = 'process' if key == 'activity' and self.scene.diagram.notation == 'DFD' else key
        self.scene.set_tool(actual)
        self.tool_actions[key].setChecked(True)
        self.view.setDragMode(DiagramView.RubberBandDrag if key == 'select' else DiagramView.NoDrag)
        self.view.viewport().setCursor(Qt.ArrowCursor if key == 'select' else Qt.CrossCursor)

    def tool_status(self, tool):
        messages = {'select': 'Ready — перемещение мышью; двойной щелчок: свойства; Ctrl+колесо: масштаб.',
                    'arrow': 'Arrow Tool — наведите на границу листа или сторону блока и щёлкните по подсветке.',
                    'arrow_end': 'Arrow Tool — щёлкните по подсвеченной стороне блока или границе листа. Esc: отмена.',
                    'text': 'Text Tool — щёлкните на листе для добавления примечания.'}
        self.status.setText(messages.get(tool, 'Box Tool — щёлкните на листе для добавления блока. Esc: указатель.'))
        if tool == 'select':
            self.tool_actions['select'].setChecked(True)
            self.view.setDragMode(DiagramView.RubberBandDrag)
            self.view.viewport().setCursor(Qt.ArrowCursor)

    def change_zoom(self):
        try:
            self.view.zoom(max(25, min(300, float(self.zoom_box.currentText().strip('% ')))))
        except ValueError:
            self.zoom_box.setCurrentText(f'{self.view.transform().m11()*100:.0f}%')

    def toggle_grid(self):
        self.scene.grid = self.grid_action.isChecked()
        self.scene.update()

    def rename_diagram(self):
        title, ok = QInputDialog.getText(self, 'Diagram Title', 'Title:', text=self.scene.diagram.title)
        if ok and title.strip():
            self.scene.diagram.title = title.strip()
            self.sub.setWindowTitle(f'({self.current_id}{"D" if self.scene.diagram.notation == "DFD" else ""}) {title}')
            self.checkpoint()

    def reset_routing(self):
        for obj in self.selected_objects():
            if isinstance(obj, Arrow):
                obj.via, obj.label = [], None
        self.scene.reload()
        self.checkpoint()

    def copy(self):
        objects = self.selected_objects()
        nodes = [copy.deepcopy(o) for o in objects if isinstance(o, Node)]
        ids = {n.id for n in nodes}
        arrows = [copy.deepcopy(a) for a in self.scene.diagram.arrows if a in objects or a.source.node in ids and a.target.node in ids]
        notes = [copy.deepcopy(o) for o in objects if isinstance(o, dict)]
        if nodes or arrows or notes:
            self.clipboard = (nodes, arrows, notes)
            self.status.setText(f'Copied: {len(nodes)} blocks, {len(arrows)} arrows')

    def cut(self):
        self.copy()
        self.delete()

    def paste(self):
        if not self.clipboard:
            return
        nodes, arrows, notes = copy.deepcopy(self.clipboard)
        mapping = {n.id: uid() for n in nodes}
        arrow_mapping = {a.id: uid() for a in arrows}
        d = self.scene.diagram
        for n in nodes:
            n.id, n.child = mapping[n.id], ''
            n.x, n.y = min(1170-n.w, n.x+25), min(750-n.h, n.y+25)
            n.number = next_number(d, n.kind)
            d.nodes.append(n)
        for a in arrows:
            a.id = arrow_mapping[a.id]
            for e in (a.source, a.target):
                if e.junction:
                    if e.junction in arrow_mapping:
                        e.junction = arrow_mapping[e.junction]
                    elif e.junction not in {other.id for other in d.arrows}:
                        e.junction = ''
                if e.node in mapping:
                    e.node = mapping[e.node]
                elif e.node and not d.node(e.node):
                    e.node = ''
                e.x, e.y = e.x+25, e.y+25
            a.via = [[x+25, y+25] for x, y in a.via]
            if a.label:
                a.label = [a.label[0]+25, a.label[1]+25]
            d.arrows.append(a)
        for note in notes:
            note['x'], note['y'] = note['x']+25, note['y']+25
            d.notes.append(note)
        self.scene.reload()
        for n in nodes:
            self.scene.nodes[n.id].setSelected(True)
        self.checkpoint()

    def delete(self):
        objects = self.selected_objects()
        if not objects:
            return
        nodes = [o for o in objects if isinstance(o, Node)]
        if any(n.child for n in nodes) and QMessageBox.question(self, 'Delete decomposition', 'Удалить выбранные блоки вместе с дочерними диаграммами?') != QMessageBox.Yes:
            return
        def remove_child(id):
            d = self.model.diagram(id)
            if d:
                for n in d.nodes:
                    if n.child:
                        remove_child(n.child)
                self.model.diagrams.remove(d)
        for n in nodes:
            if n.child:
                remove_child(n.child)
        ids = {n.id for n in nodes}
        d = self.scene.diagram
        d.nodes = [n for n in d.nodes if n not in nodes]
        d.notes = [n for n in d.notes if n not in objects]
        d.arrows = [a for a in d.arrows if a not in objects and a.source.node not in ids and a.target.node not in ids]
        while True:
            arrow_ids = {a.id for a in d.arrows}
            kept = [a for a in d.arrows if all(not e.junction or e.junction in arrow_ids for e in (a.source, a.target))]
            if len(kept) == len(d.arrows):
                break
            d.arrows = kept
        self.scene.reload()
        self.checkpoint()

    def context_menu(self, pos):
        menu = QMenu(self)
        for a in (self.decompose_action, self.props_action, self.model_action):
            menu.addAction(a)
        menu.addSeparator()
        for a in (self.cut_action, self.copy_action, self.paste_action, self.delete_action):
            menu.addAction(a)
        menu.addSeparator()
        menu.addAction(self.action('Reset Arrow Routing', self.reset_routing))
        menu.exec(pos)

    def dictionary(self, arrows=False):
        dialog = QDialog(self)
        dialog.setWindowTitle('Arrow Dictionary' if arrows else 'Activity Dictionary')
        dialog.resize(850, 500)
        layout = QVBoxLayout(dialog)
        table = QTableWidget()
        rows = [(d, o) for d in self.model.diagrams for o in (d.arrows if arrows else d.nodes)]
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(['Diagram', 'Name', 'Definition'])
        table.setRowCount(len(rows))
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        for i, (d, o) in enumerate(rows):
            for j, val in enumerate((d.id, o.name, o.definition)):
                table.setItem(i, j, QTableWidgetItem(val))
        table.setColumnWidth(0, 90)
        table.setColumnWidth(1, 360)
        table.horizontalHeader().setStretchLastSection(True)
        def activate(row, column):
            d, o = rows[row]
            dialog.accept()
            self.show_diagram(d.id)
            self.edit_properties(o)
        table.cellDoubleClicked.connect(activate)
        layout.addWidget(QLabel('Двойной щелчок — перейти к элементу и изменить свойства.'))
        layout.addWidget(table)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def check_model(self):
        messages = []
        for d in self.model.diagrams:
            if not d.nodes:
                messages.append(f'{d.id}: нет блоков.')
            if d.notation == 'IDEF0' and d.id != 'A-0' and not 3 <= len(d.nodes) <= 6:
                messages.append(f'{d.id}: для IDEF0 обычно используют 3–6 работ на уровне декомпозиции.')
            for n in d.nodes:
                if not any(a.source.node == n.id or a.target.node == n.id for a in d.arrows):
                    messages.append(f'{d.id} / {n.number}: блок без стрелок — {n.name}.')
            for a in d.arrows:
                if not a.name.strip():
                    messages.append(f'{d.id}: стрелка без названия.')
        try:
            self.model.validate()
        except ValueError as e:
            messages.insert(0, str(e))
        QMessageBox.information(self, 'Model Check', '\n'.join(messages) or 'Ошибок структуры не найдено. Все блоки связаны стрелками.\nПроверка не заменяет экспертную проверку методологии.')

    def render_scene(self, painter, target, scene=None):
        scene = scene or self.scene
        selection = scene.selectedItems()
        scene.clearSelection()
        scene.exporting = True
        try:
            scene.render(painter, target, QRectF(0, 0, 1200, 840), Qt.KeepAspectRatio)
        finally:
            scene.exporting = False
            for item in selection:
                item.setSelected(True)

    def export(self, fmt):
        path, _ = QFileDialog.getSaveFileName(self, 'Export '+fmt, self.current_id+'.'+fmt.lower(), f'{fmt} (*.{fmt.lower()})')
        if not path:
            return
        try:
            if fmt == 'PNG':
                image = QImage(2400, 1680, QImage.Format_ARGB32)
                image.fill(Qt.white)
                painter = QPainter(image)
                self.render_scene(painter, QRectF(0, 0, 2400, 1680))
                painter.end()
                if not image.save(path):
                    raise OSError('Не удалось сохранить PNG.')
            elif fmt == 'SVG':
                svg = QSvgGenerator()
                svg.setFileName(path)
                svg.setSize(QSize(1200, 840))
                svg.setViewBox(QRectF(0, 0, 1200, 840))
                svg.setTitle(self.scene.diagram.title)
                painter = QPainter(svg)
                if not painter.isActive():
                    raise OSError('Не удалось открыть SVG для записи.')
                self.render_scene(painter, QRectF(0, 0, 1200, 840))
                painter.end()
            else:
                self.write_pdf(path, False)
            self.status.setText('Exported: '+path)
        except (OSError, ValueError) as e:
            QMessageBox.critical(self, 'Export error', str(e))

    def printer(self):
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPageSize(QPageSize(QPageSize.A4))
        printer.setPageOrientation(QPageLayout.Landscape)
        return printer

    def write_pdf(self, path, all_diagrams=False):
        printer = self.printer()
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(path)
        painter = QPainter(printer)
        if not painter.isActive():
            raise OSError('Не удалось открыть PDF для записи.')
        try:
            diagrams = self.model.diagrams if all_diagrams else [self.scene.diagram]
            for i, d in enumerate(diagrams):
                if i:
                    printer.newPage()
                scene = DiagramScene(self.model, d)
                self.render_scene(painter, QRectF(printer.pageRect(QPrinter.DevicePixel)), scene)
                scene.deleteLater()
        finally:
            painter.end()

    def export_all_pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, 'All Diagrams PDF', self.model.name+'.pdf', 'PDF (*.pdf)')
        if path:
            try:
                self.write_pdf(path, True)
                self.status.setText('Exported: '+path)
            except OSError as e:
                QMessageBox.critical(self, 'Export error', str(e))

    def print_diagram(self):
        printer = self.printer()
        if QPrintDialog(printer, self).exec() == QDialog.Accepted:
            painter = QPainter(printer)
            if painter.isActive():
                self.render_scene(painter, QRectF(printer.pageRect(QPrinter.DevicePixel)))
                painter.end()

    def export_costs(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Export Costs', 'costs.csv', 'CSV (*.csv)')
        if path:
            try:
                with open(path, 'w', encoding='utf-8-sig', newline='') as f:
                    writer = csv.writer(f, delimiter=';')
                    writer.writerow(['Diagram', 'Number', 'Activity', 'Unit cost', 'Frequency', 'Total', 'Currency', 'Hours'])
                    for d in self.model.diagrams:
                        for n in d.nodes:
                            name = "'"+n.name if n.name.lstrip().startswith(('=', '+', '-', '@')) else n.name
                            writer.writerow([d.id, n.number, name, n.cost, n.frequency, self.model.total(n), self.model.currency, n.duration])
                self.status.setText('Costs exported: '+path)
            except OSError as e:
                QMessageBox.critical(self, 'Export error', str(e))

    def help(self):
        QMessageBox.information(self, 'Quick Reference',
            'B — блок; A — стрелка; T — примечание; Esc — указатель.\n'
            'Стрелка: щелчок по стороне исходного блока, затем по стороне целевого.\n'
            'Свободный щелчок создаёт конец стрелки на листе.\n\n'
            'Блоки и подписи стрелок перемещаются мышью.\n'
            'Выделите блок и тяните правый нижний угол, чтобы изменить размер.\n'
            'Выделите стрелку: квадраты на сегментах меняют её маршрут, крайние — привязки.\n'
            'Двойной щелчок — свойства, включая стоимость.\n\n'
            'Ctrl+D — декомпозиция; Alt+↑ — родитель; дерево — переходы.\n'
            'Model → Properties / Currency — валюта и отображение стоимости.\n'
            'Ctrl+Shift+K — вставить код; Ctrl+Z / Ctrl+Y — отменить / повторить.\n'
            'Ctrl+колесо — масштаб; Ctrl+0 — вписать лист.\n\n'
            'Сохранение .pmjson; экспорт PNG, SVG, PDF и стоимости CSV.\n'
            'Совместимость с .bp1 и полный PlantUML не реализованы. IDEF3 исключён.')

    def closeEvent(self, e):
        if self.can_discard():
            e.accept()
        else:
            e.ignore()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('VibeFusion')
    app.setApplicationVersion('0.2.0')
    app.setOrganizationName('BeetleEve')
    app.setStyle('Windows')
    app.setFont(QFont('Tahoma', 9))
    palette = app.palette()
    palette.setColor(palette.ColorRole.Window, QColor('#efefef'))
    palette.setColor(palette.ColorRole.Button, QColor('#efefef'))
    palette.setColor(palette.ColorRole.Base, Qt.white)
    palette.setColor(palette.ColorRole.Text, Qt.black)
    palette.setColor(palette.ColorRole.WindowText, Qt.black)
    palette.setColor(palette.ColorRole.ButtonText, Qt.black)
    palette.setColor(palette.ColorRole.Highlight, QColor('#0078d7'))
    palette.setColor(palette.ColorRole.HighlightedText, Qt.white)
    app.setPalette(palette)
    window = MainWindow(startup='--demo' not in sys.argv and len(sys.argv) < 2)
    if '--smoke-test' in sys.argv:
        from .smoke import run
        index = sys.argv.index('--smoke-test')
        report_path = Path(sys.argv[index+1]) if len(sys.argv) > index+1 else Path('VibeFusion-smoke.json')
        sys.exit(run(window, report_path))
    if len(sys.argv) > 1 and not sys.argv[1].startswith('--'):
        try:
            path = Path(sys.argv[1])
            window.replace_model(Model.loads(path.read_text(encoding='utf-8-sig')), str(path))
        except (OSError, ValueError, KeyError, TypeError) as e:
            QMessageBox.critical(window, 'Open error', str(e))
    window.showMaximized()
    sys.exit(app.exec())
