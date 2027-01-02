"""从截图中解码二维码内容。"""
from __future__ import annotations

from urllib.parse import urlsplit

import cv2
import numpy as np

MAX_SIDE = 1600
SMALL_SIDE = 480

Box = tuple[float, float, float, float]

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


def _bbox(points, width: int, height: int) -> Box:
    try:
        arr = np.asarray(points, dtype=float).reshape(-1, 2)
        if arr.size:
            return (
                float(arr[:, 0].min()),
                float(arr[:, 1].min()),
                float(arr[:, 0].max()),
                float(arr[:, 1].max()),
            )
    except (TypeError, ValueError):
        pass
    return 0.0, 0.0, float(width), float(height)


def _scale_box(box: Box, factor: float) -> Box:
    return tuple(value * factor for value in box)


def _detect_wechat(bgr: np.ndarray) -> list[tuple[str, Box]]:
    detector = _get_wechat_detector()
    if detector is None:
        return []
    try:
        texts, points = detector.detectAndDecode(bgr)
    except cv2.error:
        return []
    height, width = bgr.shape[:2]
    result: list[tuple[str, Box]] = []
    for index, text in enumerate(texts):
        if not text:
            continue
        corners = points[index] if points is not None and index < len(points) else None
        result.append((str(text), _bbox(corners, width, height)))
    return result


def _detect_std(gray: np.ndarray) -> list[tuple[str, Box]]:
    detector = cv2.QRCodeDetector()
    try:
        ok, infos, points, _straight = detector.detectAndDecodeMulti(gray)
    except cv2.error:
        return []
    if not ok:
        return []
    height, width = gray.shape[:2]
    result: list[tuple[str, Box]] = []
    for index, info in enumerate(infos):
        if not info:
            continue
        corners = points[index] if points is not None and index < len(points) else None
        result.append((str(info), _bbox(corners, width, height)))
    return result


def _has_candidate(gray: np.ndarray) -> bool:
    """便宜的粗筛：标准定位器在正反灰度图上探测，避免对无码大图跑重型解码。"""
    detector = cv2.QRCodeDetector()
    for candidate in (gray, 255 - gray):
        try:
            ok, _points = detector.detect(candidate)
        except cv2.error:
            continue
        if ok:
            return True
    return False


def decode_qr_entries(image: np.ndarray) -> list[tuple[str, Box]]:
    """返回 (文本, 外接框) 列表，坐标对应传入图片的像素；去重并保持顺序。"""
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
    small = max(gray.shape[:2]) <= SMALL_SIDE
    try:
        if small or _has_candidate(gray):
            entries = _detect_wechat(bgr) or _detect_std(gray)
        else:
            entries = []
        if not entries and small:
            factor = 2.0
            up_gray = cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
            up_bgr = cv2.resize(bgr, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
            entries = _detect_wechat(up_bgr) or _detect_std(up_gray)
            if entries:
                entries = [(text, _scale_box(box, factor)) for text, box in entries]
    except cv2.error:
        return []

    inverse = 1.0 / scale
    seen: set[str] = set()
    result: list[tuple[str, Box]] = []
    for text, box in entries:
        value = text.strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append((value, _scale_box(box, inverse)))
    return result


def decode_qr(image: np.ndarray) -> list[str]:
    """返回图片中所有二维码文本，保持出现顺序并去重。失败时返回空列表。"""
    return [text for text, _box in decode_qr_entries(image)]


def overlaps_selection(box: Box, selection: Box) -> bool:
    x0, y0, x1, y1 = box
    sx0, sy0, sx1, sy1 = selection
    if x1 <= x0 or y1 <= y0:
        return False
    center_x, center_y = (x0 + x1) / 2, (y0 + y1) / 2
    if sx0 <= center_x <= sx1 and sy0 <= center_y <= sy1:
        return True
    ix0, iy0 = max(x0, sx0), max(y0, sy0)
    ix1, iy1 = min(x1, sx1), min(y1, sy1)
    if ix1 <= ix0 or iy1 <= iy0:
        return False
    overlap = (ix1 - ix0) * (iy1 - iy0)
    return overlap >= 0.5 * (x1 - x0) * (y1 - y0)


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
