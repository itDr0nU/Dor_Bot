import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dump_ui import dump_ui
from schedule_slots import (
    extract_available_slots,
    open_slot,
)
from schedule_time_picker import run_adb
from visual_ui import wait_for_save_dash_visual


def main():
    print("=== VISUAL FAST-PATH TIMING ===")

    started = time.perf_counter()

    # 1. Один XML Available.
    xml_path = dump_ui()
    after_dump = time.perf_counter()

    slots = extract_available_slots(xml_path)

    if not slots:
        print("[ERROR] Доступных смен нет.")
        return

    slot = slots[0]

    print(f"[SLOT] {slot['text']}")

    if not open_slot(
        slot,
        verify_open=False,
    ):
        print("[ERROR] Не удалось отправить tap.")
        return

    after_tap = time.perf_counter()

    # 3. Visual detection Save Dash.
    visual_save = wait_for_save_dash_visual()

    after_visual = time.perf_counter()

    print()
    print(
        f"[TIME] Available dump: "
        f"{after_dump - started:.3f} sec"
    )

    print(
        f"[TIME] Tap slot: "
        f"{after_tap - after_dump:.3f} sec"
    )

    print(
        f"[TIME] Visual Save Dash: "
        f"{after_visual - after_tap:.3f} sec"
    )

    print(
        f"[TIME] READY TOTAL: "
        f"{after_visual - started:.3f} sec"
    )

    print(
        f"[RESULT] {visual_save is not None}"
    )

    # Save Dash НЕ нажимаем.
    run_adb(
        "shell",
        "input",
        "keyevent",
        "4",
    )


if __name__ == "__main__":
    main()