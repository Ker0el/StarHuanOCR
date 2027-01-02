"""全屏蒙层与框选。"""
from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

from app.capture import grab_virtual_desktop, virtual_desktop_rect

MIN_SELECTION = 5
DIM_COLOR = QColor(0, 0, 0, 130)
BORDER_COLOR = QColor("#4cc2ff")
LABEL_BG = QColor(0, 0, 0, 170)


def normalize_selection(start: QPoint, end: QPoint, bounds: QRect) -> QRect:
    """把拖拽的起止点整理成与 bounds 求交的矩形；小于 5px 视为空。"""
    left, top = min(start.x(), end.x()), min(start.y(), end.y())
    width, height = abs(end.x() - start.x()), abs(end.y() - start.y())
    rect = QRect(left, top, width, height).intersected(bounds)
    if rect.width() < MIN_SELECTION or rect.height() < MIN_SELECTION:
        return QRect()
    return rect


class SelectionOverlay(QWidget):
    selected = Signal(QRect)
    cancelled = Signal()

    def __init__(self, desktop: QImage, offset: QPoint, dimmed: QImage, geometry: QRect) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(geometry)
        self._desktop = desktop
        self._offset = offset
        self._dimmed = dimmed
        self._origin: QPoint | None = None
        self._current: QPoint | None = None
        self._last_dirty = QRect()

    # --- 事件 ---
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.RightButton:
            self.cancelled.emit()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position().toPoint()
            self._current = self._origin
            self._last_dirty = QRect()
            self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._origin is None:
            return
        self._current = event.position().toPoint()
        dirty = self._paint_rect(self._selection()).united(self._last_dirty)
        if not dirty.isEmpty():
            self.update(dirty.intersected(self.rect()))
        self._last_dirty = self._paint_rect(self._selection())

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton or self._origin is None:
            return
        local = normalize_selection(self._origin, event.position().toPoint(), self.rect())
        self._origin = None
        self._current = None
        self._last_dirty = QRect()
        if local.isEmpty():
            self.cancelled.emit()
        else:
            self.selected.emit(local.translated(self.geometry().topLeft()))

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self.cancelled.emit()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()

    # --- 绘制 ---
    def _selection(self) -> QRect:
        if self._origin is None or self._current is None:
            return QRect()
        return normalize_selection(self._origin, self._current, self.rect())

    def _label_rect(self, local: QRect) -> QRect:
        label = f"{local.width()} × {local.height()}"
        metrics = self.fontMetrics()
        box = metrics.boundingRect(label).adjusted(-7, -4, 7, 4)
        anchor = QRect(local.left(), local.top() - box.height() - 4, box.width(), box.height())
        if anchor.top() < 0:
            anchor.moveTop(local.top() + 4)
        return anchor

    def _paint_rect(self, local: QRect) -> QRect:
        if local.isEmpty():
            return QRect()
        return local.united(self._label_rect(local)).adjusted(-2, -2, 2, 2)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.drawImage(0, 0, self._dimmed)
        local = self._selection()
        if local.isEmpty():
            painter.end()
            return

        painter.drawImage(local.topLeft(), self._desktop, local.translated(self._offset))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(BORDER_COLOR, 1))
        painter.drawRect(QRectF(local).adjusted(0.5, 0.5, -0.5, -0.5))
        painter.setPen(QPen(BORDER_COLOR, 1, Qt.PenStyle.DashLine))
        painter.drawRect(QRectF(local).adjusted(2.5, 2.5, -2.5, -2.5))

        anchor = self._label_rect(local)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(LABEL_BG)
        painter.drawRoundedRect(QRectF(anchor), 5, 5)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(anchor, Qt.AlignmentFlag.AlignCenter, f"{local.width()} × {local.height()}")
        painter.end()


class OverlayController(QObject):
    selected = Signal(QRect)
    cancelled = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._overlays: list[SelectionOverlay] = []
        self._active = False
        self.desktop: QImage | None = None
        self.desktop_rect: QRect = QRect()

    @property
    def is_active(self) -> bool:
        return self._active

    def start(self) -> None:
        if self._active:
            return
        desktop = grab_virtual_desktop()
        rect = virtual_desktop_rect()
        self.desktop = desktop
        self.desktop_rect = rect
        self._active = True

        for screen in QGuiApplication.screens():
            geo = screen.geometry()
            offset = geo.topLeft() - rect.topLeft()
            dimmed = QImage(geo.size(), QImage.Format.Format_RGB32)
            dimmed.fill(Qt.GlobalColor.black)
            painter = QPainter(dimmed)
            painter.drawImage(QPoint(0, 0), desktop, QRect(offset, geo.size()))
            painter.fillRect(dimmed.rect(), DIM_COLOR)
            painter.end()
            overlay = SelectionOverlay(desktop, offset, dimmed, geo)
            overlay.selected.connect(self._on_selected)
            overlay.cancelled.connect(self._on_cancelled)
            overlay.show()
            overlay.raise_()
            overlay.activateWindow()
            self._overlays.append(overlay)

    def _close_all(self) -> None:
        overlays, self._overlays = self._overlays, []
        self._active = False
        for overlay in overlays:
            overlay.hide()
            overlay.close()

    def _on_selected(self, rect: QRect) -> None:
        if not self._active:
            return
        self._close_all()
        self.selected.emit(rect)

    def _on_cancelled(self) -> None:
        if not self._active:
            return
        self._close_all()
        self.cancelled.emit()
