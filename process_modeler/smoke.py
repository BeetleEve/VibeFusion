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
