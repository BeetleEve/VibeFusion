from pathlib import Path
import unittest

from tests.test_modeler import APP
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import QStyleOptionGraphicsItem
from PySide6.QtTest import QTest

from process_modeler.app import MainWindow, icon
from process_modeler.model import new_model, Node, Arrow, Endpoint, Model, next_number
from process_modeler.graphics import PAPER
from process_modeler.dialogs import PropertiesDialog
from process_modeler.dfd_demo import example_dfd_model
from process_modeler.dsl import parse, dump, EXAMPLE_DFD


class DfdTests(unittest.TestCase):
    def setUp(self):
        self.w = MainWindow(False)
        self.w.replace_model(new_model('DFD', 'DFD'))
        self.w.resize(1280, 900)
        self.w.show()
        APP.processEvents()

    def tearDown(self):
        self.w.saved = self.w.model.dumps()
        self.w.close()
        APP.processEvents()

    def paint_node(self, kind, name='', number='7'):
        n = Node('test', name, 200, 200, 210, 110, kind, number, cost=25)
        self.w.scene.diagram.nodes = [n]
        self.w.scene.reload()
        image = QImage(230, 130, QImage.Format_ARGB32)
        image.fill(PAPER)
        painter = QPainter(image)
        painter.translate(5, 5)
        self.w.scene.nodes[n.id].paint(painter, QStyleOptionGraphicsItem())
        painter.end()
        return image

    def dark(self, image, x, y):
        return image.pixelColor(x+5, y+5).lightness() < 100

    def ink_count(self, image, rect):
        x, y, w, h = rect
        return sum(self.dark(image, px, py) for px in range(x, x+w) for py in range(y, y+h))

    def test_process_has_cost_and_number_at_top_without_divider_or_shadow(self):
        image = self.paint_node('process')
        self.assertGreater(self.ink_count(image, (5, 4, 70, 24)), 8)
        self.assertGreater(self.ink_count(image, (180, 4, 25, 24)), 8)
        self.assertEqual(self.ink_count(image, (40, 26, 125, 3)), 0)
        self.assertEqual(self.ink_count(image, (5, 82, 195, 22)), 0)
        self.assertEqual(image.pixelColor(220, 120), PAPER)

    def test_external_reference_has_heavy_top_left_edges_and_no_shadow(self):
        image = self.paint_node('external')
        self.assertTrue(self.dark(image, 50, 1))
        self.assertTrue(self.dark(image, 1, 50))
        self.assertFalse(self.dark(image, 208, 50))
        self.assertFalse(self.dark(image, 50, 108))
        self.assertGreater(self.ink_count(image, (5, 5, 25, 24)), 8)
        self.assertEqual(image.pixelColor(220, 120), PAPER)

    def test_store_has_narrow_number_column_and_open_right_edge(self):
        image = self.paint_node('store')
        self.assertTrue(any(self.dark(image, x, 45) for x in range(14, 20)))
        self.assertFalse(self.dark(image, 34, 45))
        self.assertFalse(self.dark(image, 210, 45))
        self.assertTrue(self.dark(image, 70, 0))
        self.assertTrue(self.dark(image, 70, 110))

    def test_toolbar_and_explorer_switch_with_notation(self):
        toolbar_icon = self.w.tool_actions['activity'].icon().pixmap(16, 16).toImage()
        self.assertEqual(toolbar_icon, icon('process').pixmap(16, 16).toImage())
        self.assertTrue(self.w.tool_actions['external'].isVisible())
        self.assertTrue(self.w.tool_actions['store'].isEnabled())
        self.assertIn('(A-0D)', self.w.sub.windowTitle())
        self.w.replace_model(new_model('IDEF0', 'IDEF0'))
        self.assertFalse(self.w.tool_actions['external'].isVisible())
        self.assertFalse(self.w.tool_actions['store'].isEnabled())
        self.assertEqual(self.w.tool_actions['activity'].icon().pixmap(16, 16).toImage(), icon('activity').pixmap(16, 16).toImage())

    def test_mouse_creation_and_paste_number_each_kind_separately(self):
        for i, tool in enumerate(('activity', 'external', 'store', 'activity')):
            self.w.set_tool(tool)
            p = self.w.view.mapFromScene(QPointF(30+i*250, 150))
            QTest.mouseClick(self.w.view.viewport(), Qt.LeftButton, Qt.NoModifier, p)
        nodes = self.w.scene.diagram.nodes
        self.assertEqual([(n.kind, n.number) for n in nodes], [('process', '0'), ('process', '1'), ('external', '1'), ('store', '1'), ('process', '2')])
        self.w.scene.nodes[nodes[-1].id].setSelected(True)
        self.w.copy()
        self.w.paste()
        self.assertEqual(self.w.scene.diagram.nodes[-1].number, '3')
        self.w.model.validate()

    def test_dfd_decomposition_preserves_input_and_output_sides(self):
        m = new_model('Процесс', 'DFD')
        d, n = m.diagrams[0], m.diagrams[0].nodes[0]
        for side in ('left', 'right', 'top', 'bottom'):
            d.arrows += [Arrow(side+'in', side+' input', Endpoint('', side, .5, 50, 130), Endpoint(n.id, side)),
                         Arrow(side+'out', side+' output', Endpoint(n.id, side), Endpoint('', side, .5, 1150, 700))]
        child = m.decompose(d, n, 3)
        self.assertTrue(all(node.kind == 'process' for node in child.nodes))
        for side in ('left', 'right', 'top', 'bottom'):
            incoming = next(a for a in child.arrows if a.name == side+' input')
            outgoing = next(a for a in child.arrows if a.name == side+' output')
            self.assertEqual(incoming.source.boundary, side)
            self.assertEqual(outgoing.target.boundary, side)
        m.validate()

    def test_activities_tree_contains_processes_objects_contains_all_symbols(self):
        self.w.replace_model(parse(EXAMPLE_DFD))
        root = self.w.trees[0].topLevelItem(0)
        self.assertEqual(root.childCount(), 2)
        objects = self.w.trees[2].topLevelItem(0)
        self.assertEqual(objects.childCount(), 8)
        for n in self.w.scene.diagram.nodes:
            dialog = PropertiesDialog(n, self.w.model)
            self.assertEqual(hasattr(dialog, 'cost'), n.kind == 'process')
            dialog.accept()

    def test_nordsec_example_roundtrips_with_all_three_dfd_symbol_types(self):
        m = example_dfd_model()
        self.assertEqual(len(m.diagrams), 5)
        self.assertEqual(len(m.diagram('A0').nodes), 7)
        self.assertEqual({n.kind for d in m.diagrams for n in d.nodes}, {'process', 'external', 'store'})
        self.assertEqual(Model.loads(m.dumps()).dumps(), m.dumps())
        parsed = parse(dump(m))
        self.assertEqual(len(parsed.diagrams), 5)
        self.assertTrue(all(d.notation == 'DFD' for d in parsed.diagrams))
        external = m.diagrams[0].nodes[1]
        with self.assertRaises(ValueError):
            m.decompose(m.diagrams[0], external)


if __name__ == '__main__':
    unittest.main()
