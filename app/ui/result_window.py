"""结果窗口与识别中的等待胶囊。"""
from __future__ import annotations

import html
from collections.abc import Sequence

from PySide6.QtCore import QEvent, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.ocr.qr import as_link
from app.ui.fonts import load_app_font
from app.ui.icon import load_icon
from app.ui.theme import enable_acrylic

WINDOW_WIDTH = 560
WINDOW_HEIGHT = 240
MIN_WINDOW_HEIGHT = 140
MAX_WINDOW_HEIGHT = 360
BASE_HEIGHT = 128
LINE_HEIGHT = 22
CHARS_PER_LINE = 34
GAP = 8
BACKGROUND = QColor(32, 32, 32, 235)
BORDER = QColor(255, 255, 255, 28)
ACCENT = QColor("#4cc2ff")
COPIED_HINT = "√ 已复制到剪贴板"
COPIED_COLOR = "#4ade80"
SCROLLBAR_STYLE = (
    "QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }"
    "QScrollBar::handle:vertical { background: rgba(255,255,255,55); border-radius: 3px;"
    " min-height: 24px; }"
    "QScrollBar::handle:vertical:hover { background: rgba(255,255,255,90); }"
    "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
    "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
    "QScrollBar:horizontal { height: 0px; }"
)


def _target_height(text: str) -> int:
    lines = text.count("\n") + 1 if text else 1
    chars_lines = (len(text) + CHARS_PER_LINE - 1) // CHARS_PER_LINE if text else 1
    rows = max(lines, chars_lines)
    return max(MIN_WINDOW_HEIGHT, min(MAX_WINDOW_HEIGHT, BASE_HEIGHT + rows * LINE_HEIGHT))


def _clamp_position(x: int, y: int, w: int, h: int, avail: QRect) -> tuple[int, int]:
    x = max(avail.left(), min(x, avail.right() - w))
    y = max(avail.top(), min(y, avail.bottom() - h))
    return x, y


