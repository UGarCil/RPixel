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
