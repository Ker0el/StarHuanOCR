import pytest
from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtGui import QImage

from app.config import Config
from app.ocr.engine import OcrResult, OcrWorker
from app.overlay import OverlayController
from app.pipeline import Pipeline
from app.ui.result_window import LoadingChip, ResultWindow


class _StubTranslator(QObject):
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.calls = []

    def translate_async(self, text, key):
        self.calls.append((text, key))


def make_pipeline(config=None, translator=None) -> Pipeline:
    worker = OcrWorker(lambda: None)
    overlay = OverlayController()
    overlay.desktop = QImage(200, 100, QImage.Format.Format_RGB32)
    overlay.desktop_rect = QRect(0, 0, 200, 100)
    pipe = Pipeline(config or Config(), worker, overlay, ResultWindow(), LoadingChip(),
                    translator=translator)
    return pipe


@pytest.mark.parametrize("text", ["", "   "])
def test_pipeline_ignores_blank_result(qtbot, text, monkeypatch):
    pipe = make_pipeline()
    copied = []
    monkeypatch.setattr(pipe, "_copy", lambda t: copied.append(t))
    pipe._on_result(OcrResult(text=text, elapsed_ms=10, device="cpu", line_count=0))
    assert copied == []


def test_chip_not_left_visible_when_result_is_fast(qtbot):
    pipe = make_pipeline()
    pipe._on_selection(QRect(10, 10, 100, 50))
    pipe._on_result(OcrResult(text="你好", elapsed_ms=20, device="cpu", line_count=1))
    qtbot.wait(250)
    assert pipe.chip.isVisible() is False


def test_trigger_capture_refused_when_worker_failed(qtbot, monkeypatch):
    pipe = make_pipeline()
    pipe.worker.mark_failed()
    started = []
    monkeypatch.setattr(pipe.overlay, "start", lambda: started.append(1))
    messages = []
    pipe.status_changed.connect(messages.append)
    pipe.trigger_capture()
    assert started == []
    assert messages


def test_translate_button_hidden_without_key(qtbot):
    pipe = make_pipeline(Config(translation_enabled=True, deepseek_api_key=""))
    pipe._on_result(OcrResult(text="你好", elapsed_ms=10, device="cpu", line_count=1))
    assert pipe.window.translate_button.isHidden() is True


def test_translate_button_shown_with_key(qtbot):
    pipe = make_pipeline(Config(translation_enabled=True, deepseek_api_key="sk-x"), _StubTranslator())
    pipe._on_result(OcrResult(text="你好", elapsed_ms=10, device="cpu", line_count=1))
    assert pipe.window.translate_button.isHidden() is False


def test_auto_translate_triggers_request(qtbot):
    translator = _StubTranslator()
    pipe = make_pipeline(Config(translation_enabled=True, deepseek_api_key="sk-x", auto_translate=True), translator)
    pipe._on_result(OcrResult(text="Hello", elapsed_ms=10, device="cpu", line_count=1))
    assert translator.calls and translator.calls[0][0] == "Hello"


def test_translation_result_goes_to_window(qtbot):
    translator = _StubTranslator()
    pipe = make_pipeline(Config(translation_enabled=True, deepseek_api_key="sk-x"), translator)
    pipe._on_result(OcrResult(text="Hello", elapsed_ms=10, device="cpu", line_count=1))
    pipe.window.translate_button.click()
    assert translator.calls
    translator.finished.emit("你好")
    assert pipe.window.translation_view.toPlainText() == "你好"


def test_qr_only_result_shows_link_and_copies(qtbot, monkeypatch):
    pipe = make_pipeline()
    copied = []
    monkeypatch.setattr(pipe, "_copy", lambda t: copied.append(t))
    url = "https://example.com/qr"
    pipe._on_result(
        OcrResult(text="", elapsed_ms=10, device="cpu", line_count=0, qr_texts=(url,))
    )
    assert copied == [url]
    assert pipe.window.qr_box.isHidden() is False
    assert len(pipe.window.qr_labels) == 1
    assert "example.com/qr" in pipe.window.qr_labels[0].text()
    assert pipe.window.text_edit.toPlainText() == url


def test_qr_with_text_shows_both_without_auto_translate(qtbot):
    translator = _StubTranslator()
    pipe = make_pipeline(
        Config(translation_enabled=True, deepseek_api_key="sk-x", auto_translate=True), translator
    )
    pipe._on_result(
        OcrResult(text="扫码关注", elapsed_ms=10, device="cpu", line_count=1, qr_texts=("https://example.com",))
    )
    assert pipe.window.text_edit.toPlainText() == "扫码关注"
    assert len(pipe.window.qr_labels) == 1
    assert translator.calls and translator.calls[0][0] == "扫码关注"


def test_qr_only_hides_translate_button(qtbot):
    pipe = make_pipeline(Config(translation_enabled=True, deepseek_api_key="sk-x"), _StubTranslator())
    pipe._on_result(
        OcrResult(text="", elapsed_ms=10, device="cpu", line_count=0, qr_texts=("https://example.com",))
    )
    assert pipe.window.translate_button.isHidden() is True


def test_selection_passes_expanded_qr_fallback(qtbot, monkeypatch):
    pipe = make_pipeline()
    pipe.overlay.desktop = QImage(200, 100, QImage.Format.Format_RGB32)
    pipe.overlay.desktop_rect = QRect(0, 0, 200, 100)
    calls = []
    monkeypatch.setattr(pipe.worker, "submit", lambda image, fb=None: calls.append((image, fb)))
    pipe._on_selection(QRect(50, 30, 40, 20))
    assert len(calls) == 1
    image, fallback = calls[0]
    assert fallback is not None
    assert fallback.image.shape[:2] == (30, 60)
    assert fallback.selection == (10.0, 5.0, 50.0, 25.0)


def test_qr_disabled_skips_fallback(qtbot, monkeypatch):
    pipe = make_pipeline(Config(qr_enabled=False))
    pipe.overlay.desktop = QImage(200, 100, QImage.Format.Format_RGB32)
    pipe.overlay.desktop_rect = QRect(0, 0, 200, 100)
    calls = []
    monkeypatch.setattr(pipe.worker, "submit", lambda image, fb=None: calls.append((image, fb)))
    pipe._on_selection(QRect(50, 30, 40, 20))
    assert calls and calls[0][1] is None
