"""The framed art seen from the front: a widget that paints the shapes of core.frame_rules.front_view (the same as the SVG), the
numbers of the paving elements and, in grey, either the height map inside the contour or the height of every element (set_shade)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from app.theme import ACCENT, INK, LINE, MUTED
from core.elements import text_size
from core.frame_rules import Frame, front_view

FILLS = {"frame": "#CFA877", "backing": "#DDC598"}
HIDDEN = {"groove": INK, "edge": "#8A5A2B"}
MARGIN = 24
GREY_LOW, GREY_HIGH = 98, 218        # the heights: dark grey for the min height, light grey for the max
NUMBER_PX, SMALLEST_PX = 14, 6       # the font of the number of an element, in pixels on screen; none that would need less
DARK = 150                           # on a grey darker than this a number is written in white


def grey_of(m, height: float) -> int:
    """The grey of a height, on the scale of the height map `m`."""
    low, high = m.levels[0], m.levels[-1]
    if high <= low:
        return (GREY_LOW + GREY_HIGH) // 2
    return round(GREY_LOW + (height - low) * (GREY_HIGH - GREY_LOW) / (high - low))


def number_pixels(element, scale: float) -> int:
    """The font size, in pixels, of the number of an element at this scale; 0 when the element is too small to hold it."""
    pixels = int(text_size(element.number, element.room, NUMBER_PX / scale) * scale + 1e-9)
    return pixels if pixels >= SMALLEST_PX else 0


def map_image(m) -> QImage:
    """The heights as greys, one pixel per point of the grid; the points around the contour take a neighbour's grey, so that the
    contour can cut the picture without leaving holes at the edge."""
    greys = [None if v is None else grey_of(m, v) for v in m.values]
    for _ in range(2):
        grown = list(greys)
        for i, g in enumerate(greys):
            if g is None:
                for j in (i - 1, i + 1, i - m.cols, i + m.cols):
                    if 0 <= j < len(greys) and greys[j] is not None:
                        grown[i] = greys[j]
                        break
        greys = grown
    data = bytes(GREY_LOW if g is None else g for g in greys)
    return QImage(data, m.cols, m.rows, m.cols, QImage.Format_Grayscale8).copy()


class FrontView(QWidget):
    """Shows the front of the frame (set_frame) or a message (set_message) when there is nothing to draw."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("frontView")
        self.setMinimumSize(280, 130)
        self._frame: Frame | None = None
        self._beziers: tuple = ()
        self._cells: tuple = ()
        self._elements: tuple = ()
        self._shade = "map"
        self._map = None
        self._image: QImage | None = None
        self._message = ""

    def set_frame(self, frame: Frame, beziers: tuple = (), cells: tuple = (), height_map=None, elements: tuple = ()) -> None:
        """The frame, the Bezier segments of the paving contour, the cells (each the tuple of its pieces), the height map and the
        cells as numbered elements with their heights."""
        if height_map is not self._map:
            self._map, self._image = height_map, map_image(height_map) if height_map else None
        self._frame, self._beziers, self._cells, self._message = frame, beziers, cells, ""
        self._elements = elements
        self.update()

    def set_message(self, text: str) -> None:
        self._frame, self._beziers, self._cells, self._message = None, (), (), text
        self._map, self._image, self._elements = None, None, ()
        self.update()

    def has_view(self) -> bool:
        return self._frame is not None

    def beziers(self) -> tuple:
        return self._beziers

    def cells(self) -> tuple:
        return self._cells

    def height_map(self):
        return self._map

    def elements(self) -> tuple:
        return self._elements

    def set_shade(self, shade: str) -> None:
        """"map": the height map inside the contour; "elements": every element in the grey of its height."""
        self._shade = shade
        self.update()

    def shade(self) -> str:
        return self._shade

    def placing(self) -> tuple:
        """(scale, x, y): where a point of the frame is on the widget, in pixels."""
        f = self._frame
        scale = min((self.width() - 2 * MARGIN) / f.width, (self.height() - 2 * MARGIN) / f.height)
        return scale, (self.width() - scale * f.width) / 2, (self.height() - scale * f.height) / 2

    def _fill_elements(self, p: QPainter, scale: float, ox: float, oy: float) -> None:
        """Every element in the grey of its height; its outline is drawn later, with the cells."""
        def at(point):
            return QPointF(ox + scale * point[0], oy + scale * point[1])

        for e in self._elements:
            path = QPainterPath(at(e.pieces[0][0]))
            for piece in e.pieces:
                if len(piece) == 4:
                    path.cubicTo(*(at(point) for point in piece[1:]))
                else:
                    path.lineTo(at(piece[1]))
            grey = grey_of(self._map, e.height)
            p.fillPath(path, QColor(grey, grey, grey))

    def _paint_numbers(self, p: QPainter, scale: float, ox: float, oy: float) -> None:
        p.save()
        font = QFont(self.font())
        for e in self._elements:
            pixels = number_pixels(e, scale)
            if not pixels:
                continue
            font.setPixelSize(pixels)
            p.setFont(font)
            height = e.height if self._shade == "elements" else self._map.height_at(*e.label)
            dark = height is not None and grey_of(self._map, height) < DARK
            p.setPen(QColor("#FFFFFF" if dark else INK))
            p.drawText(QRectF(ox + scale * e.label[0] - 40, oy + scale * e.label[1] - 40, 80, 80), Qt.AlignCenter, str(e.number))
        p.restore()

    def _paint_map(self, p: QPainter, scale: float, ox: float, oy: float) -> None:
        """The greys inside the contour."""
        def at(x, y):
            return QPointF(ox + scale * x, oy + scale * y)

        path = QPainterPath(at(*self._beziers[0][0]))
        for bezier in self._beziers:
            path.cubicTo(*(at(*point) for point in bezier[1:]))
        m = self._map
        p.save()
        p.setClipPath(path)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(at(m.x0, m.y0), at(m.x0 + m.cols * m.step, m.y0 + m.rows * m.step)), self._image)
        p.restore()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#FFFFFF"))
        p.setPen(QPen(QColor(LINE)))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        f = self._frame
        if f is None:
            p.setPen(QColor(MUTED))
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, self._message)
            return
        scale, ox, oy = self.placing()
        for s in front_view(f, self._beziers, self._cells):
            points = QPolygonF([QPointF(ox + scale * x, oy + scale * y) for x, y in s.points])
            if s.kind in ("contour", "curved_cell"):
                path = QPainterPath(points[0])
                for i in range(1, len(s.points), 3):
                    path.cubicTo(points[i], points[i + 1], points[i + 2])
                p.setPen(QPen(QColor(ACCENT), 2.0) if s.kind == "contour" else QPen(QColor(INK), 1.0))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
                continue
            pen = QPen(QColor(HIDDEN.get(s.kind, INK)), 1.0)
            if s.dashed:
                pen.setDashPattern([6, 4])
            p.setPen(pen)
            p.setBrush(QBrush(QColor(FILLS[s.kind])) if s.kind in FILLS else Qt.NoBrush)
            if s.closed:
                p.drawPolygon(points)
            else:
                p.drawPolyline(points)
            if s.kind == "backing" and self._image is not None:
                if self._shade == "map":
                    self._paint_map(p, scale, ox, oy)
                else:
                    self._fill_elements(p, scale, ox, oy)
        if self._map is not None:
            self._paint_numbers(p, scale, ox, oy)
