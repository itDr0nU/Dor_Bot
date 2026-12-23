import subprocess
import sys
import time
from pathlib import Path

import mss
import mss.tools


PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dump_ui import ADB_PATH
from scrcpy_window import (
    find_scrcpy_window,
    get_client_screen_rect,
)


OUTPUT_DIR = PROJECT_ROOT / "captures" / "refresh_scan"

THURSDAY = (395, 408)
FRIDAY = (540, 408)

# Снимаем только верхнюю часть телефона.
# Именно здесь предположительно появляется красный индикатор.
PHONE_CROP_TOP = 0
PHONE_CROP_BOTTOM = 2340

# Снимаем 1.5 секунды.
CAPTURE_SECONDS = 1.5

# Нажимаем Friday через 0.25 секунды ПОСЛЕ начала съёмки.
TAP_AT = 0.25


def run_adb(*args):
    return subprocess.run(
        [str(ADB_PATH), *args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )


def tap(point):
    x, y = point

    run_adb(
        "shell",
        "input",
        "tap",
        str(x),
        str(y),
    )


def tap_async(point):
    """
    Запускает ADB tap и НЕ ждёт завершения команды.
    Благодаря этому захват кадров продолжается
    одновременно с нажатием.
    """
    x, y = point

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


def main():

    window = find_scrcpy_window()

    if window is None:
        print("[ERROR] Окно scrcpy не найдено.")
        return

    hwnd, title = window

    left, top, right, bottom = get_client_screen_rect(hwnd)

    client_width = right - left
    client_height = bottom - top

    # У телефона 2340 px по высоте.
    phone_height = 2340

    crop_top = (
        top
        + round(
            client_height
            * PHONE_CROP_TOP
            / phone_height
        )
    )

    crop_bottom = (
        top
        + round(
            client_height
            * PHONE_CROP_BOTTOM
            / phone_height
        )
    )

    capture_area = {
        "left": left,
        "top": crop_top,
        "width": client_width,
        "height": crop_bottom - crop_top,
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Полностью очищаем старые кадры.
    for old_file in OUTPUT_DIR.glob("*"):
        if old_file.is_file():
            old_file.unlink()

    print(f"[SCRCPY] {title}")

    print("[TEST] Переключаемся сначала на Thursday...")
    tap(THURSDAY)

    time.sleep(0.6)

    print("[CAPTURE] Начинаем непрерывный захват...")
    print(
        f"[CAPTURE] Friday будет нажат через "
        f"{TAP_AT:.2f} сек."
    )

    frames = []

    tap_sent = False

    with mss.MSS() as sct:

        started_at = time.perf_counter()

        while True:

            now = time.perf_counter()
            elapsed = now - started_at

            if elapsed >= CAPTURE_SECONDS:
                break

            # Сначала снимаем кадр.
            screenshot = sct.grab(
                capture_area
            )

            frames.append(
                (
                    elapsed,
                    screenshot.rgb,
                    screenshot.size,
                )
            )

            # Нажатие выполняем уже во время съёмки.
            if (
                not tap_sent
                and elapsed >= TAP_AT
            ):
                print(
                    f"[TAP] Friday: "
                    f"+{elapsed:.4f} сек"
                )

                tap_async(FRIDAY)
                tap_sent = True

    total_time = (
        time.perf_counter()
        - started_at
    )

    fps = len(frames) / total_time

    print(
        f"[CAPTURE] Кадров: {len(frames)}"
    )

    print(
        f"[CAPTURE] Реальная скорость: "
        f"{fps:.1f} FPS"
    )

    print("[SAVE] Сохраняем...")

    for index, (
        timestamp,
        rgb,
        size,
    ) in enumerate(frames):

        filename = (
            f"frame_{index:04d}_"
            f"{timestamp:.4f}s.png"
        )

        output_path = (
            OUTPUT_DIR / filename
        )

        mss.tools.to_png(
            rgb,
            size,
            output=str(output_path),
        )

    print()
    print("[DONE]")
    print(OUTPUT_DIR)


if __name__ == "__main__":
    main()