import re
import subprocess
import sys
import time
from pathlib import Path

import mss


PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dump_ui import ADB_PATH, dump_ui
from schedule_slots import (
    bounds_center,
    extract_available_slots,
)
from scrcpy_window import (
    find_scrcpy_window,
    get_client_screen_rect,
)


# Внутренняя область кнопки Save Dash на Redmi.
# Полные известные bounds:
# [44,2067][1036,2134]
SAVE_LEFT = 120
SAVE_TOP = 2075
SAVE_RIGHT = 960
SAVE_BOTTOM = 2125

DETECT_TIMEOUT = 4.0
DARK_THRESHOLD = 90
REQUIRED_RED_RATIO = 0.50
REQUIRED_FRAMES = 2


def run_adb(*args):
    return subprocess.run(
        [str(ADB_PATH), *args],
        capture_output=True,
        text=True,
        check=True,
    )


def tap_async(x, y):
    """
    Отправляет tap и не ждёт завершения ADB,
    чтобы одновременно продолжать визуальный анализ.
    """
    subprocess.Popen(
        [
            str(ADB_PATH),
            "shell",
            "input",
            "tap",
            str(x),
            str(y),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def get_phone_size():
    result = run_adb(
        "shell",
        "wm",
        "size",
    )

    matches = re.findall(
        r"(\d+)x(\d+)",
        result.stdout,
    )

    if not matches:
        raise RuntimeError(
            "Не удалось определить размер экрана Android."
        )

    width, height = matches[-1]

    return int(width), int(height)


def get_red_ratio(screenshot):
    """
    Считает долю красных пикселей в ROI.

    На Available эта область белая.
    После открытия формы здесь появляется
    красная кнопка Save Dash.
    """

    data = screenshot.bgra

    red_pixels = 0
    total = 0

    # Берём каждый четвёртый пиксель.
    for index in range(
        0,
        len(data),
        16,
    ):
        blue = data[index]
        green = data[index + 1]
        red = data[index + 2]

        total += 1

        if (
            red > 200
            and green < 120
            and blue < 100
        ):
            red_pixels += 1

    if total == 0:
        return 0.0

    return red_pixels / total


def main():
    print("[VISUAL FORM TEST] Начинаем.")

    # Сначала один обычный XML нужен только,
    # чтобы найти координаты тестовой смены.
    xml_path = dump_ui()

    slots = extract_available_slots(
        xml_path
    )

    if not slots:
        print(
            "[ERROR] На Available нет доступных смен."
        )
        return

    slot = slots[0]

    slot_x, slot_y = bounds_center(
        slot["bounds"]
    )

    print(
        "[TEST SLOT] "
        f"{slot['text']}"
    )

    print(
        f"[TEST SLOT] Tap: "
        f"{slot_x},{slot_y}"
    )

    window = find_scrcpy_window()

    if window is None:
        print("[ERROR] Окно scrcpy не найдено.")
        return

    hwnd, title = window

    left, top, right, bottom = (
        get_client_screen_rect(hwnd)
    )

    client_width = right - left
    client_height = bottom - top

    phone_width, phone_height = (
        get_phone_size()
    )

    scale_x = (
        client_width / phone_width
    )

    scale_y = (
        client_height / phone_height
    )

    roi_left = (
        left
        + round(SAVE_LEFT * scale_x)
    )

    roi_top = (
        top
        + round(SAVE_TOP * scale_y)
    )

    roi_right = (
        left
        + round(SAVE_RIGHT * scale_x)
    )

    roi_bottom = (
        top
        + round(SAVE_BOTTOM * scale_y)
    )

    capture_area = {
        "left": roi_left,
        "top": roi_top,
        "width": roi_right - roi_left,
        "height": roi_bottom - roi_top,
    }

    print(
        "[ROI] "
        f"{capture_area}"
    )

    with mss.MSS() as sct:

        # Проверяем фон ДО открытия формы.
        baseline = sct.grab(
            capture_area
        )

        baseline_ratio = (
            get_red_ratio(baseline)
        )

        print(
            "[BASELINE] Red ratio: "
            f"{baseline_ratio:.3f}"
        )

        print(
            "[TAP] Открываем смену..."
        )

        started_at = time.perf_counter()

        tap_async(
            slot_x,
            slot_y,
        )

        detected_frames = 0
        frames = 0
        peak_ratio = 0.0
        detected_at = None

        while True:
            elapsed = (
                time.perf_counter()
                - started_at
            )

            if elapsed >= DETECT_TIMEOUT:
                break

            screenshot = sct.grab(
                capture_area
            )

            ratio = get_red_ratio(
                screenshot
            )

            frames += 1

            peak_ratio = max(
                peak_ratio,
                ratio,
            )

            if ratio >= REQUIRED_RED_RATIO:
                detected_frames += 1
            else:
                detected_frames = 0

            if (
                detected_frames
                >= REQUIRED_FRAMES
            ):
                detected_at = elapsed
                break

    print()
    print(
        f"[FRAMES] {frames}"
    )

    print(
        "[PEAK RED RATIO] "
        f"{peak_ratio:.3f}"
    )

    if detected_at is not None:
        print(
            "[FORM DETECTED] "
            f"{detected_at:.3f} sec "
            "после отправки tap."
        )

        result = True
    else:
        print(
            "[FORM NOT DETECTED] "
            f"За {DETECT_TIMEOUT:.1f} sec."
        )

        result = False

    # Save Dash НЕ нажимаем.
    # Просто возвращаемся обратно.
    run_adb(
        "shell",
        "input",
        "keyevent",
        "4",
    )

    print(
        "[BACK] Возвращаемся в Available."
    )

    print(
        f"[RESULT] {result}"
    )


if __name__ == "__main__":
    main()