class ResultWindow(QWidget):
    closed = Signal()
    translate_requested = Signal()

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("星幻OCR")
        self.setWindowIcon(load_icon())
        self._content_height = WINDOW_HEIGHT

        self.text_edit = QPlainTextEdit()
        from app.ui.fonts import RESULT_TEXT_SIZE, load_app_font

        self.text_edit.setFont(QFont(load_app_font(), RESULT_TEXT_SIZE))
        self.text_edit.setPlaceholderText("未识别到文字")
        self.text_edit.setStyleSheet(
            "QPlainTextEdit { background: rgba(0,0,0,90); color: #f2f2f2;"
            " border: 1px solid rgba(255,255,255,30); border-radius: 8px; padding: 8px; }"
            + SCROLLBAR_STYLE
        )

        self.translation_view = QPlainTextEdit()
        self.translation_view.setReadOnly(True)
        self.translation_view.setMaximumHeight(96)
        self.translation_view.setFont(QFont(load_app_font(), RESULT_TEXT_SIZE))
        self.translation_view.setStyleSheet(
            "QPlainTextEdit { background: rgba(74,222,128,18); color: #c8f7d8;"
            " border: 1px solid rgba(74,222,128,60); border-radius: 8px; padding: 6px; }"
            + SCROLLBAR_STYLE
        )
        self.translation_view.setVisible(False)

        self.qr_box = QWidget()
        self.qr_layout = QVBoxLayout(self.qr_box)
        self.qr_layout.setContentsMargins(2, 0, 2, 0)
        self.qr_layout.setSpacing(4)
        self.qr_box.setVisible(False)
        self.qr_labels: list[QLabel] = []

        self.translate_button = QPushButton("翻译")
        self.translate_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.translate_button.setStyleSheet(
            "QPushButton { background: rgba(76,194,255,28); color: #cdefff;"
            " border: 1px solid rgba(76,194,255,70); border-radius: 6px;"
            " padding: 4px 14px; }"
            "QPushButton:hover { background: rgba(76,194,255,50); }"
        )
        self.translate_button.setVisible(False)
        self.translate_button.clicked.connect(self.translate_requested)

        self.copied_label = QLabel(COPIED_HINT)
        self.copied_label.setStyleSheet(f"color: {COPIED_COLOR}; font-size: 12px;")
        self.copied_label.setVisible(False)

        self.copy_button = QPushButton("复制")
        self.close_button = QPushButton("关闭")
        for btn in (self.copy_button, self.close_button):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { background: rgba(255,255,255,20); color: #f2f2f2;"
                " border: 1px solid rgba(255,255,255,30); border-radius: 6px;"
                " padding: 4px 14px; }"
                "QPushButton:hover { background: rgba(255,255,255,40); }"
            )
        self.copy_button.clicked.connect(self.copy_text)
        self.close_button.clicked.connect(self.close_window)

        buttons = QHBoxLayout()
        buttons.addWidget(self.translate_button)
        buttons.addWidget(self.copied_label)
        buttons.addStretch(1)
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.close_button)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)
        root.addWidget(self.text_edit, 1)
        root.addWidget(self.qr_box)
        root.addWidget(self.translation_view)
        root.addLayout(buttons)

    # --- 对外 ---
    def show_result(
        self, text: str, anchor: QRect, copied: bool = False, qr_texts: Sequence[str] = ()
    ) -> None:
        qr_items = [item for item in qr_texts if item and item.strip()]
        display = text if text.strip() else "\n".join(item.strip() for item in qr_items)
        self.text_edit.setPlainText(display)
        self._content_height = _target_height(display)
        self._set_qr_items(qr_items)
        self.copy_button.setText("复制")
        self.copied_label.setVisible(copied)
        self.translation_view.setVisible(False)
        self.translation_view.clear()
        self._place(anchor)
        self.show()
        self.raise_()
        self.activateWindow()
        self.text_edit.setFocus()

    def set_translation_available(self, available: bool) -> None:
        self.translate_button.setVisible(available)

    def show_translation(self, text: str) -> None:
        self.translation_view.setPlainText(text)
        self.translation_view.setVisible(True)
        self.adjustSize()
        self.resize(self.width(), max(self.height(), 320))

    def _set_qr_items(self, items: Sequence[str]) -> None:
        for label in self.qr_labels:
            self.qr_layout.removeWidget(label)
            label.deleteLater()
        self.qr_labels = []
        for item in items:
            value = item.strip()
            link = as_link(value)
            if link is not None:
                href = html.escape(link, quote=True)
                label = QLabel(
                    f'<a href="{href}" style="color: #7fd7ff;">已检测到二维码</a>'
                )
                label.setTextFormat(Qt.TextFormat.RichText)
                label.setOpenExternalLinks(True)
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
                label.setStyleSheet(
                    "QLabel { background: rgba(76,194,255,26);"
                    " border: 1px solid rgba(76,194,255,70); border-radius: 10px;"
                    " padding: 3px 10px; }"
                )
                label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
            else:
                label = QLabel("已检测到二维码")
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                label.setStyleSheet(
                    "color: #f2f2f2; background: rgba(255,255,255,14);"
                    " border: 1px solid rgba(255,255,255,40); border-radius: 10px;"
                    " padding: 3px 10px;"
                )
                label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
            label.setWordWrap(True)
            label.setFont(QFont(load_app_font(), 12))
            self.qr_layout.addWidget(label)
            self.qr_labels.append(label)
        self.qr_box.setVisible(bool(self.qr_labels))

    def copy_text(self) -> None:
        QGuiApplication.clipboard().setText(self.text_edit.toPlainText())
        self.copy_button.setText("已复制")
        self.copied_label.setVisible(True)

    def close_window(self) -> None:
        self.hide()
        self.closed.emit()

    # --- 内部 ---
    def _place(self, anchor: QRect) -> None:
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        width = min(WINDOW_WIDTH, max(320, anchor.width()))
        height = self._content_height
        x = anchor.center().x() - width // 2
        y = anchor.bottom() + GAP
        if y + height > avail.bottom():
            y = anchor.top() - height - GAP
        x, y = _clamp_position(x, y, width, height, avail)
        self.setGeometry(x, y, width, height)

    # --- 拖动窗口（无边框，需要自己处理） ---
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        event.accept()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(BACKGROUND)
        painter.setPen(QPen(BORDER, 1))
        painter.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 10, 10)
        painter.end()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        enable_acrylic(self)
        app = QGuiApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        app = QGuiApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    def event(self, event) -> bool:  # noqa: N802
        # 点到别的程序/桌面时，本进程收不到鼠标事件，但窗口会失去激活——这才是可靠信号
        if event.type() == QEvent.Type.WindowDeactivate and self.isVisible():
            self.close_window()
            return True
        return super().event(event)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        """点到窗口外面就关掉（关闭按钮保持不变）。"""
        if event.type() == QEvent.Type.MouseButtonPress and self.isVisible():
            try:
                global_pos = event.globalPosition().toPoint()
            except AttributeError:
                return False
            if not self.geometry().contains(global_pos):
                self.close_window()
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.close_window()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self.copy_text()
            return
        super().keyPressEvent(event)


class LoadingChip(QWidget):
    """识别中的占位胶囊：不抢焦点、不吃鼠标。"""

    BARS = (0.6, 0.8, 0.4)

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.resize(180, 64)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._spin)

    def show_at(self, anchor: QRect) -> None:
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        x = anchor.right() - self.width()
        y = anchor.bottom() + GAP
        if y + self.height() > avail.bottom():
            y = anchor.top() - self.height() - GAP
        x, y = _clamp_position(x, y, self.width(), self.height(), avail)
        self.move(x, y)
        self.show()
        self.raise_()
        self._timer.start()

    def hide_chip(self) -> None:
        self._timer.stop()
        self.hide()

    def _spin(self) -> None:
        self._angle = (self._angle + 12) % 360
        self.update()

    # --- 拖动窗口（无边框，需要自己处理） ---
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        event.accept()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(BACKGROUND)
        painter.setPen(QPen(BORDER, 1))
        painter.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 10, 10)

        painter.setPen(QPen(ACCENT, 2))
        painter.drawArc(QRectF(14, 22, 20, 20), self._angle * 16, 270 * 16)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 70))
        for index, ratio in enumerate(self.BARS):
            width = int(110 * ratio)
            painter.drawRoundedRect(QRectF(48, 16 + index * 12, width, 6), 3, 3)
        painter.end()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        enable_acrylic(self)
