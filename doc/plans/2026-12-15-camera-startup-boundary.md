# RPixel Camera Startup Boundary Implementation Plan

> **For agents:** Execute task by task. Review implementation against the spec and then review code quality before marking it complete. Use independent implementers/reviewers when available and authorized.

**Goal:** Move camera initialization out of module imports while preserving normal application startup, covered by one smoke test.

**Architecture:** `main()` creates one camera through `create_camera()`, wraps it in the existing `VideoMan`, and gives the wrapper to the window. The wrapper forwards preview, capture, and camera controls to the same camera instance. Importing the application neither loads the camera driver nor opens the device.

**Tech Stack:** Python 3, PyQt5, Picamera2, OpenCV, NumPy, pytest.

---

## Investigation Evidence

- `constants.py` imports Picamera2, constructs the shared camera, configures its 980 × 740 RGB888 preview, and starts it at import time. Preserve that configuration and the existing preview dimension constants. The still-capture path also selects RGB888; define the format once and reuse it in both paths.
- `videoUtils.py`: `VideoMan` has an empty constructor and uses the global camera for both preview frames and full-resolution capture. `main.py`: `Mult` constructs `VideoMan`; `apply_camera_controls()` bypasses it and calls the same global camera. The existing script entry point configures Qt, constructs the window, shows it maximized, and enters the event loop.
- Reuse `VideoMan`; extract camera setup from `constants.py`; inject the existing dependencies; add one test and a test dependency manifest. The one-camera constraint remains. This is an internal change: no new persisted format, CLI contract, capture settings, filename format, or deployment boundary. No compatibility shim is needed.
- **Alternatives:** Faking the entire `constants.py` module would hide the import-time regression. Introducing a full camera interface or redesigning the GUI would add scope without improving this startup check. Use explicit ownership at the entry point instead.
- **Out of scope:** Capturing a photo in the test, clicking widgets, asserting preview image contents, magnification tests, broad cleanup of wildcard imports, CI, and additional shutdown or retry behavior.

### Task 1: Preserve normal startup while moving camera initialization

**Files**
- Create: `camera.py`, `requirements-test.txt`, `tests/fakes/picamera2.py`, `tests/test_startup.py`.
- Modify: `constants.py`, `videoUtils.py`, `main.py`.

**Step 1: Add the startup smoke test**

Create `requirements-test.txt` containing these four lines. These are test-environment dependencies, not a change to Raspberry Pi installation:

```text
pytest
PyQt5
numpy
opencv-python-headless
```

Create `tests/fakes/picamera2.py`. This substitutes only the hardware module. The real Qt window, application entry point, timer, and preview code run unmodified:

```python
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
```

Create `tests/test_startup.py`:

```python
import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FAKES = Path(__file__).resolve().parent / "fakes"


def test_app_starts_and_shows_main_window(tmp_path):
    for name in ("main.py", "mainWindow.py", "constants.py", "videoUtils.py"):
        shutil.copy2(ROOT / name, tmp_path / name)
    camera_module = ROOT / "camera.py"
    if camera_module.is_file():
        shutil.copy2(camera_module, tmp_path / camera_module.name)
    shutil.copytree(ROOT / "icons", tmp_path / "icons")

    result = subprocess.run(
        [sys.executable, "main.py"],
        cwd=tmp_path,
        env={
            **os.environ,
            "QT_QPA_PLATFORM": "offscreen",
            "PYTHONPATH": str(FAKES),
        },
        capture_output=True,
        text=True,
        timeout=15,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "RPIXEL_STARTUP_OK" in result.stdout, result.stdout + result.stderr
```

The startup check exits after Qt processes the first preview update with a ready fake camera and a visible main window. It does not assert where the camera was initialized, how many times a function was called, or which class owns the device. The frame only lets startup proceed; the test does not check pixels, click a button, or save a photo. The temporary copy keeps startup-generated files out of the checkout. The subprocess timeout bounds a broken event loop.

**Step 2: Establish the baseline**

```sh
TEST_ENV="$(mktemp -d)/rpixel-test-env"
python3 -m venv "$TEST_ENV"
"$TEST_ENV/bin/python" -m pip install -r requirements-test.txt
"$TEST_ENV/bin/python" -m pytest -q tests/test_startup.py
```

Expect this characterization test to pass on the current code with the fake camera. Run it unchanged after the refactor. Do not introduce an assertion about import-time behavior just to manufacture a red test.

**Step 3: Write minimal implementation**

Create `camera.py`:

```python
from constants import CAMERA_PIXEL_FORMAT, PREVIEW_HEIGHT, PREVIEW_WIDTH


def create_camera():
    from picamera2 import Picamera2

    camera = Picamera2()
    preview = camera.preview_configuration
    preview.main.size = (PREVIEW_WIDTH, PREVIEW_HEIGHT)
    preview.main.format = CAMERA_PIXEL_FORMAT
    preview.align()
    camera.configure("preview")
    camera.start()
    return camera
```

Apply the remaining edits mechanically:

- In `constants.py`, remove `from picamera2 import Picamera2` and the contiguous six statements beginning at the assignment to `cap` and ending with the call to start it. Retain `PREVIEW_WIDTH` and `PREVIEW_HEIGHT`. Add `CAMERA_PIXEL_FORMAT = "RGB888"` beside them.
- In `videoUtils.py`, replace the empty constructor with `def __init__(self, camera): self.camera = camera` (two lines). Add `def set_controls(self, controls): self.camera.set_controls(controls)` (two lines). Replace each reference to `cap` in `get_image_from_webcam` and `capture_full_res_photo` with `self.camera`. In the still configuration, replace the literal `"RGB888"` with `CAMERA_PIXEL_FORMAT`. Preserve all other capture settings, image transforms, and path handling.
- In `main.py`, add `from camera import create_camera`. Change `Mult.__init__` to take `video_manager` and assign `self.videoManager = video_manager` in place of constructing the wrapper. In `apply_camera_controls`, change the existing call to `self.videoManager.set_controls(controls)`; keep its exception handling. Replace the final entry-point block with:

```python
def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = QApplication(sys.argv)
    window = Mult(VideoMan(create_camera()))
    window.showMaximized()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
```

Camera initialization failures continue to propagate; do not hide them or substitute a device in production.

**Step 4: Run the same check and verify it passes**

```sh
"$TEST_ENV/bin/python" -m pytest -q tests/test_startup.py
"$TEST_ENV/bin/python" -m pytest -q
git diff --check
git grep -n -E '\bcap\b|Picamera2|VideoMan\(' -- '*.py'
```

Expected: one passing smoke test. Separately review the diff to verify that the Picamera2 import is inside the factory, the factory is called from startup, and the old global camera reference is gone. This is a code review check, not an assertion in the smoke test. On an actual Raspberry Pi, start the app with its usual command, confirm the maximized window shows a live preview, and change one camera control to verify it still affects that preview. Do not require taking a photograph for this PR. If a Pi is unavailable, report that check as not run.
