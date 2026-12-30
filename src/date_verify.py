import time

import mss
import numpy as np

from scrcpy_window import (
    find_scrcpy_window,
    get_client_screen_rect,
)
from visual_ui import get_phone_size


def verify_selected_date_visual(
    android_x,
    android_y,
    phone_width,
    phone_height,
):
    """
    Checks the dark circular background
    around the selected date in DoorDash.
    """

    window = find_scrcpy_window()

    if window is None:
        print("[DATE VERIFY ERROR] scrcpy not found.")
        return False

    hwnd, _ = window
    left, top, right, bottom = get_client_screen_rect(hwnd)

    scale_x = (right - left) / phone_width
    scale_y = (bottom - top) / phone_height

    # Check a small strip below the center of the number.
    # On the selected date, this area has a dark circle;
    # on the other dates, it has a white background.
    probe_x = android_x
    probe_y = android_y + 45

    center_x = left + round(probe_x * scale_x)
    center_y = top + round(probe_y * scale_y)

    area = {
        "left": center_x - 5,
        "top": center_y - 5,
        "width": 11,
        "height": 11,
    }

    with mss.MSS() as sct:
        screenshot = sct.grab(area)

    pixels = np.asarray(screenshot)[:, :, :3]
    brightness = float(pixels.mean())

    selected = brightness < 100

    print(
        f"[DATE VERIFY] "
        f"android=({android_x},{android_y}) "
        f"brightness={brightness:.1f} "
        f"selected={selected}"
    )

    return selected


if __name__ == "__main__":
    width, height = get_phone_size()

    dates = {
        "2026-11-17": (99, 347),
        "2026-11-18": (231, 347),
        "2026-11-19": (363, 347),
        "2026-11-20": (495, 347),
    }

    for target_date, (x, y) in dates.items():
        result = verify_selected_date_visual(
            x, y, width, height
        )
        print(f"{target_date}: {result}")
