
import sys
import mss
import numpy as np

from visual_ui import get_phone_size
from scrcpy_window import (
    find_scrcpy_window,
    get_client_screen_rect,
)

# Android-координаты заголовка End Time
ROI = (44, 888, 311, 959)


def measure_header():
    window = find_scrcpy_window()

    if window is None:
        print("[HEADER TEST] scrcpy не найден.")
        return

    hwnd, _ = window
    left, top, right, bottom = get_client_screen_rect(hwnd)

    phone_w, phone_h = get_phone_size()

    sx = (right - left) / phone_w
    sy = (bottom - top) / phone_h

    x1, y1, x2, y2 = ROI

    area = {
        "left": left + round(x1 * sx),
        "top": top + round(y1 * sy),
        "width": round((x2 - x1) * sx),
        "height": round((y2 - y1) * sy),
    }

    with mss.MSS() as sct:
        shot = sct.grab(area)

    pixels = np.asarray(shot)[:, :, :3]

    print("[HEADER TEST] Размер:", shot.width, shot.height)
    print("[HEADER TEST] Средняя яркость:", round(float(pixels.mean()), 2))
    print("[HEADER TEST] Разброс:", round(float(pixels.std()), 2))

def is_slot_details_visual():
    """
    Экспериментальное распознавание Slot Details.
    Не используется для реального бронирования.
    """
    from visual_ui import get_phone_size
    from scrcpy_window import (
        find_scrcpy_window,
        get_client_screen_rect,
    )

    window = find_scrcpy_window()
    if window is None:
        return False

    hwnd, _ = window
    left, top, right, bottom = get_client_screen_rect(hwnd)
    phone_w, phone_h = get_phone_size()

    sx = (right - left) / phone_w
    sy = (bottom - top) / phone_h

    x1, y1, x2, y2 = ROI

    area = {
        "left": left + round(x1 * sx),
        "top": top + round(y1 * sy),
        "width": round(x2 * sx) - round(x1 * sx),
        "height": round(y2 * sy) - round(y1 * sy),
    }

    with mss.MSS() as sct:
        shot = sct.grab(area)

    pixels = np.asarray(shot)[:, :, :3]
    mean = float(pixels.mean())
    std = float(pixels.std())

    detected = (
        190.0 <= mean <= 215.0
        and 85.0 <= std <= 100.0
    )

    print(
        f"[SLOT VISUAL] Mean={mean:.2f}, "
        f"Std={std:.2f}, "
        f"Detected={detected}"
    )

    return detected

if __name__ == "__main__":
    measure_header()
    print(
        "[SLOT DETAILS RESULT]",
        is_slot_details_visual()
    )