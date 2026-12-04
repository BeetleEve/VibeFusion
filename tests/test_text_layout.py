import copy
import unittest
from unittest.mock import patch
from PySide6.QtCore import QRectF
from PySide6.QtWidgets import QDialog
from test_modeler import APP
from process_modeler import dsl
from process_modeler.model import Model, Diagram, Node, Arrow, Endpoint, new_model, text_style
from process_modeler.dialogs import PropertiesDialog, TextSettingsDialog
from process_modeler.graphics import DiagramScene, LabelItem, NoteItem
from process_modeler.layout import AREA, layout_model, segment_hits
from process_modeler.typography import metrics, text_height, longest_word
from process_modeler.geometry import route
from process_modeler.app import MainWindow


def small_model():
    m = new_model('Проект')
    d = m.diagrams[0]
    d.nodes[0].name = 'Обработать запрос'
    d.arrows = [Arrow('flow', 'Данные\nзаявки', Endpoint(x=20, y=410, boundary='left'), Endpoint('A0', 'left'))]
    d.notes = [dict(text='Заметка', x=40, y=140)]
    other = copy.deepcopy(d)
    other.id, other.parent = 'A0', 'A-0'
    other.arrows[0].name = 'Данные заявки'
    other.arrows.append(Arrow('other', 'Дополнительные данные заявки', Endpoint(x=1180, y=620), Endpoint('A0', 'bottom')))
    m.diagrams.append(other)
    return m


