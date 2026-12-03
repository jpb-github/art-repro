"""The framed art seen from the front: a widget that paints the shapes of core.frame_rules.front_view (the same as the SVG)."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from app.theme import ACCENT, INK, LINE, MUTED
from core.frame_rules import Frame, front_view

FILLS = {"frame": "#CFA877", "backing": "#DDC598"}
HIDDEN = {"groove": INK, "edge": "#8A5A2B"}
MARGIN = 24


class FrontView(QWidget):
    """Shows the front of the frame (set_frame) or a message (set_message) when there is nothing to draw."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("frontView")
        self.setMinimumSize(280, 130)
        self._frame: Frame | None = None
        self._beziers: tuple = ()
        self._cells: tuple = ()
        self._message = ""

    def set_frame(self, frame: Frame, beziers: tuple = (), cells: tuple = ()) -> None:
        """The frame, the Bezier segments of the paving contour and the cells (each the tuple of its pieces)."""
        self._frame, self._beziers, self._cells, self._message = frame, beziers, cells, ""
        self.update()

    def set_message(self, text: str) -> None:
        self._frame, self._beziers, self._cells, self._message = None, (), (), text
        self.update()

    def has_view(self) -> bool:
        return self._frame is not None

    def beziers(self) -> tuple:
        return self._beziers

    def cells(self) -> tuple:
        return self._cells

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
