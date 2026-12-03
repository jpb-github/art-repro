"""The framed art seen from the front: a widget that paints the shapes of core.frame_rules.front_view (the same as the SVG)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from app.theme import ACCENT, INK, LINE, MUTED
from core.frame_rules import Frame, front_view

FILLS = {"frame": "#CFA877", "backing": "#DDC598"}
HIDDEN = {"groove": INK, "edge": "#8A5A2B"}
MARGIN = 24
GREY_LOW, GREY_HIGH = 98, 218        # the height map: dark grey for the min height, light grey for the max


def map_image(m) -> QImage:
    """The heights as greys, one pixel per point of the grid; the points around the contour take a neighbour's grey, so that the
    contour can cut the picture without leaving holes at the edge."""
    low, high = m.levels[0], m.levels[-1]
    scale = (GREY_HIGH - GREY_LOW) / (high - low) if high > low else 0.0
    base = GREY_LOW if high > low else (GREY_LOW + GREY_HIGH) // 2
    greys = [None if v is None else round(base + (v - low) * scale) for v in m.values]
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
        self._map = None
        self._image: QImage | None = None
        self._message = ""

    def set_frame(self, frame: Frame, beziers: tuple = (), cells: tuple = (), height_map=None) -> None:
        """The frame, the Bezier segments of the paving contour, the cells (each the tuple of its pieces) and the height map."""
        if height_map is not self._map:
            self._map, self._image = height_map, map_image(height_map) if height_map else None
        self._frame, self._beziers, self._cells, self._message = frame, beziers, cells, ""
        self.update()

    def set_message(self, text: str) -> None:
        self._frame, self._beziers, self._cells, self._message = None, (), (), text
        self._map, self._image = None, None
        self.update()

    def has_view(self) -> bool:
        return self._frame is not None

    def beziers(self) -> tuple:
        return self._beziers

    def cells(self) -> tuple:
        return self._cells

    def height_map(self):
        return self._map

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
        scale = min((self.width() - 2 * MARGIN) / f.width, (self.height() - 2 * MARGIN) / f.height)
        ox, oy = (self.width() - scale * f.width) / 2, (self.height() - scale * f.height) / 2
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
                self._paint_map(p, scale, ox, oy)
