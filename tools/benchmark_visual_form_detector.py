import re
import statistics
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


CYCLES = 10
DETECT_TIMEOUT = 3.0

# Реальные bounds Save Dash:
# [44,2067][1036,2134]
#
# Берём внутреннюю часть кнопки,
# чтобы не цеплять края/фон.
SAVE_LEFT = 120
SAVE_TOP = 2075
SAVE_RIGHT = 960
SAVE_BOTTOM = 2125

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
    Отправляет tap без ожидания завершения ADB.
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
    Считает долю красных пикселей
    внутри области кнопки Save Dash.
    """
    data = screenshot.bgra

    red_pixels = 0
    total = 0

    # Каждый четвёртый пиксель.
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


def wait_for_save_dash(
    sct,
    capture_area,
):
    """
    Ждёт визуального появления красной
    кнопки Save Dash.

    Возвращает:
    detected_time,
    peak_ratio,
    frames
    """
    started_at = time.perf_counter()

    detected_frames = 0
    frames = 0
    peak_ratio = 0.0

    while True:
        elapsed = (
            time.perf_counter()
            - started_at
        )

        if elapsed >= DETECT_TIMEOUT:
            return None, peak_ratio, frames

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
            return elapsed, peak_ratio, frames


def main():

    print(
        "=== VISUAL SAVE DASH BENCHMARK ==="
    )

    # Один XML используем только в начале,
    # чтобы получить координаты тестовой смены.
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
        f"[TEST SLOT] {slot['text']}"
    )

    print(
        f"[TEST SLOT] Tap: {slot_x},{slot_y}"
    )

    window = find_scrcpy_window()

    if window is None:
        print(
            "[ERROR] Окно scrcpy не найдено."
        )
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
        f"[SCRCPY] {title}"
    )

    print(
        f"[ROI] {capture_area}"
    )

    results = []
    failures = 0

    with mss.MSS() as sct:

        for cycle in range(
            1,
            CYCLES + 1,
        ):
            print()
            print(
                f"[CYCLE {cycle}/{CYCLES}] "
                "Открываем смену..."
            )

            # Проверяем фон перед открытием.
            baseline = sct.grab(
                capture_area
            )

            baseline_ratio = (
                get_red_ratio(
                    baseline
                )
            )

            print(
                "[BASELINE] "
                f"{baseline_ratio:.3f}"
            )

            # Отсчёт начинается непосредственно
            # перед отправкой tap.
            started_at = (
                time.perf_counter()
            )

            tap_async(
                slot_x,
                slot_y,
            )

            detected_time, peak_ratio, frames = (
                wait_for_save_dash(
                    sct,
                    capture_area,
                )
            )

            # Учитываем время с момента
            # фактической отправки tap.
            total_elapsed = (
                time.perf_counter()
                - started_at
            )

            if detected_time is None:
                failures += 1

                print(
                    "[FAIL] Save Dash "
                    f"не обнаружена за "
                    f"{DETECT_TIMEOUT:.1f} sec."
                )

                print(
                    "[PEAK] "
                    f"{peak_ratio:.3f}"
                )

            else:
                results.append(
                    total_elapsed
                )

                print(
                    "[OK] Save Dash обнаружена."
                )

                print(
                    f"[TIME] "
                    f"{total_elapsed:.3f} sec"
                )

                print(
                    f"[PEAK] "
                    f"{peak_ratio:.3f}"
                )

                print(
                    f"[FRAMES] {frames}"
                )

            # Save Dash НЕ нажимаем.
            # Возвращаемся в Available.
            run_adb(
                "shell",
                "input",
                "keyevent",
                "4",
            )

            # Небольшая пауза только между
            # диагностическими циклами,
            # чтобы Available успел восстановиться.
            time.sleep(0.7)

    print()
    print("=" * 60)
    print("RESULTS")
    print("=" * 60)

    success_count = len(results)

    print(
        f"Успех: "
        f"{success_count}/{CYCLES}"
    )

    print(
        f"Ошибок: {failures}"
    )

    if results:
        print(
            f"Среднее: "
            f"{statistics.mean(results):.3f} sec"
        )

        print(
            f"Медиана: "
            f"{statistics.median(results):.3f} sec"
        )

        print(
            f"Минимум: "
            f"{min(results):.3f} sec"
        )

        print(
            f"Максимум: "
            f"{max(results):.3f} sec"
        )

    if success_count == CYCLES:
        print()
        print(
            "[PASS] Visual detector "
            "прошёл 10/10."
        )
    else:
        print()
        print(
            "[WARNING] Detector "
            "пока недостаточно стабилен."
        )


if __name__ == "__main__":
    main()