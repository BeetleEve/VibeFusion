import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
from pathlib import Path
import unittest

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtTest import QTest
from PySide6.QtGui import QFontDatabase, QTextOption

from process_modeler.model import Model, Node, Arrow, Endpoint, new_model
from process_modeler import dsl
from process_modeler.app import MainWindow
from process_modeler.graphics import point, route, NoteItem
from process_modeler.demo import example_model
from process_modeler.dialogs import CodeDialog, ModelDialog, PropertiesDialog

APP = QApplication.instance() or QApplication([])
APP.setStyle('Windows')
if os.name == 'nt':
    for filename in ('arial.ttf', 'arialbd.ttf', 'tahoma.ttf'):
        QFontDatabase.addApplicationFont(str(Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts'/filename))


class ModelTests(unittest.TestCase):
    def test_examples_roundtrip_and_cost_rollup(self):
        for source in (dsl.EXAMPLE_IDEF0, dsl.EXAMPLE_DFD):
            m = dsl.parse(source)
            self.assertEqual(Model.loads(m.dumps()).dumps(), m.dumps())
            m2 = dsl.parse(dsl.dump(m))
            self.assertEqual([len(d.nodes) for d in m.diagrams], [len(d.nodes) for d in m2.diagrams])
            self.assertEqual([n.name for d in m.diagrams for n in d.nodes], [n.name for d in m2.diagrams for n in d.nodes])
        m = dsl.parse(dsl.EXAMPLE_IDEF0)
        self.assertEqual(m.total(m.diagrams[0].nodes[0]), 1200)
        m.diagrams[1].nodes[0].frequency = 3
        self.assertEqual(m.total(m.diagrams[0].nodes[0]), 2200)

    def test_decomposition_numbering_and_inherited_icom(self):
        m = dsl.parse(dsl.EXAMPLE_IDEF0)
        n = m.diagram('A0').nodes[0]
        d = m.decompose(m.diagram('A0'), n, 8)
        self.assertEqual(d.id, 'A1')
        self.assertEqual(n.child, 'A1')
        self.assertEqual(len(d.nodes), 8)
        self.assertIn('Принесённые вещи', [a.name for a in d.arrows])
        self.assertTrue(all(0 <= n.x <= 1200-n.w and 125 <= n.y <= 770-n.h for n in d.nodes))
        m.validate()

    def test_parser_error_has_line(self):
        with self.assertRaisesRegex(ValueError, 'Строка 3'):
            dsl.parse('@startidef0\ndiagram A-0 "Test"\nA1 --> A2 : "Missing"')
        with self.assertRaises(ValueError):
            dsl.parse('@startidef0\ndiagram A-0 "Test"\nactivity "Run code" as A0 cost -1')

    def test_save_is_complete_and_cycle_rejected(self):
        m = dsl.parse(dsl.EXAMPLE_IDEF0)
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/'model.pmjson'
            m.save(p)
            self.assertEqual(Model.loads(p.read_text(encoding='utf-8')).dumps(), m.dumps())
            self.assertFalse(p.with_suffix('.pmjson.tmp').exists())
        m.diagrams[0].parent = 'A0'
        with self.assertRaisesRegex(ValueError, 'Циклическая'):
            m.validate()

    def test_text_roundtrip_preserves_branches_bends_and_notes(self):
        m = example_model()
        d = m.diagram('A1')
        d.notes.append({'text': 'Заметка', 'x': 50, 'y': 650})
        result = dsl.parse(dsl.dump(m), auto_layout=False)
        self.assertEqual(len(result.diagrams), 5)
        for a, b in zip(d.arrows, result.diagram('A1').arrows):
            self.assertEqual(a.id, b.id)
            self.assertEqual(a.via, b.via)
            self.assertEqual(a.label, b.label)
            self.assertEqual(a.source.junction, b.source.junction)
        self.assertEqual(d.notes, result.diagram('A1').notes)

    def test_bad_file_is_rejected_before_rendering(self):
        import json
        for value in (None, {}, {'format': 'process-modeler', 'version': 1, 'diagrams': [None]}):
            with self.assertRaises(ValueError):
                Model.loads(json.dumps(value))
        data = json.loads(new_model().dumps())
        data['diagrams'][0]['notes'] = [{'x': None, 'y': 10, 'text': 'bad'}]
        with self.assertRaises(ValueError):
            Model.loads(json.dumps(data))

    def test_old_model_font_defaults_migrate_without_changing_content(self):
        import json
        data = json.loads(new_model('Сохранённая модель').dumps())
        data.pop('rendering')
        data['diagrams'][0]['nodes'][0]['font_size'] = 17
        model = Model.loads(json.dumps(data))
        self.assertEqual(model.diagrams[0].nodes[0].font_size, 20)
        self.assertEqual(model.name, 'Сохранённая модель')


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.w = MainWindow(False)
        self.w.replace_model(dsl.parse(dsl.EXAMPLE_IDEF0))
        self.w.show_diagram('A0')
        self.w.resize(1280, 900)
        self.w.show()
        APP.processEvents()
        self.w.view.fit()
        APP.processEvents()

    def tearDown(self):
        self.w.saved = self.w.model.dumps()
        self.w.close()
        APP.processEvents()

    def drag(self, start, end):
        viewport = self.w.view.viewport()
        QTest.mousePress(viewport, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(viewport, end, 35)
        QTest.mouseRelease(viewport, Qt.LeftButton, Qt.NoModifier, end)
        APP.processEvents()

    def test_mouse_drag_anchor_and_undo_redo(self):
        n = self.w.scene.diagram.nodes[0]
        old = (n.x, n.y)
        arrow = self.w.scene.diagram.arrows[0]
        before = point(self.w.scene, arrow.target)
        start = self.w.view.mapFromScene(QPointF(n.x+n.w/2, n.y+n.h/2))
        self.drag(start, start+QPoint(35, 25))
        self.assertNotEqual((n.x, n.y), old)
        after = point(self.w.scene, arrow.target)
        self.assertEqual(round(after.x()-before.x()), round(n.x-old[0]))
        moved = (n.x, n.y)
        self.w.undo()
        self.assertEqual((self.w.scene.diagram.nodes[0].x, self.w.scene.diagram.nodes[0].y), old)
        self.w.redo()
        self.assertEqual((self.w.scene.diagram.nodes[0].x, self.w.scene.diagram.nodes[0].y), moved)

    def test_resize_all_edges_and_corners_keeps_opposite_edges_fixed(self):
        for edges in ('l', 'r', 't', 'b', 'lt', 'rt', 'lb', 'rb'):
            with self.subTest(edges=edges):
                model = new_model()
                n = model.diagrams[0].nodes[0]
                n.x, n.y, n.w, n.h = 300, 300, 240, 140
                self.w.replace_model(model)
                self.w.scene.nodes[n.id].setSelected(True)
                APP.processEvents()
                x = n.x if 'l' in edges else n.x+n.w if 'r' in edges else n.x+n.w/2
                y = n.y if 't' in edges else n.y+n.h if 'b' in edges else n.y+n.h/2
                start = self.w.view.mapFromScene(QPointF(x, y))
                self.drag(start, start+QPoint(-25 if 'l' in edges else 25 if 'r' in edges else 0,
                                              -20 if 't' in edges else 20 if 'b' in edges else 0))
                self.assertGreater(n.w, 240) if any(e in edges for e in 'lr') else self.assertEqual(n.w, 240)
                self.assertGreater(n.h, 140) if any(e in edges for e in 'tb') else self.assertEqual(n.h, 140)
                self.assertEqual(n.x+n.w, 540) if 'l' in edges else self.assertEqual(n.x, 300)
                self.assertEqual(n.y+n.h, 440) if 't' in edges else self.assertEqual(n.y, 300)
                changed = (n.x, n.y, n.w, n.h)
                self.w.undo()
                restored = self.w.scene.diagram.nodes[0]
                self.assertEqual((restored.x, restored.y, restored.w, restored.h), (300, 300, 240, 140))
                self.w.redo()
                restored = self.w.scene.diagram.nodes[0]
                self.assertEqual((restored.x, restored.y, restored.w, restored.h), changed)

    def test_canvas_outside_page_matches_paper(self):
        from process_modeler.graphics import PAPER
        self.w.view.zoom(25)
        APP.processEvents()
        image = self.w.view.viewport().grab().toImage()
        self.assertEqual(image.pixelColor(image.width()-20, image.height()-20).name(), PAPER.name())

    def test_resize_and_label_drag(self):
        n = self.w.scene.diagram.nodes[0]
        self.w.scene.nodes[n.id].setSelected(True)
        old = n.w
        corner = self.w.view.mapFromScene(QPointF(n.x+n.w, n.y+n.h))
        self.drag(corner, corner+QPoint(35, 20))
        self.assertGreater(n.w, old)
        label = list(self.w.scene.arrows.values())[1].label
        start = self.w.view.mapFromScene(label.mapToScene(label.boundingRect().center()))
        self.drag(start, start+QPoint(25, 30))
        self.assertIsNotNone(label.arrow.label)

    def test_draw_blocks_and_arrow_with_mouse(self):
        self.w.replace_model(new_model('Test'))
        APP.processEvents()
        self.w.set_tool('activity')
        p = self.w.view.mapFromScene(QPointF(90, 150))
        QTest.mouseClick(self.w.view.viewport(), Qt.LeftButton, Qt.NoModifier, p)
        self.assertEqual(len(self.w.scene.diagram.nodes), 2)
        self.w.set_tool('arrow')
        for p in (QPointF(300, 207), QPointF(310, 420)):
            QTest.mouseClick(self.w.view.viewport(), Qt.LeftButton, Qt.NoModifier, self.w.view.mapFromScene(p))
        self.assertEqual(len(self.w.scene.diagram.arrows), 1)
        arrow = self.w.scene.diagram.arrows[0]
        self.assertTrue(arrow.source.node)
        self.assertTrue(arrow.target.node)
        self.w.model.validate()

    def test_branch_follows_parent_and_delete_cascades(self):
        d = self.w.scene.diagram
        parent = d.arrows[1]
        branch = Arrow('branch', 'Branch', Endpoint('', 'right', .5, junction=parent.id, segment=1), Endpoint(d.nodes[2].id, 'top'))
        d.arrows.append(branch)
        self.w.scene.reload()
        before = point(self.w.scene, branch.source)
        n = d.nodes[0]
        self.w.scene.nodes[n.id].setPos(n.x+60, n.y+25)
        self.assertNotEqual(point(self.w.scene, branch.source), before)
        self.w.scene.arrows[parent.id].setSelected(True)
        self.w.delete()
        self.assertNotIn(branch, d.arrows)
        self.w.model.validate()

    def test_copy_paste_keeps_internal_arrows_and_undo(self):
        for item in self.w.scene.nodes.values():
            item.setSelected(True)
        self.w.copy()
        self.w.paste()
        d = self.w.scene.diagram
        self.assertEqual(len(d.nodes), 6)
        self.assertEqual(len(d.arrows), 6)
        self.assertEqual(len({n.id for n in d.nodes}), 6)
        self.w.model.validate()
        self.w.undo()
        self.assertEqual(len(self.w.scene.diagram.nodes), 3)

    def test_route_segments_are_orthogonal_and_pdf_export(self):
        for a in self.w.scene.diagram.arrows:
            pts = route(self.w.scene, a)
            for p, q in zip(pts, pts[1:]):
                self.assertTrue(abs(p.x()-q.x()) < .01 or abs(p.y()-q.y()) < .01)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'all.pdf'
            self.w.write_pdf(str(path), True)
            self.assertTrue(path.read_bytes().startswith(b'%PDF'))
            self.assertGreater(path.stat().st_size, 5000)

    def test_drag_arrow_endpoint_and_segment(self):
        arrow = list(self.w.scene.arrows.values())[1]
        arrow.setSelected(True)
        endpoint = next(h for h in arrow.handles if h.index == 'target')
        start = self.w.view.mapFromScene(endpoint.scenePos())
        end = self.w.view.mapFromScene(QPointF(1100, 680))
        self.drag(start, end)
        self.assertFalse(arrow.arrow.target.node)
        self.assertAlmostEqual(arrow.arrow.target.x, 1100, delta=5)
        handle = next(h for h in arrow.handles if isinstance(h.index, int) and h.index > 0)
        start = self.w.view.mapFromScene(handle.scenePos())
        self.drag(start, start+QPoint(40, 30))
        self.assertTrue(arrow.arrow.via)
        for p, q in zip(arrow.points, arrow.points[1:]):
            self.assertTrue(abs(p.x()-q.x()) < .01 or abs(p.y()-q.y()) < .01)
        self.w.model.validate()

    def test_dfd_types_and_properties_currency(self):
        self.w.replace_model(dsl.parse(dsl.EXAMPLE_DFD))
        APP.processEvents()
        self.assertEqual({n.kind for n in self.w.scene.diagram.nodes}, {'process', 'external', 'store'})
        self.w.set_tool('activity')
        self.assertEqual(self.w.scene.tool, 'process')
        dialog = ModelDialog(self.w.model)
        dialog.currency.setCurrentText('EUR')
        dialog.accept()
        self.assertEqual(self.w.model.currency, 'EUR')
        node = next(n for n in self.w.scene.diagram.nodes if n.kind == 'process')
        prop = PropertiesDialog(node, self.w.model)
        prop.cost.setValue(125)
        prop.frequency.setValue(3)
        prop.accept()
        self.assertEqual(self.w.model.total(node), 375)

    def test_code_dialog_validates_without_mutating_current_model(self):
        original = self.w.model.dumps()
        dialog = CodeDialog(self.w.model)
        dialog.editor.setPlainText('not a diagram')
        self.assertIsNone(dialog.check())
        self.assertEqual(self.w.model.dumps(), original)
        dialog.editor.setPlainText(dsl.EXAMPLE_DFD)
        dialog.apply()
        self.assertEqual(dialog.result_model.diagrams[0].notation, 'DFD')

    def test_png_svg_export_restore_selection(self):
        from unittest.mock import patch
        first = next(iter(self.w.scene.nodes.values()))
        first.setSelected(True)
        with tempfile.TemporaryDirectory() as folder:
            for fmt, signature in [('PNG', b'\x89PNG'), ('SVG', b'<?xml')]:
                path = Path(folder)/('diagram.'+fmt.lower())
                with patch('process_modeler.app.QFileDialog.getSaveFileName', return_value=(str(path), fmt)):
                    self.w.export(fmt)
                self.assertTrue(path.read_bytes().startswith(signature))
                self.assertTrue(first.isSelected())

    def test_note_drag_copy_and_delete(self):
        note = {'text': 'Примечание', 'x': 70, 'y': 650}
        self.w.scene.diagram.notes.append(note)
        self.w.scene.reload()
        item = next(i for i in self.w.scene.items() if isinstance(i, NoteItem))
        start = self.w.view.mapFromScene(item.mapToScene(item.boundingRect().center()))
        self.drag(start, start+QPoint(30, 20))
        self.assertGreater(note['x'], 70)
        self.assertGreater(note['y'], 650)
        self.w.copy()
        self.w.paste()
        self.assertEqual(len(self.w.scene.diagram.notes), 2)
        self.w.scene.clearSelection()
        next(i for i in self.w.scene.items() if isinstance(i, NoteItem)).setSelected(True)
        self.w.delete()
        self.assertEqual(len(self.w.scene.diagram.notes), 1)

    def setup_straight_arrow(self):
        m = new_model('Процесс')
        n = m.diagrams[0].nodes[0]
        a = Arrow('control', 'Круг получателей и бесплатная выдача', Endpoint('', 'top', .5, 500, 120, boundary='top'),
                  Endpoint(n.id, 'top', (500-n.x)/n.w), label=[510, 170])
        m.diagrams[0].arrows.append(a)
        self.w.replace_model(m)
        APP.processEvents()
        return a

    def test_arrow_created_from_all_four_highlighted_borders(self):
        self.w.replace_model(new_model('Процесс'))
        APP.processEvents()
        self.w.set_tool('arrow')
        for side, source, target in [
            ('left', QPointF(1, 420), QPointF(310, 420)),
            ('top', QPointF(500, 101), QPointF(500, 310)),
            ('bottom', QPointF(550, 769), QPointF(550, 600)),
            ('right', QPointF(900, 450), QPointF(1199, 450))]:
            for p in (source, target):
                QTest.mouseMove(self.w.view.viewport(), self.w.view.mapFromScene(p))
                QTest.mouseClick(self.w.view.viewport(), Qt.LeftButton, Qt.NoModifier, self.w.view.mapFromScene(p))
            arrow = self.w.scene.diagram.arrows[-1]
            self.assertEqual((arrow.target if side == 'right' else arrow.source).boundary, side)
            self.assertEqual(len(route(self.w.scene, arrow)), 2, side)
        self.assertEqual(len(self.w.scene.diagram.arrows), 4)
        self.w.model.validate()

    def test_hover_detects_boundary_and_triangular_box_zone(self):
        self.w.replace_model(new_model('Процесс'))
        APP.processEvents()
        self.w.set_tool('arrow')
        self.w.scene.hover_connection(QPointF(5, 420))
        self.assertEqual(self.w.scene.hover_endpoint.boundary, 'left')
        n = self.w.scene.diagram.nodes[0]
        self.w.scene.hover_connection(QPointF(n.x+n.w/2, n.y+n.h*.85))
        self.assertEqual(self.w.scene.hover_endpoint.node, n.id)
        self.assertEqual(self.w.scene.hover_endpoint.side, 'bottom')
        self.w.scene.set_tool('select')
        self.assertIsNone(self.w.scene.hover_endpoint)

    def test_drag_straight_arrow_body_slides_both_ports_and_label(self):
        arrow = self.setup_straight_arrow()
        start = self.w.view.mapFromScene(QPointF(500, 155))
        end = self.w.view.mapFromScene(QPointF(545, 155))
        self.drag(start, end)
        pts = route(self.w.scene, arrow)
        self.assertEqual(len(pts), 2)
        self.assertAlmostEqual(pts[0].x(), 545, delta=2)
        self.assertEqual(pts[0].x(), pts[1].x())
        self.assertAlmostEqual(arrow.source.x, 545, delta=2)
        self.assertAlmostEqual(arrow.label[0], 555, delta=2)
        self.w.undo()
        self.assertEqual(self.w.scene.diagram.arrows[0].source.x, 500)

    def test_small_port_misalignment_is_a_single_line(self):
        arrow = self.setup_straight_arrow()
        arrow.source.x = 497
        pts = route(self.w.scene, arrow)
        self.assertEqual(len(pts), 2)
        self.assertEqual(pts[0].x(), pts[1].x())

    def test_fractional_manual_bend_arrives_normal_to_box(self):
        arrow = self.setup_straight_arrow()
        n = self.w.scene.diagram.nodes[0]
        arrow.target.ratio = (500.2-n.x)/n.w
        arrow.via = [[500, 220]]
        pts = route(self.w.scene, arrow)
        self.assertEqual(len(pts), 2)
        self.assertAlmostEqual(pts[-1].x(), pts[-2].x())

    def test_segment_snaps_to_straight_when_near_alignment(self):
        arrow = self.setup_straight_arrow()
        arrow.via = [[500, 200], [550, 200]]
        n = self.w.scene.diagram.nodes[0]
        arrow.target.ratio = (550-n.x)/n.w
        self.w.scene.reload()
        item = self.w.scene.arrows[arrow.id]
        # Move the first vertical segment close to the last one: the tiny step collapses.
        item.begin_drag(0, QPointF(500, 150))
        item.drag_to(QPointF(548, 150))
        item.finish_drag()
        self.assertEqual(len(route(self.w.scene, arrow)), 2)
        self.assertAlmostEqual(arrow.source.x, 550)

    def test_label_resize_preserves_whole_words_and_saved_width(self):
        arrow = self.setup_straight_arrow()
        arrow.name = 'Сверхдлинноесловобезразрыва выдача'
        self.w.scene.reload()
        label = self.w.scene.arrows[arrow.id].label
        self.assertEqual(label.document().defaultTextOption().wrapMode(), QTextOption.WordWrap)
        label.setSelected(True)
        r = label.boundingRect()
        start = self.w.view.mapFromScene(label.mapToScene(QPointF(r.right()-1, r.center().y())))
        end = self.w.view.mapFromScene(label.mapToScene(QPointF(40, r.center().y())))
        self.drag(start, end)
        self.assertGreaterEqual(arrow.label_width, label.minimum_width())
        layout = label.document().firstBlock().layout()
        lines = [arrow.name[layout.lineAt(i).textStart():layout.lineAt(i).textStart()+layout.lineAt(i).textLength()].strip() for i in range(layout.lineCount())]
        self.assertIn('Сверхдлинноесловобезразрыва', lines)
        result = Model.loads(self.w.model.dumps())
        self.assertEqual(result.diagrams[0].arrows[0].label_width, arrow.label_width)


if __name__ == '__main__':
    unittest.main()
