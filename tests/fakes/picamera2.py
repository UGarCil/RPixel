from types import SimpleNamespace

import numpy as np
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication, QMainWindow


class Picamera2:
    def __init__(self):
        self.preview_configuration = SimpleNamespace(
            main=SimpleNamespace(),
            align=lambda: None,
        )
        self.ready = False
        self.preview_requested = False

    def configure(self, mode):
        self.ready = False

    def start(self):
        self.ready = True

    def capture_array(self):
        if not self.ready:
            raise RuntimeError("Preview requested before camera was ready")
        if not self.preview_requested:
            self.preview_requested = True
            QTimer.singleShot(0, _finish_startup_check)
        return np.zeros((740, 980, 3), dtype=np.uint8)


def _finish_startup_check():
    app = QApplication.instance()
    visible = any(
        isinstance(window, QMainWindow) and window.isVisible()
        for window in app.topLevelWidgets()
    )
    if visible:
        print("RPIXEL_STARTUP_OK", flush=True)
    app.exit(0 if visible else 1)
