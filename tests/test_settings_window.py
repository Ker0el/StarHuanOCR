from app.config import Config
from app.ui.settings_window import SettingsWindow


def test_settings_defaults_to_config_hotkey(qtbot):
    w = SettingsWindow()
    qtbot.addWidget(w)
    w.open(Config(hotkey="F1"), "cpu")
    assert w.hotkey_edit.text() == "F1"


def test_settings_accepts_bare_letter_hotkey(qtbot):
    w = SettingsWindow()
    qtbot.addWidget(w)
    w.open(Config(hotkey="F1"), "cpu")
    w._apply_hotkey_text("Q")
    assert w.hotkey_edit.text() == "Q"


def test_hotkey_edit_records_ctrl_letter_via_keycode(qtbot):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from app.ui.settings_window import HotkeyEdit

    edit = HotkeyEdit()
    qtbot.addWidget(edit)
    recorded = []
    edit.recorded.connect(recorded.append)
    # 真实环境里 Ctrl+Q 的 text() 是 \x11，不是 'q'
    edit.keyPressEvent(
        QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Q, Qt.KeyboardModifier.ControlModifier, "\x11")
    )
    assert recorded == ["Ctrl+Q"]


def test_open_does_not_write_autostart(qtbot, monkeypatch):
    from app.ui import settings_window as module

    calls = []
    monkeypatch.setattr(module, "set_autostart", lambda enabled: calls.append(enabled))
    w = module.SettingsWindow()
    qtbot.addWidget(w)
    w.open(Config(autostart=True), "cpu")
    assert calls == []


def test_device_label_explains_cpu_fallback():
    from app.ui.settings_window import device_label_text

    assert device_label_text("cuda", True) == "GPU · CUDA"
    assert device_label_text("dml", True) == "GPU · DirectML"
    assert device_label_text("cpu", True) == "CPU（当前运行库不带 GPU 支持）"
    assert device_label_text("cpu", False) == "CPU（设置里已关闭 GPU）"


def test_hotkey_edit_records_printscreen(qtbot):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from app.ui.settings_window import HotkeyEdit

    edit = HotkeyEdit()
    qtbot.addWidget(edit)
    recorded = []
    edit.recorded.connect(recorded.append)
    edit.keyPressEvent(
        QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Print, Qt.KeyboardModifier.NoModifier, "")
    )
    assert recorded == ["PrintScreen"]


def test_hotkey_edit_records_ctrl_space(qtbot):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from app.ui.settings_window import HotkeyEdit

    edit = HotkeyEdit()
    qtbot.addWidget(edit)
    recorded = []
    edit.recorded.connect(recorded.append)
    edit.keyPressEvent(
        QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier, " ")
    )
    assert recorded == ["Ctrl+Space"]


def test_settings_shows_author_link(qtbot):
    w = SettingsWindow()
    qtbot.addWidget(w)
    assert "space.bilibili.com/177308205" in w.author_label.text()
    assert w.author_label.openExternalLinks() is True


def test_translation_details_hidden_until_enabled(qtbot):
    w = SettingsWindow()
    qtbot.addWidget(w)
    w.open(Config(), "cpu")
    assert w.translation_details.isHidden() is True
    w.translation_switch.setChecked(True)
    assert w.translation_details.isHidden() is False


def test_api_key_change_is_saved(qtbot, tmp_path, monkeypatch):
    from app.ui import settings_window as module

    saved = []
    monkeypatch.setattr(module, "save_config", lambda cfg, *a, **k: saved.append(cfg.deepseek_api_key))
    w = module.SettingsWindow()
    qtbot.addWidget(w)
    w.open(Config(translation_enabled=True), "cpu")
    w.api_key_edit.setText("sk-xyz")
    w.api_key_edit.editingFinished.emit()
    assert "sk-xyz" in saved


def test_api_key_apply_link_points_to_deepseek_console(qtbot):
    w = SettingsWindow()
    qtbot.addWidget(w)
    assert "https://platform.deepseek.com/api_keys" in w.api_key_link.text()
    assert w.api_key_link.openExternalLinks() is True


def test_qr_switch_follows_config_and_saves(qtbot, monkeypatch):
    from app.ui import settings_window as module

    saved = []
    real_update = module.SettingsWindow._update

    w = module.SettingsWindow()
    qtbot.addWidget(w)
    monkeypatch.setattr(module, "save_config", lambda cfg, *a, **k: saved.append(cfg))
    w.open(Config(qr_enabled=False), "cpu")
    assert w.qr_switch.isChecked() is False
    w.qr_switch.setChecked(True)
    assert saved and saved[-1].qr_enabled is True


def test_about_group_has_version_homepage_and_update_button(qtbot):
    w = SettingsWindow()
    qtbot.addWidget(w)
    w.open(Config(), "cpu")
    assert "v" in w.version_label.text()
    assert "github.com/Ker0el/StarHuanOCR" in w.homepage_label.text()
    calls = []
    w.update_check_requested.connect(lambda: calls.append(1))
    w.update_button.click()
    assert calls == [1]


def test_hotkey_conflict_reverts_and_shows_inline_error(qtbot):
    w = SettingsWindow()
    qtbot.addWidget(w)
    w.open(Config(hotkey="F1"), "cpu")
    assert w.hotkey_error.isHidden() is True
    w.show_hotkey_error("快捷键 F2 被占用，已保留原键 F1。", revert_to="F1")
    assert w.hotkey_error.isVisible() is True
    assert "被占用" in w.hotkey_error.text()
    assert w.hotkey_edit.text() == "F1"
    w.clear_hotkey_error()
    assert w.hotkey_error.isHidden() is True


def test_invalid_hotkey_text_shows_inline_error(qtbot):
    w = SettingsWindow()
    qtbot.addWidget(w)
    w.open(Config(hotkey="F1"), "cpu")
    w._apply_hotkey_text("NotAKey")
    assert w.hotkey_error.isHidden() is False
