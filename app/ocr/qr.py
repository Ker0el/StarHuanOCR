"""从截图中解码二维码内容。"""
from __future__ import annotations

from urllib.parse import urlsplit

import cv2
import numpy as np

MAX_SIDE = 1600
SMALL_SIDE = 480

_wechat_detector = None
_wechat_checked = False


def _to_gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return image
    channels = image.shape[2]
    if channels == 4:
        return cv2.cvtColor(image, cv2.COLOR_RGBA2GRAY)
    if channels == 3:
        return cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    return image[:, :, 0]


def _to_bgr(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    channels = image.shape[2]
    if channels == 4:
        return cv2.cvtColor(image, cv2.COLOR_RGBA2BGR)
    if channels == 3:
        return cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    return cv2.cvtColor(image[:, :, 0], cv2.COLOR_GRAY2BGR)


def _get_wechat_detector():
    global _wechat_detector, _wechat_checked
    if not _wechat_checked:
        _wechat_checked = True
        try:
            module = getattr(cv2, "wechat_qrcode", None)
            if module is not None:
                _wechat_detector = module.WeChatQRCode()
        except Exception:
            _wechat_detector = None
    return _wechat_detector


def _detect_wechat(bgr: np.ndarray) -> list[str]:
    detector = _get_wechat_detector()
    if detector is None:
        return []
    try:
        texts, _points = detector.detectAndDecode(bgr)
    except cv2.error:
        return []
    return [str(text) for text in texts if text]


def _detect(gray: np.ndarray) -> list[str]:
    detector = cv2.QRCodeDetector()
    try:
        ok, infos, _pts, _straight = detector.detectAndDecodeMulti(gray)
    except cv2.error:
        return []
    if not ok:
        return []
    return [str(info) for info in infos if info]


def decode_qr(image: np.ndarray) -> list[str]:
    """返回图片中所有二维码文本，保持出现顺序并去重。失败时返回空列表。"""
    if image is None or getattr(image, "size", 0) == 0:
        return []
    try:
        gray = _to_gray(image)
        bgr = _to_bgr(image)
    except Exception:
        return []
    height, width = gray.shape[:2]
    if height <= 0 or width <= 0:
        return []
    scale = min(1.0, MAX_SIDE / max(height, width))
    if scale < 1.0:
        size = (max(1, int(width * scale)), max(1, int(height * scale)))
        gray = cv2.resize(gray, size, interpolation=cv2.INTER_AREA)
        bgr = cv2.resize(bgr, size, interpolation=cv2.INTER_AREA)
    try:
        found = _detect_wechat(bgr)
        if not found:
            found = _detect(gray)
        if not found:
            # 分辨率太低时放大再试一次；二维码识别对缩放不敏感
            factor = 2.0 if max(gray.shape[:2]) <= SMALL_SIDE else 1.5
            up = cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
            found = _detect(up)
            if not found:
                up_bgr = cv2.resize(bgr, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
                found = _detect_wechat(up_bgr)
    except cv2.error:
        return []

    seen: set[str] = set()
    result: list[str] = []
    for value in found:
        value = value.strip()
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def as_link(text: str) -> str | None:
    """把二维码内容转成可打开的 http(s) 链接；不是链接时返回 None。"""
    value = (text or "").strip()
    if not value:
        return None
    lower = value.lower()
    if lower.startswith("www."):
        return "https://" + value
    if not lower.startswith(("http://", "https://")):
        return None
    parts = urlsplit(value)
    if not parts.netloc:
        return None
    return value
