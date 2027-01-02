import numpy as np
import pytest

from app.ocr.qr import as_link, decode_qr, decode_qr_entries, overlaps_selection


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


def _qr_matrix(url: str, level: int) -> np.ndarray:
    cv2 = pytest.importorskip("cv2")
    if not hasattr(cv2, "QRCodeEncoder"):
        pytest.skip("当前 OpenCV 不支持生成测试二维码")
    params = cv2.QRCodeEncoder_Params()
    params.correction_level = level
    code = cv2.QRCodeEncoder.create(params).encode(url)
    return cv2.copyMakeBorder(code, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255)


def test_decode_qr_handles_dot_style_modules():
    cv2 = pytest.importorskip("cv2")
    url = "https://example.com/dot-style"
    code = _qr_matrix(url, cv2.QRCodeEncoder_CORRECT_LEVEL_M)
    rows, cols = code.shape
    size = 240
    scale_x, scale_y = size / cols, size / rows

    def in_finder(y: int, x: int) -> bool:
        return (
            (4 <= y < 11 and 4 <= x < 11)
            or (4 <= y < 11 and cols - 11 <= x < cols - 4)
            or (rows - 11 <= y < rows - 4 and 4 <= x < 11)
        )

    dots = np.full((size, size), 255, dtype=np.uint8)
    for y in range(rows):
        for x in range(cols):
            if code[y, x] < 128:
                if in_finder(y, x):
                    cv2.rectangle(
                        dots,
                        (int(x * scale_x) + 1, int(y * scale_y) + 1),
                        (int((x + 1) * scale_x) - 1, int((y + 1) * scale_y) - 1),
                        0,
                        -1,
                    )
                else:
                    cv2.circle(
                        dots,
                        (int((x + 0.5) * scale_x), int((y + 0.5) * scale_y)),
                        int(min(scale_x, scale_y) * 0.42),
                        0,
                        -1,
                    )
    canvas = np.full((size + 60, size + 60, 3), 245, dtype=np.uint8)
    canvas[30 : 30 + size, 30 : 30 + size] = dots[:, :, None]
    assert decode_qr(canvas) == [url]


def test_decode_qr_handles_center_logo():
    cv2 = pytest.importorskip("cv2")
    url = "https://example.com/with-logo"
    code = _qr_matrix(url, cv2.QRCodeEncoder_CORRECT_LEVEL_H)
    size = 240
    scaled = cv2.resize(code, (size, size), interpolation=cv2.INTER_NEAREST)
    canvas = np.full((size + 60, size + 60, 3), 245, dtype=np.uint8)
    canvas[30 : 30 + size, 30 : 30 + size] = scaled[:, :, None]
    center = (canvas.shape[0] // 2, canvas.shape[1] // 2)
    r = 18
    canvas[center[0] - r : center[0] + r, center[1] - r : center[1] + r] = (40, 160, 60)
    assert decode_qr(canvas) == [url]


def test_decode_qr_handles_inverted_colors():
    url = "https://example.com/inverted"
    image = _qr_image(url)
    assert decode_qr(255 - image) == [url]


def test_decode_qr_entries_returns_boxes():
    url = "https://example.com/boxed"
    entries = decode_qr_entries(_qr_image(url))
    assert [text for text, _box in entries] == [url]
    x0, y0, x1, y1 = entries[0][1]
    assert 0 <= x0 < x1 <= 300
    assert 0 <= y0 < y1 <= 300


def test_overlaps_selection_accepts_center_inside():
    assert overlaps_selection((100, 100, 200, 200), (150, 150, 400, 400)) is True


def test_overlaps_selection_accepts_mostly_covered():
    assert overlaps_selection((100, 100, 200, 200), (90, 100, 170, 200)) is True


def test_overlaps_selection_rejects_neighbor_qr():
    assert overlaps_selection((100, 100, 200, 200), (0, 0, 90, 90)) is False
    assert overlaps_selection((100, 100, 200, 200), (210, 100, 400, 200)) is False
