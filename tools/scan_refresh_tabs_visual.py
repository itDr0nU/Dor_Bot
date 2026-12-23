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


OUTPUT_DIR = PROJECT_ROOT / "captures" / "refresh_tabs_scan"

# Координаты вкладок DoorDash.
AVAILABLE = (288, 604)
SCHEDULED = (792, 604)

CAPTURE_SECONDS = 2.0

# Сначала нажимаем Scheduled,
# затем возвращаемся в Available.
SCHEDULED_AT = 0.25
AVAILABLE_AT = 0.55


def tap_async(point):
    """ADB-тап без остановки захвата кадров."""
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

    capture_area = {
        "left": left,
        "top": top,
        "width": right - left,
        "height": bottom - top,
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Очищаем старый тест.
    for old_file in OUTPUT_DIR.glob("*"):
        if old_file.is_file():
            old_file.unlink()

    print(f"[SCRCPY] {title}")
    print("[CAPTURE] Начинаем запись до переключения вкладок...")

    frames = []

    scheduled_sent = False
    available_sent = False

    with mss.MSS() as sct:

        started_at = time.perf_counter()

        while True:

            elapsed = time.perf_counter() - started_at

            if elapsed >= CAPTURE_SECONDS:
                break

            screenshot = sct.grab(capture_area)

            frames.append(
                (
                    elapsed,
                    screenshot.rgb,
                    screenshot.size,
                )
            )

            if (
                not scheduled_sent
                and elapsed >= SCHEDULED_AT
            ):
                print(
                    f"[TAP] Scheduled: "
                    f"+{elapsed:.4f} сек"
                )

                tap_async(SCHEDULED)
                scheduled_sent = True

            if (
                not available_sent
                and elapsed >= AVAILABLE_AT
            ):
                print(
                    f"[TAP] Available: "
                    f"+{elapsed:.4f} сек"
                )

                tap_async(AVAILABLE)
                available_sent = True

    total_time = time.perf_counter() - started_at
    fps = len(frames) / total_time

    print(f"[CAPTURE] Кадров: {len(frames)}")
    print(f"[CAPTURE] Реальная скорость: {fps:.1f} FPS")

    print("[SAVE] Сохраняем кадры...")

    for index, (timestamp, rgb, size) in enumerate(frames):

        filename = (
            f"frame_{index:04d}_"
            f"{timestamp:.4f}s.png"
        )

        mss.tools.to_png(
            rgb,
            size,
            output=str(OUTPUT_DIR / filename),
        )

    print()
    print("[DONE]")
    print(OUTPUT_DIR)


if __name__ == "__main__":
    main()