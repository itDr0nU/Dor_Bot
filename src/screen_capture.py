from pathlib import Path

import mss
from PIL import Image

from scrcpy_window import (
    find_scrcpy_window,
    get_client_screen_rect,
)


TARGET_WIDTH = 1080
TARGET_HEIGHT = 2340
TARGET_SIZE = (TARGET_WIDTH, TARGET_HEIGHT)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CAPTURES_DIR = PROJECT_ROOT / "captures"


def capture_screen():
    """
    Captures the phone screen from the scrcpy window
    and scales it to a consistent 1080x2340 resolution.
    """

    window = find_scrcpy_window()

    if window is None:
        raise RuntimeError(
            "Рабочее окно scrcpy не найдено."
        )

    hwnd, _ = window

    left, top, right, bottom = get_client_screen_rect(hwnd)

    capture_area = {
        "left": left,
        "top": top,
        "width": right - left,
        "height": bottom - top,
    }

    with mss.MSS() as sct:
        screenshot = sct.grab(capture_area)

    image = Image.frombytes(
        "RGB",
        screenshot.size,
        screenshot.rgb,
    )

    normalized = image.resize(
        TARGET_SIZE,
        Image.Resampling.BILINEAR,
    )

    return normalized


if __name__ == "__main__":
    CAPTURES_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        CAPTURES_DIR / "screen_normalized.png"
    )

    image = capture_screen()
    image.save(output_path)

    print(
        f"[CAPTURED] Original window → "
        f"{TARGET_WIDTH} x {TARGET_HEIGHT}"
    )

    print(
        f"[SAVED] {output_path}"
    )