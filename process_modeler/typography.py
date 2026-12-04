"""Shared font metrics for painting, import layout and property transactions."""
from functools import lru_cache
from PySide6.QtGui import QFont, QFontMetricsF, QGuiApplication
from .model import text_style


def diagram_font(size, style=None):
    style = text_style(style) if style is not None else {}
    font = QFont(style.get('font_family', 'Arial'))
    font.setPixelSize(round(size*96/72))
    font.setBold(style.get('font_bold', False))
    font.setItalic(style.get('font_italic', False))
    # Full hinting rounds each glyph advance to screen pixels. At fractional
    # diagram zoom this produces apparent spaces inside Cyrillic words.
    font.setHintingPreference(QFont.PreferNoHinting)
    font.setStyleStrategy(QFont.PreferAntialias)
    return font


class ApproximateMetrics:
    """Keep the parser usable in command-line tools without creating a Qt app."""
    def __init__(self, style):
        self.size = round(style['font_size']*96/72)
        self.weight = 1.08 if style.get('font_bold') else 1

    def horizontalAdvance(self, text):
        return sum(.3 if c in ' il.,:;!|' else .85 if c in 'ШЩЮMW@' else .58 for c in text)*self.size*self.weight

    def height(self):
        return self.size*1.22

    def lineSpacing(self):
        return self.height()


def metrics(style, size=None):
    style = text_style(style)
    if size is not None:
        style['font_size'] = size
    if QGuiApplication.instance() is None:
        return ApproximateMetrics(style)
    return QFontMetricsF(diagram_font(style['font_size'], style))


def word_lines(text, metric, width):
    lines = []
    for paragraph in text.split('\n'):
        line = ''
        for word in paragraph.split():
            proposed = line+' '+word if line else word
            if line and metric.horizontalAdvance(proposed) > width:
                lines.append(line)
                line = word
            else:
                line = proposed
        lines.append(line)
    return lines


def balanced_word_lines(text, metric, width):
    result = []
    for paragraph in text.split('\n'):
        greedy = word_lines(paragraph, metric, width)
        words = paragraph.split()
        count = len(greedy)
        if count <= 1:
            result += greedy
            continue
        target = sum(metric.horizontalAdvance(w) for w in words)/count
        @lru_cache(None)
        def solve(start, remaining):
            if remaining == 0:
                return (0, ()) if start == len(words) else (float('inf'), ())
            best = (float('inf'), ())
            for end in range(start+1, len(words)-remaining+2):
                line = ' '.join(words[start:end])
                length = metric.horizontalAdvance(line)
                if length > width and end > start+1:
                    break
                score, rest = solve(end, remaining-1)
                candidate = ((length-target)**2+score, (line,)+rest)
                if candidate[0] < best[0]:
                    best = candidate
            return best
        result += list(solve(0, count)[1]) or greedy
    return result


def longest_word(text, metric):
    return max([metric.horizontalAdvance(w) for w in text.split()]+[0])


def text_height(text, style, width, balanced=False):
    metric = metrics(style)
    lines = (balanced_word_lines if balanced else word_lines)(text, metric, width)
    return max(1, len(lines))*max(metric.height(), metric.lineSpacing())+4
