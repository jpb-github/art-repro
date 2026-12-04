"""The framed art seen from the front: a widget that paints the shapes of core.frame_rules.front_view (the same as the SVG), the
numbers of the paving elements and one of: the height map inside the contour in grey, the height of every element in grey, or the
colors of the elements, before they are placed the regions of the color map (set_shade, set_colors)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from app.theme import ACCENT, INK, LINE, MUTED
from core.colors import LIGHT_INK, ink
from core.elements import text_size
from core.frame_rules import FRAME_DEFAULT, Frame, front_styles, front_view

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


def color_image(m, swatch: tuple) -> QImage:
    """The regions of a color map in their colors, one pixel per point of its grid, grown around the contour like map_image."""
    index = list(m.index)
    for _ in range(2):
        grown = list(index)
        for i, v in enumerate(index):
            if v < 0:
                for j in (i - 1, i + 1, i - m.cols, i + m.cols):
                    if 0 <= j < len(index) and index[j] >= 0:
                        grown[i] = index[j]
                        break
        index = grown
    pixels = [bytes((int(c[5:7], 16), int(c[3:5], 16), int(c[1:3], 16), 255)) for c in swatch]
    data = b"".join(pixels[max(v, 0)] for v in index)
    return QImage(data, m.cols, m.rows, 4 * m.cols, QImage.Format_RGB32).copy()


class FrontView(QWidget):
    """Shows the front of the frame (set_frame) or a message (set_message) when there is nothing to draw."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("frontView")
        self.setMinimumSize(280, 80)                  # at the smallest window a long summary takes room from the picture
        self._frame: Frame | None = None
        self._beziers: tuple = ()
        self._cells: tuple = ()
        self._elements: tuple = ()
        self._shade = "map"
        self._map = None
        self._image: QImage | None = None
        self._message = ""
        self._fills: tuple = ()
        self._color_map = None
        self._color_key = None
        self._color_image: QImage | None = None
        self._finish = FRAME_DEFAULT
        self._backing = ""

    def set_finish(self, frame: str = FRAME_DEFAULT, backing: str = "") -> None:
        """frame: one of FRAME_COLORS, shown in every view; backing: its paint, "#RRGGBB" or "" for wood, shown with "colors"."""
        self._finish, self._backing = frame, backing
        self.update()

    def finish(self) -> tuple:
        return self._finish, self._backing

    def set_frame(self, frame: Frame, beziers: tuple = (), cells: tuple = (), height_map=None, elements: tuple = ()) -> None:
        """The frame, the Bezier segments of the paving contour, the cells (each the tuple of its pieces), the height map and the
        cells as numbered elements with their heights."""
        if height_map is not self._map:
            self._map, self._image = height_map, map_image(height_map) if height_map else None
        self._frame, self._beziers, self._cells, self._message = frame, beziers, cells, ""
        self._elements = elements
        self.update()

    def set_colors(self, fills: tuple = (), color_map=None, swatch: tuple = ()) -> None:
        """fills: the color of every element of set_frame; color_map and swatch (its colors): what to show before there are any."""
        self._fills, self._color_map = fills, color_map
        key = (color_map, swatch)
        if color_map is None:
            self._color_key, self._color_image = None, None
        elif self._color_key is None or self._color_key[0] is not color_map or self._color_key[1] != swatch:
            self._color_key, self._color_image = key, color_image(color_map, swatch)
        self.update()

    def fills(self) -> tuple:
        return self._fills

    def color_map(self):
        return self._color_map

    def set_message(self, text: str) -> None:
        self.set_colors()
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
        """"map": the height map inside the contour; "elements": every element in the grey of its height; "colors"."""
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
        """Every element in the grey of its height or in its color; its outline is drawn later, with the cells."""
        def at(point):
            return QPointF(ox + scale * point[0], oy + scale * point[1])

        colored = self._shade == "colors"
        for i, e in enumerate(self._elements):
            path = QPainterPath(at(e.pieces[0][0]))
            for piece in e.pieces:
                if len(piece) == 4:
                    path.cubicTo(*(at(point) for point in piece[1:]))
                else:
                    path.lineTo(at(piece[1]))
            grey = grey_of(self._map, e.height)
            p.fillPath(path, QColor(self._fills[i]) if colored else QColor(grey, grey, grey))

    def _paint_numbers(self, p: QPainter, scale: float, ox: float, oy: float) -> None:
        p.save()
        font = QFont(self.font())
        for i, e in enumerate(self._elements):
            pixels = number_pixels(e, scale)
            if not pixels:
                continue
            font.setPixelSize(pixels)
            p.setFont(font)
            if self._shade == "colors":
                dark = bool(self._fills) and ink(self._fills[i]) == LIGHT_INK
            else:
                height = e.height if self._shade == "elements" else self._map.height_at(*e.label)
                dark = height is not None and grey_of(self._map, height) < DARK
            p.setPen(QColor("#FFFFFF" if dark else INK))
            p.drawText(QRectF(ox + scale * e.label[0] - 40, oy + scale * e.label[1] - 40, 80, 80), Qt.AlignCenter, str(e.number))
        p.restore()

    def _paint_map(self, p: QPainter, scale: float, ox: float, oy: float, m, image: QImage) -> None:
        """The picture of a map inside the contour."""
        def at(x, y):
            return QPointF(ox + scale * x, oy + scale * y)

        path = QPainterPath(at(*self._beziers[0][0]))
        for bezier in self._beziers:
            path.cubicTo(*(at(*point) for point in bezier[1:]))
        p.save()
        p.setClipPath(path)
        p.setRenderHint(QPainter.SmoothPixmapTransform, image is self._image)         # colors keep their hard edges
        p.drawImage(QRectF(at(m.x0, m.y0), at(m.x0 + m.cols * m.step, m.y0 + m.rows * m.step)), image)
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
        plain = front_styles(self._finish)
        styles = front_styles(self._finish, self._backing if self._shade == "colors" else "")
        for s in front_view(f, self._beziers, self._cells):
            points = QPolygonF([QPointF(ox + scale * x, oy + scale * y) for x, y in s.points])
            if s.kind in ("contour", "curved_cell"):
                path = QPainterPath(points[0])
                for i in range(1, len(s.points), 3):
                    path.cubicTo(points[i], points[i + 1], points[i + 2])
                line = styles[s.kind][1]
                if s.kind == "contour" and line == plain[s.kind][1]:
                    line = ACCENT
                p.setPen(QPen(QColor(line), 2.0 if s.kind == "contour" else 1.0))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
                continue
            fill, line, _ = styles[s.kind]
            pen = QPen(QColor(line), 1.0)
            if s.dashed:
                pen.setDashPattern([6, 4])
            p.setPen(pen)
            p.setBrush(QBrush(QColor(fill)) if fill != "none" else Qt.NoBrush)
            if s.closed:
                p.drawPolygon(points)
            else:
                p.drawPolyline(points)
            if s.kind == "backing" and self._image is not None:
                if self._shade == "map":
                    self._paint_map(p, scale, ox, oy, self._map, self._image)
                elif self._shade == "elements" or self._fills:
                    self._fill_elements(p, scale, ox, oy)
                elif self._color_image is not None:
                    self._paint_map(p, scale, ox, oy, self._color_map, self._color_image)
        if self._map is not None:
            self._paint_numbers(p, scale, ox, oy)
