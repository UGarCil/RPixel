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
