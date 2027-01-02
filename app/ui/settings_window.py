"""设置窗口：快捷键 / 行为 / 识别 / 通用。"""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, Signal

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME, APP_VERSION
from app.config import Config, save_config
from app.hotkey import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    MOD_WIN,
    hotkey_to_string,
    parse_hotkey,
    qt_key_to_vk,
)
from app.ui.icon import load_icon
from app.ui.theme import enable_acrylic
from app.winapi import set_autostart

from qfluentwidgets import SwitchButton

DEVICE_LABELS = {
    "cuda": "GPU · CUDA",
    "dml": "GPU · DirectML",
}


def device_label_text(device: str, prefer_gpu: bool) -> str:
    if device in DEVICE_LABELS:
        return DEVICE_LABELS[device]
    if prefer_gpu:
        return "CPU（当前运行库不带 GPU 支持）"
    return "CPU（设置里已关闭 GPU）"


GROUP_STYLE = """
QFrame#group { background: rgba(255,255,255,8); border: 1px solid rgba(255,255,255,24);
               border-radius: 8px; }
QLabel { color: #e8e8e8; }
QLabel#hint { color: #9a9a9a; font-size: 11px; }
QLabel#error { color: #ff6b6b; font-size: 11px; }
QLineEdit { background: rgba(0,0,0,90); color: #f2f2f2; border: 1px solid rgba(255,255,255,30);
            border-radius: 6px; padding: 4px 8px; }
QComboBox { background: rgba(0,0,0,90); color: #f2f2f2; border: 1px solid rgba(255,255,255,30);
            border-radius: 6px; padding: 3px 8px; }
QComboBox QAbstractItemView { background: #262626; color: #f2f2f2; }
"""


def make_switch() -> "SwitchButton":
    switch = SwitchButton()
    try:
        switch.setOnText("开")
        switch.setOffText("关")
    except Exception:
        pass
    return switch


class HotkeyEdit(QLineEdit):
    """点入后按键即录制，非法组合回调交给父窗口处理。"""

    recorded = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        # 按虚拟键码取值：Windows 下 Ctrl+字母 的 event.text() 是控制字符，
        # 且 PrintScreen 等键根本没有文本。
        vk = qt_key_to_vk(event.key(), event.modifiers())
        if vk is None:
            return
        mods = 0
        m = event.modifiers()
        if m & Qt.KeyboardModifier.ControlModifier:
            mods |= MOD_CONTROL
        if m & Qt.KeyboardModifier.AltModifier:
            mods |= MOD_ALT
        if m & Qt.KeyboardModifier.ShiftModifier:
            mods |= MOD_SHIFT
        if m & Qt.KeyboardModifier.MetaModifier:
            mods |= MOD_WIN
        self.recorded.emit(hotkey_to_string(mods, vk))


