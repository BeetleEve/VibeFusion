"""Exercise the packaged application without opening interactive windows."""
import json
from pathlib import Path
import sys
import tempfile
import traceback

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from . import dsl
from .demo import example_model
from .dfd_demo import example_dfd_model
from .model import Model
from .model import text_style
from .layout import AREA, layout_model
from .dialogs import PropertiesDialog, TextSettingsDialog


def run(window, report_path):
    report = {'ok': False, 'frozen': bool(getattr(sys, 'frozen', False)), 'checks': []}
    try:
        asset_dir = Path(__file__).parent / 'assets' / 'icons'
        for name in ('app', 'activity', 'process', 'process_tree', 'arrow', 'up', 'down'):
            image = QImage(str(asset_dir / (name+'.png')))
            if image.isNull():
                raise RuntimeError(f'Missing packaged icon: {name}')
        report['checks'].append('bundled icons')
        for source in (dsl.EXAMPLE_IDEF0, dsl.EXAMPLE_DFD):
            model = dsl.parse(source)
            dsl.parse(dsl.dump(model)).validate()
        report['checks'].append('IDEF0 and DFD markup')
        model = example_model()
        d = model.diagrams[0]
        dialog = TextSettingsDialog(model, d.id)
        dialog.font.scope.setCurrentIndex(1)
        dialog.font.size.setValue(14)
        dialog.font.bold.setChecked(True)
        dialog.accept()
        if not all(text_style(o)['font_bold'] for page in model.diagrams
                   for o in [page, *page.nodes, *page.arrows, *page.notes]):
            raise RuntimeError('Model-wide typography did not apply')
        flow = d.arrows[0]
        old = ' '.join(flow.name.split())
        dialog = PropertiesDialog(flow, model)
        dialog.name.setPlainText('Проверочный поток')
        dialog.rename_all.setChecked(True)
        dialog.accept()
        if any(' '.join(a.name.split()) == old for page in model.diagrams for a in page.arrows):
            raise RuntimeError('Model-wide arrow rename failed')
        report['checks'].append('global typography and arrow rename dialogs')
        model = dsl.parse('@startdfd\ndiagram A-0 "Layout"\n'+
                          '\n'.join(f'process "Обработать запрос {i}" as P{i} at 1600,1200' for i in range(9))+'\n@end')
        if not all(AREA.contains(QRectF(n.x, n.y, n.w, n.h)) for n in model.diagrams[0].nodes):
            raise RuntimeError('Imported blocks left page bounds')
        report['checks'].append('text-aware import layout and page bounds')
        with tempfile.TemporaryDirectory(prefix='VibeFusion-smoke-') as folder:
            folder = Path(folder)
            for name, factory in (('IDEF0', example_model), ('DFD', example_dfd_model)):
                model = factory()
                model.save(folder / (name+'.pmjson'))
                restored = Model.loads((folder / (name+'.pmjson')).read_text(encoding='utf-8'))
                if model.dumps() != restored.dumps():
                    raise RuntimeError('Model round trip changed its data')
                window.replace_model(restored)
                QApplication.processEvents()
                image = QImage(1200, 840, QImage.Format_ARGB32)
                image.fill(Qt.white)
                painter = QPainter(image)
                window.render_scene(painter, QRectF(0, 0, 1200, 840))
                painter.end()
                if not image.save(str(folder / (name+'.png'))):
                    raise RuntimeError('PNG export failed')
                window.write_pdf(str(folder / (name+'.pdf')), True)
                if not (folder / (name+'.pdf')).read_bytes().startswith(b'%PDF'):
                    raise RuntimeError('PDF export failed')
                report['checks'].append(name+' rendering, model save/load, PNG and multipage PDF')
        report['ok'] = True
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        window.saved = window.model.dumps()
        window.close()
        report_path = Path(report_path)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if report['ok'] else 1
