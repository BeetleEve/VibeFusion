"""Regenerate the editable examples and preview images from the application itself."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QImage, QPainter, QFontDatabase
from PySide6.QtCore import QRectF, Qt
from process_modeler.app import MainWindow
from process_modeler.demo import example_model
from process_modeler.dfd_demo import example_dfd_model
from process_modeler.dsl import EXAMPLE_DFD, EXAMPLE_IDEF0, parse, dump

root = Path(__file__).resolve().parents[1]
examples, shots = root/'examples', root/'screenshots'
examples.mkdir(exist_ok=True)
shots.mkdir(exist_ok=True)
(examples/'idef0.puml').write_text(EXAMPLE_IDEF0, encoding='utf-8')
(examples/'dfd.puml').write_text(EXAMPLE_DFD, encoding='utf-8')
model = example_model()
model.save(examples/'nordsec.pmjson')
(examples/'nordsec.puml').write_text(dump(model), encoding='utf-8')
parse(EXAMPLE_DFD).save(examples/'orders-dfd.pmjson')
dfd_model = example_dfd_model()
dfd_model.save(examples/'nordsec-dfd.pmjson')
(examples/'nordsec-dfd.puml').write_text(dump(dfd_model), encoding='utf-8')

app = QApplication([])
if os.name == 'nt':
    # The Windows offscreen plugin does not enumerate system fonts by itself.
    for filename in ('arial.ttf', 'arialbd.ttf', 'tahoma.ttf', 'tahomabd.ttf', 'consola.ttf', 'consolab.ttf', 'seguisym.ttf'):
        QFontDatabase.addApplicationFont(str(Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts'/filename))
app.setStyle('Windows')
app.setFont(QFont('Tahoma', 9))
w = MainWindow(False)
w.resize(1560, 1000)
w.show()
app.processEvents()
w.view.fit()
app.processEvents()
w.grab().save(str(shots/'idef0-window.png'))
w.write_pdf(str(examples/'nordsec.pdf'), True)
for name, notation in [('idef0', None), ('dfd', EXAMPLE_DFD)]:
    if notation:
        w.replace_model(parse(notation))
        app.processEvents()
        w.view.fit()
        app.processEvents()
        w.grab().save(str(shots/'dfd-window.png'))
    image = QImage(1800, 1260, QImage.Format_ARGB32)
    image.fill(Qt.white)
    painter = QPainter(image)
    w.render_scene(painter, QRectF(0, 0, 1800, 1260))
    painter.end()
    image.save(str(shots/(name+'-diagram.png')))
w.saved = w.model.dumps()
w.replace_model(dfd_model)
app.processEvents()
w.view.fit()
app.processEvents()
w.grab().save(str(shots/'nordsec-dfd-context.png'))
w.write_pdf(str(examples/'nordsec-dfd.pdf'), True)
w.show_diagram('A0')
app.processEvents()
w.view.fit()
app.processEvents()
w.grab().save(str(shots/'nordsec-dfd-decomposition.png'))
w.show_diagram('A1')
app.processEvents()
w.view.fit()
app.processEvents()
w.grab().save(str(shots/'nordsec-dfd-acceptance.png'))
w.saved = w.model.dumps()
w.close()
print('Created examples, PDF and previews in', root)