class SettingsWindow(QWidget):
    changed = Signal(object)
    hotkey_rejected = Signal(str)
    update_check_requested = Signal()

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.setWindowTitle(f"{APP_NAME} 设置")
        self.setWindowIcon(load_icon())
        self.setStyleSheet(GROUP_STYLE)
        self.setMinimumWidth(460)
        self._config = Config()

        self.hotkey_edit = HotkeyEdit()
        self.hotkey_edit.recorded.connect(self._apply_hotkey_text)
        self.hotkey_hint = QLabel("支持任意按键与组合键；裸键会接管该键，影响正常输入")
        self.hotkey_hint.setObjectName("hint")
        self.hotkey_error = QLabel("")
        self.hotkey_error.setObjectName("error")
        self.hotkey_error.setWordWrap(True)
        self.hotkey_error.setVisible(False)

        self.auto_copy_switch = make_switch()
        self.show_result_switch = make_switch()
        self.prefer_gpu_switch = make_switch()
        self.qr_switch = make_switch()
        self.autostart_switch = make_switch()
        self.update_switch = make_switch()

        self.precision_combo = QComboBox()
        self.precision_combo.addItem("自动", "auto")
        self.precision_combo.addItem("快速（small）", "fast")
        self.precision_combo.addItem("高精度（medium）", "high")

        self.translation_switch = make_switch()
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("sk-...")
        self.api_key_link = QLabel(
            '<a href="https://platform.deepseek.com/api_keys" '
            'style="color:#4cc2ff; text-decoration:none;">申请 Key</a>'
        )
        self.api_key_link.setTextFormat(Qt.TextFormat.RichText)
        self.api_key_link.setOpenExternalLinks(True)
        self.api_key_link.setToolTip("https://platform.deepseek.com/api_keys")
        self.api_key_link.setCursor(Qt.CursorShape.PointingHandCursor)
        key_row = QWidget()
        key_layout = QHBoxLayout(key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.setSpacing(8)
        key_layout.addWidget(self.api_key_edit, 1)
        key_layout.addWidget(self.api_key_link)
        self.auto_translate_switch = make_switch()

        self.translation_details = QWidget()
        details_form = QFormLayout(self.translation_details)
        details_form.setContentsMargins(0, 0, 0, 0)
        details_form.addRow(QLabel("DeepSeek API Key"), key_row)
        details_form.addRow(QLabel("自动翻译"), self.auto_translate_switch)
        self.translation_details.setVisible(False)

        self.device_label = QLabel("CPU")
        self.version_label = QLabel(f"{APP_NAME} v{APP_VERSION}")
        self.version_label.setObjectName("hint")
        self.homepage_label = QLabel(
            '<a href="https://github.com/Ker0el/StarHuanOCR" '
            'style="color:#4cc2ff; text-decoration:none;">github.com/Ker0el/StarHuanOCR</a>'
        )
        self.homepage_label.setTextFormat(Qt.TextFormat.RichText)
        self.homepage_label.setOpenExternalLinks(True)
        self.homepage_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_button = QPushButton("检查更新")
        self.update_button.setMaximumWidth(120)
        self.update_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_button.setStyleSheet(
            "QPushButton { background: rgba(76,194,255,28); color: #cdefff;"
            " border: 1px solid rgba(76,194,255,70); border-radius: 6px;"
            " padding: 4px 14px; }"
            "QPushButton:hover { background: rgba(76,194,255,50); }"
        )
        self.update_button.clicked.connect(self.update_check_requested)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)
        root.addWidget(
            self._group(
                "快捷键",
                [
                    ("截图并识别", self.hotkey_edit),
                    ("", self.hotkey_hint),
                    ("", self.hotkey_error),
                ],
            )
        )
        root.addWidget(
            self._group(
                "行为",
                [
                    ("自动复制到剪贴板", self.auto_copy_switch),
                    ("识别后弹出结果窗口", self.show_result_switch),
                ],
            )
        )
        root.addWidget(
            self._group(
                "翻译",
                [
                    ("启用翻译（DeepSeek）", self.translation_switch),
                    ("", self.translation_details),
                ],
            )
        )
        root.addWidget(
            self._group(
                "识别",
                [
                    ("优先使用 GPU", self.prefer_gpu_switch),
                    ("识别二维码", self.qr_switch),
                    ("识别精度", self.precision_combo),
                    ("当前设备", self.device_label),
                ],
            )
        )
        root.addWidget(
            self._group(
                "通用",
                [
                    ("开机自启", self.autostart_switch),
                    ("自动检查更新", self.update_switch),
                ],
            )
        )
        root.addWidget(
            self._group(
                "关于",
                [
                    ("版本", self.version_label),
                    ("项目主页", self.homepage_label),
                    ("更新", self.update_button),
                ],
            )
        )
        self.author_label = QLabel(
            '作者：<a href="https://space.bilibili.com/177308205" '
            'style="color:#4cc2ff; text-decoration:none;">星空</a>'
        )
        self.author_label.setObjectName("hint")
        self.author_label.setTextFormat(Qt.TextFormat.RichText)
        self.author_label.setOpenExternalLinks(True)
        self.author_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        root.addStretch(1)
        root.addWidget(self.author_label)

        self.auto_copy_switch.checkedChanged.connect(lambda v: self._update(auto_copy=v))
        self.show_result_switch.checkedChanged.connect(lambda v: self._update(show_result=v))
        self.prefer_gpu_switch.checkedChanged.connect(lambda v: self._update(prefer_gpu=v))
        self.qr_switch.checkedChanged.connect(lambda v: self._update(qr_enabled=v))
        self.autostart_switch.checkedChanged.connect(self._on_autostart)
        self.update_switch.checkedChanged.connect(lambda v: self._update(check_updates=v))
        self.translation_switch.checkedChanged.connect(self._on_translation_toggled)
        self.auto_translate_switch.checkedChanged.connect(lambda v: self._update(auto_translate=v))
        self.api_key_edit.editingFinished.connect(
            lambda: self._update(deepseek_api_key=self.api_key_edit.text().strip())
        )
        self.precision_combo.currentIndexChanged.connect(
            lambda _: self._update(precision=self.precision_combo.currentData())
        )

    # --- 对外 ---
    def open(self, settings: Config, device: str) -> None:
        # 拷贝一份再编辑，避免直接改动调用方持有的对象，改动通过 changed 信号回传
        self._config = replace(settings)
        widgets = (
            self.translation_switch,
            self.auto_translate_switch,
            self.auto_copy_switch,
            self.show_result_switch,
            self.prefer_gpu_switch,
            self.qr_switch,
            self.autostart_switch,
            self.update_switch,
            self.precision_combo,
        )
        for widget in widgets:
            widget.blockSignals(True)
        self.hotkey_edit.setText(settings.hotkey)
        self.auto_copy_switch.setChecked(settings.auto_copy)
        self.show_result_switch.setChecked(settings.show_result)
        self.prefer_gpu_switch.setChecked(settings.prefer_gpu)
        self.qr_switch.setChecked(settings.qr_enabled)
        self.autostart_switch.setChecked(settings.autostart)
        self.update_switch.setChecked(settings.check_updates)
        self.translation_switch.setChecked(settings.translation_enabled)
        self.auto_translate_switch.setChecked(settings.auto_translate)
        self.api_key_edit.setText(settings.deepseek_api_key)
        index = self.precision_combo.findData(settings.precision)
        self.precision_combo.setCurrentIndex(max(index, 0))
        for widget in widgets:
            widget.blockSignals(False)
        self.translation_details.setVisible(settings.translation_enabled)
        self.device_label.setText(device_label_text(device, settings.prefer_gpu))
        self.clear_hotkey_error()
        self.show()
        self.raise_()
        self.activateWindow()

    def show_hotkey_error(self, message: str, revert_to: str | None = None) -> None:
        if revert_to is not None:
            self.hotkey_edit.blockSignals(True)
            self.hotkey_edit.setText(revert_to)
            self.hotkey_edit.blockSignals(False)
            self._config = replace(self._config, hotkey=revert_to)
        self.hotkey_error.setText(message)
        self.hotkey_error.setVisible(True)

    def clear_hotkey_error(self) -> None:
        self.hotkey_error.clear()
        self.hotkey_error.setVisible(False)

    def _apply_hotkey_text(self, text: str) -> None:
        try:
            parse_hotkey(text)
        except ValueError as exc:
            self.show_hotkey_error(str(exc))
            self.hotkey_rejected.emit(str(exc))
            return
        self.clear_hotkey_error()
        self.hotkey_edit.setText(text)
        self._update(hotkey=text)

    # --- 内部 ---
    def _group(self, title: str, rows: list[tuple[str, QWidget]]) -> QWidget:
        frame = QFrame()
        frame.setObjectName("group")
        layout = QFormLayout(frame)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        heading = QLabel(title)
        heading.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
        layout.addRow(heading)
        for label, widget in rows:
            if not label:
                layout.addRow(widget)
                continue
            row = QHBoxLayout()
            row.addWidget(widget, 1)
            layout.addRow(QLabel(label), row)
        return frame

    def _update(self, **kwargs) -> None:
        for key, value in kwargs.items():
            setattr(self._config, key, value)
        save_config(self._config)
        self.changed.emit(self._config)

    def _on_translation_toggled(self, enabled: bool) -> None:
        self.translation_details.setVisible(enabled)
        self._update(translation_enabled=enabled)

    def _on_autostart(self, enabled: bool) -> None:
        set_autostart(enabled)
        self._update(autostart=enabled)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        enable_acrylic(self)