class TextAndLayoutTests(unittest.TestCase):
    def test_oversized_import_is_allowed_and_preserves_original_geometry(self):
        from process_modeler.dialogs import CodeDialog
        code = '@startdfd\ndiagram A-0 "Large"\nprocess "'+('Длинноеслово'*50)+'" as P at 1500,950 size 800,500\n@end'
        raw = dsl.parse(code, auto_layout=False)
        result = dsl.parse(code)
        self.assertEqual(result.dumps(), raw.dumps())
        dialog = CodeDialog(new_model())
        dialog.editor.setPlainText(code)
        dialog.apply()
        self.assertEqual(dialog.result(), QDialog.Accepted)
        self.assertEqual(dialog.result_model.dumps(), raw.dumps())
        self.assertIn('Вставка разрешена', dialog.message.text())

    def test_scopes_apply_all_text_without_changing_content_or_lines(self):
        for scope in ('element', 'page', 'model'):
            m = small_model()
            before = m.diagrams[1].__dict__.copy()
            style = dict(font_family='Tahoma', font_size=16, font_bold=True, font_italic=True, text_color='#224466')
            m.apply_text_style(style, scope, 'A-0', m.diagrams[0].nodes[0])
            self.assertEqual(text_style(m.diagrams[0].nodes[0]), style)
            if scope == 'element':
                self.assertEqual(m.diagrams[0].arrows[0].font_size, 14)
            else:
                for d in m.diagrams if scope == 'model' else m.diagrams[:1]:
                    for o in [d, *d.nodes, *d.arrows, *d.notes]:
                        self.assertEqual(text_style(o), style)
            if scope != 'model':
                self.assertEqual(m.diagrams[1].__dict__, before)
            self.assertEqual(m.diagrams[0].nodes[0].color, '#000000')
            self.assertEqual(m.diagrams[0].arrows[0].name, 'Данные\nзаявки')
            self.assertEqual(Model.loads(m.dumps()).dumps(), m.dumps())

    def test_rename_checkbox_changes_exact_names_through_model_and_can_cancel(self):
        for checked in (False, True):
            m = small_model()
            a = m.diagrams[0].arrows[0]
            dialog = PropertiesDialog(a, m)
            original = m.dumps()
            dialog.name.setPlainText('Новый поток')
            dialog.rename_all.setChecked(checked)
            self.assertEqual(m.dumps(), original)
            dialog.accept()
            self.assertEqual(dialog.result(), QDialog.Accepted)
            self.assertEqual(a.name, 'Новый поток')
            self.assertEqual(m.diagrams[1].arrows[0].name, 'Новый поток' if checked else 'Данные заявки')
            self.assertEqual(m.diagrams[1].arrows[1].name, 'Дополнительные данные заявки')
        dialog = PropertiesDialog(a, m)
        original = m.dumps()
        dialog.name.setPlainText('Отменённое')
        dialog.rename_all.setChecked(True)
        dialog.reject()
        self.assertEqual(m.dumps(), original)

    def test_global_dialog_rendering_and_undo(self):
        w = MainWindow(False)
        w.replace_model(small_model())
        old = w.model.dumps()
        dialog = TextSettingsDialog(w.model, 'A-0')
        dialog.font.scope.setCurrentIndex(1)
        dialog.font.size.setValue(16)
        dialog.font.bold.setChecked(True)
        dialog.font.italic.setChecked(True)
        dialog.font.color = '#125634'
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.Accepted)
        w.scene.reload()
        w.checkpoint()
        edited = w.model.dumps()
        self.assertTrue(all(d.font_bold for d in w.model.diagrams))
        label = next(i for i in w.scene.items() if isinstance(i, LabelItem))
        note = next(i for i in w.scene.items() if isinstance(i, NoteItem))
        for item in (label, note):
            self.assertTrue(item.font().bold())
            self.assertTrue(item.font().italic())
            self.assertEqual(item.defaultTextColor().name(), '#125634')
        w.undo()
        self.assertEqual(w.model.dumps(), old)
        w.redo()
        self.assertEqual(w.model.dumps(), edited)
        w.saved = w.model.dumps()
        w.close()

    def test_properties_scope_page_and_cost_only_preserves_layout(self):
        m = small_model()
        d = m.diagrams[0]
        n = d.nodes[0]
        dialog = PropertiesDialog(n, m)
        dialog.font.scope.setCurrentIndex(1)
        dialog.font.size.setValue(15)
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.Accepted)
        self.assertTrue(all(text_style(o)['font_size'] == 15 for o in [d, *d.nodes, *d.arrows, *d.notes]))
        self.assertEqual(m.diagrams[1].font_size, 14)
        before = [(a.via, a.label) for a in d.arrows]
        coordinates = [(n.x, n.y, n.w, n.h) for n in d.nodes]
        dialog = PropertiesDialog(n, m)
        dialog.cost.setValue(20)
        dialog.accept()
        self.assertEqual(before, [(a.via, a.label) for a in d.arrows])
        self.assertEqual(coordinates, [(n.x, n.y, n.w, n.h) for n in d.nodes])

    def test_large_reference_models_import_without_text_collisions(self):
        from process_modeler.demo import example_model
        from process_modeler.dfd_demo import example_dfd_model
        for factory in (example_model, example_dfd_model):
            m = dsl.parse(dsl.dump(factory()))
            for d in m.diagrams:
                scene = DiagramScene(m, d)
                texts = [i.sceneBoundingRect() for i in scene.items() if isinstance(i, (LabelItem, NoteItem)) and i.toPlainText().strip()]
                nodes = [QRectF(n.x, n.y, n.w, n.h) for n in d.nodes]
                for i, rect in enumerate(texts):
                    self.assertTrue(AREA.contains(rect), (d.id, i, rect))
                    self.assertFalse(any(rect.intersects(r) for r in texts[:i]+nodes), (d.id, i, rect))

    def test_import_moves_offpage_blocks_and_sizes_long_words(self):
        for count in (1, 6, 9):
            code = '@startdfd\ndiagram A-0 "Тест"\n'+'\n'.join(
                f'process "Обработать информационный запрос {i}" as P{i} at {1300+i*10},950 size 800,500'
                for i in range(count))+'\n@enddfd'
            m = dsl.parse(code)
            rects = []
            for n in m.diagrams[0].nodes:
                rect = QRectF(n.x, n.y, n.w, n.h)
                self.assertTrue(AREA.contains(rect))
                self.assertFalse(any(rect.intersects(r) for r in rects))
                rects.append(rect)
                self.assertGreaterEqual(n.w-20, longest_word(n.name, metrics(n)))
                self.assertGreaterEqual(n.h, text_height(n.name, n, n.w-20)+38)

    def test_import_labels_avoid_each_other_blocks_notes_and_page_edges(self):
        code = '''@startdfd
diagram A-0 "Система"
process "Приём и регистрация вещей" as P1 at 220,250
process "Хранение и распределение вещей" as P2 at 650,460
note "Цель: обработка входящих запросов" at 30,130
left(20,290) --> P1.left : "Запрос на размещение вещи"
P1.right --> P2.left : "Сведения о принятых вещах"
P2.right --> right(1180,510) : "Подтверждение регистрации вещи"
P2.top --> P1.bottom : "Результат проверки состояния вещи"
@enddfd'''
        m = dsl.parse(code)
        d = m.diagrams[0]
        scene = DiagramScene(m, d)
        labels = [i.sceneBoundingRect() for i in scene.items() if isinstance(i, (LabelItem, NoteItem)) and i.toPlainText().strip()]
        nodes = [QRectF(n.x, n.y, n.w, n.h) for n in d.nodes]
        for i, rect in enumerate(labels):
            self.assertTrue(AREA.contains(rect), (i, rect))
            self.assertFalse(any(rect.intersects(r) for r in labels[:i]+nodes), (i, rect))

    def test_routes_go_around_unrelated_blocks(self):
        m = dsl.parse('''@startdfd
diagram A-0 "Routing"
process "Left" as L at 100,330 size 150,100
process "Middle" as M at 480,300 size 200,180
process "Right" as R at 900,330 size 150,100
L.right --> R.left : "Payload"
@enddfd''')
        d = m.diagrams[0]
        scene = DiagramScene(m, d)
        pts = route(scene, d.arrows[0])
        middle = d.node('M')
        self.assertFalse(any(segment_hits(a, b, QRectF(middle.x, middle.y, middle.w, middle.h)) for a, b in zip(pts, pts[1:])))

    def test_text_settings_allow_overflow_without_moving_elements(self):
        m = small_model()
        m.diagrams[0].nodes[0].name = 'ОченьДлинноеНеразрывноеСлово'*20
        coordinates = [(n.x, n.y, n.w, n.h) for d in m.diagrams for n in d.nodes]
        for dialog in (TextSettingsDialog(m, 'A-0'), PropertiesDialog(m.diagrams[0].nodes[0], m)):
            dialog.font.size.setValue(30)
            with patch('process_modeler.dialogs.QMessageBox.warning') as warning:
                dialog.accept()
            self.assertFalse(warning.called)
            self.assertEqual(dialog.result(), QDialog.Accepted)
        self.assertEqual(coordinates, [(n.x, n.y, n.w, n.h) for d in m.diagrams for n in d.nodes])

    def test_raw_parse_preserves_coordinates_when_explicitly_requested(self):
        code = '@startidef0\ndiagram A-0 "Raw"\nactivity "Work" as P at 1500,1200\n@endidef0'
        self.assertEqual(dsl.parse(code, auto_layout=False).diagrams[0].nodes[0].x, 1500)
        self.assertLess(dsl.parse(code).diagrams[0].nodes[0].x, 1200)
