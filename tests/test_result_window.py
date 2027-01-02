from PySide6.QtCore import QRect, Qt

from app.ui.result_window import ResultWindow


def test_show_result_sets_editable_text(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("第一行\n第二行", QRect(100, 100, 200, 50))
    assert w.text_edit.toPlainText() == "第一行\n第二行"
    assert w.text_edit.isReadOnly() is False


def test_escape_hides_window(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("x", QRect(0, 0, 10, 10))
    qtbot.keyClick(w, Qt.Key.Key_Escape)
    assert w.isVisible() is False


def test_copied_hint_shown_when_auto_copied(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("你好", QRect(0, 0, 10, 10), copied=True)
    assert w.copied_label.isHidden() is False
    assert w.copied_label.text() == "√ 已复制到剪贴板"


def test_copied_hint_hidden_for_new_result_without_copy(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("你好", QRect(0, 0, 10, 10), copied=True)
    w.show_result("再来", QRect(0, 0, 10, 10), copied=False)
    assert w.copied_label.isHidden() is True


def test_copy_button_shows_hint(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("你好", QRect(0, 0, 10, 10), copied=False)
    w.copy_text()
    assert w.copied_label.isHidden() is False


def test_click_outside_closes_window(qtbot):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent

    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("你好", QRect(200, 200, 120, 40))
    inside = w.geometry()
    outside = QPointF(inside.right() + 200, inside.bottom() + 200)
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(5, 5),
        outside,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    w.eventFilter(w, event)
    assert w.isVisible() is False


def test_click_inside_keeps_window(qtbot):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent

    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("你好", QRect(200, 200, 120, 40))
    local = QPointF(10, 10)
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        local,
        QPointF(w.geometry().topLeft()) + local,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    w.eventFilter(w, event)
    assert w.isVisible() is True


def test_result_text_uses_larger_font(qtbot):
    from app.ui.fonts import RESULT_TEXT_SIZE

    w = ResultWindow()
    qtbot.addWidget(w)
    assert w.text_edit.font().pointSize() == RESULT_TEXT_SIZE


def test_window_can_be_dragged(qtbot):
    from PySide6.QtCore import QEvent, QPoint, QPointF
    from PySide6.QtGui import QMouseEvent

    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("你好", QRect(200, 200, 120, 40))
    before = w.pos()
    press_global = QPointF(w.mapToGlobal(QPoint(10, 10)))
    w.mousePressEvent(
        QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(10, 10), press_global,
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier)
    )
    move_global = QPointF(press_global.x() + 60, press_global.y() + 40)
    w.mouseMoveEvent(
        QMouseEvent(QEvent.Type.MouseMove, QPointF(70, 50), move_global,
                    Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier)
    )
    assert w.pos() != before


def test_window_closes_when_deactivated(qtbot):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication

    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("你好", QRect(200, 200, 120, 40))
    assert w.isVisible() is True
    QApplication.sendEvent(w, QEvent(QEvent.Type.WindowDeactivate))
    assert w.isVisible() is False


def test_translate_button_hidden_until_available(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("Hello", QRect(0, 0, 10, 10))
    assert w.translate_button.isHidden() is True
    w.set_translation_available(True)
    assert w.translate_button.isHidden() is False


def test_translate_button_emits_signal(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("Hello", QRect(0, 0, 10, 10))
    w.set_translation_available(True)
    calls = []
    w.translate_requested.connect(lambda: calls.append(1))
    w.translate_button.click()
    assert calls == [1]


def test_show_translation_fills_view(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("Hello", QRect(0, 0, 10, 10))
    w.show_translation("你好")
    assert w.translation_view.toPlainText() == "你好"
    assert w.translation_view.isHidden() is False


def test_new_result_hides_previous_translation(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("Hello", QRect(0, 0, 10, 10))
    w.show_translation("你好")
    w.show_result("World", QRect(0, 0, 10, 10))
    assert w.translation_view.isHidden() is True


def test_show_result_with_qr_link_builds_clickable_label(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("", QRect(100, 100, 200, 50), qr_texts=("https://example.com/x",))
    assert w.qr_box.isHidden() is False
    assert len(w.qr_labels) == 1
    label = w.qr_labels[0]
    assert label.openExternalLinks() is True
    assert 'href="https://example.com/x"' in label.text()
    assert w.text_edit.toPlainText() == "https://example.com/x"


def test_show_result_with_www_qr_prefixes_https(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("", QRect(0, 0, 10, 10), qr_texts=("www.example.com",))
    assert 'href="https://www.example.com"' in w.qr_labels[0].text()


def test_show_result_without_qr_hides_qr_box(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("", QRect(0, 0, 10, 10), qr_texts=("https://example.com",))
    w.show_result("普通文字", QRect(0, 0, 10, 10))
    assert w.qr_box.isHidden() is True
    assert w.qr_labels == []


def test_show_result_non_link_qr_shows_detected_hint(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("", QRect(0, 0, 10, 10), qr_texts=("weixin://dl/scan",))
    assert w.qr_labels[0].text() == "已检测到二维码"
    assert w.text_edit.toPlainText() == "weixin://dl/scan"


def test_show_result_link_qr_uses_detected_prefix(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("", QRect(0, 0, 10, 10), qr_texts=("https://example.com",))
    assert w.qr_labels[0].text() == (
        '<a href="https://example.com" style="color: #7fd7ff;">已检测到二维码</a>'
    )


def test_window_height_grows_with_more_text(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    w.show_result("一行", QRect(0, 0, 10, 10))
    short_height = w.height()
    w.show_result("\n".join(f"第{i}行" for i in range(8)), QRect(0, 0, 10, 10))
    assert w.height() > short_height
    assert w.height() <= 360


def test_scrollbars_styled_dark(qtbot):
    w = ResultWindow()
    qtbot.addWidget(w)
    assert "QScrollBar" in w.text_edit.styleSheet()
    assert "QScrollBar" in w.translation_view.styleSheet()
