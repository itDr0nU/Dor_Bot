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
from schedule_time_picker import (
    save_current_slot_as_is,
    run_adb,
)


def main():
    print("[FAST PATH TEST] Начинаем.")

    started = time.perf_counter()

    # Один XML читаем со страницы Available.
    xml_path = dump_ui()

    after_dump = time.perf_counter()

    slots = extract_available_slots(
        xml_path
    )

    if not slots:
        print(
            "[FAST PATH TEST ERROR] "
            "Доступные смены не найдены."
        )
        return

    slot = slots[0]

    print(
        "[FAST PATH TEST] "
        f"Тестовая смена: {slot['text']}"
    )

    # FAST MODE:
    # после tap отдельную проверку формы
    # внутри open_slot не выполняем.
    if not open_slot(
        slot,
        verify_open=False,
    ):
        print(
            "[FAST PATH TEST ERROR] "
            "Не удалось выполнить tap по смене."
        )
        return

    after_open = time.perf_counter()

    # Save Dash НЕ нажимается.
    result = save_current_slot_as_is(
        perform_click=False
    )

    after_save_check = time.perf_counter()

    print()
    print(
        f"[TIME] Available dump: "
        f"{after_dump - started:.3f} sec"
    )

    print(
        f"[TIME] Tap slot: "
        f"{after_open - after_dump:.3f} sec"
    )

    print(
        f"[TIME] Form + Save Dash detection: "
        f"{after_save_check - after_open:.3f} sec"
    )

    print(
        f"[TIME] TOTAL: "
        f"{after_save_check - started:.3f} sec"
    )

    print(
        f"[RESULT] {result}"
    )

    # Возвращаемся обратно в Available,
    # поскольку это только dry-run.
    run_adb(
        "shell",
        "input",
        "keyevent",
        "4",
    )

    print(
        "[FAST PATH TEST] "
        "Нажат Back для возврата в Available."
    )


if __name__ == "__main__":
    main()