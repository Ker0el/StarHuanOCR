import numpy as np

from app.ocr.engine import OcrWorker


def test_worker_marks_failed_and_stays_dead(qtbot):
    def boom():
        raise FileNotFoundError("缺少模型")

    worker = OcrWorker(boom)
    errors = []
    worker.failed.connect(errors.append)
    worker.start()
    qtbot.waitUntil(lambda: bool(errors), timeout=5000)
    assert worker.is_failed is True
    worker.submit(np.zeros((8, 8, 3), dtype=np.uint8))
    qtbot.wait(100)
    assert worker.is_failed is True


def test_thread_keeps_only_latest_pending_task():
    from app.ocr.engine import _OcrThread

    thread = _OcrThread(lambda: None)
    first = np.zeros((4, 4, 3), dtype=np.uint8)
    second = np.ones((4, 4, 3), dtype=np.uint8)
    thread.submit(first)
    thread.submit(second)
    task = thread._next_task()
    assert task is not None
    assert task[0][0, 0, 0] == 1
    thread.stop()
    assert thread._next_task() is None


def test_worker_set_qr_enabled_updates_thread():
    from app.ocr.engine import OcrWorker

    worker = OcrWorker(lambda: None)
    worker.set_qr_enabled(False)
    assert worker._thread.qr_enabled is False
    worker.set_qr_enabled(True)
    assert worker._thread.qr_enabled is True
