import numpy as np
import pytest

from app.ocr.qr import as_link, decode_qr


def _qr_image(url: str, size: int = 240, pad: int = 30) -> np.ndarray:
    cv2 = pytest.importorskip("cv2")
    if not hasattr(cv2, "QRCodeEncoder"):
        pytest.skip("当前 OpenCV 不支持生成测试二维码")
    code = cv2.QRCodeEncoder.create().encode(url)
    code = cv2.copyMakeBorder(code, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255)
    scaled = cv2.resize(code, (size, size), interpolation=cv2.INTER_NEAREST)
    canvas = np.full((size + 2 * pad, size + 2 * pad, 3), 240, dtype=np.uint8)
    canvas[pad : pad + size, pad : pad + size] = scaled[:, :, None]
    return canvas


def test_decode_qr_returns_url():
    url = "https://github.com/Ker0el/StarHuanOCR"
    assert decode_qr(_qr_image(url)) == [url]


def test_decode_qr_on_small_crop():
    url = "https://example.com/hello"
    image = _qr_image(url)
    assert decode_qr(image[10:290, 10:290]) == [url]


def test_decode_qr_on_tiny_image():
    url = "https://example.com/tiny"
    tiny = _qr_image(url)[::2, ::2]
    assert decode_qr(tiny) == [url]


def test_decode_qr_returns_empty_for_blank_and_invalid():
    assert decode_qr(np.full((120, 200, 3), 255, dtype=np.uint8)) == []
    assert decode_qr(np.empty((0, 0, 3), dtype=np.uint8)) == []
    assert decode_qr(None) == []


@pytest.mark.parametrize(
    "value, expected",
    [
        ("https://example.com/a?b=1", "https://example.com/a?b=1"),
        ("http://example.com", "http://example.com"),
        ("www.example.com/x", "https://www.example.com/x"),
        ("  https://example.com/pad  ", "https://example.com/pad"),
    ],
)
def test_as_link_accepts_urls(value, expected):
    assert as_link(value) == expected


@pytest.mark.parametrize("value", ["", "你好世界", "ftp://example.com", "http://", "https:///x"])
def test_as_link_rejects_non_links(value):
    assert as_link(value) is None
