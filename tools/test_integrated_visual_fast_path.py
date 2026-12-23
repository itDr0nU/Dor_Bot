import sys
import time
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(
    0,
    str(PROJECT_ROOT / "src"),
)

from schedule_slots import refresh_schedule_date

import booking_flow


def test_priority(slots, target_date):
    """
    ТОЛЬКО ДЛЯ ТЕСТА.

    Берём первую видимую смену независимо
    от рабочего окна 12 PM -> 12 AM,
    чтобы проверить интегрированный visual fast-path.
    """
    if not slots:
        return []

    slot = dict(slots[0])

    slot["duration_seconds"] = (
        slot["end"] - slot["start"]
    ).total_seconds()

    return [slot]


def main():
    print(
        "=== INTEGRATED VISUAL FAST-PATH TEST ==="
    )

    # Подменяем только приоритет в памяти процесса.
    # Файл booking_flow.py НЕ изменяется.
    booking_flow.get_priority_work_slots = (
        test_priority
    )

    # Имитируем watcher:
    # один раз заранее получаем свежий список смен.
    target_date = date(2026, 8, 27)

    # XML предыдущего цикла watcher:
    # используем его для координат календаря.
    xml_path = booking_flow.dump_ui()

    cycle_started = time.perf_counter()

    # Реальный refresh DoorDash:
    # 27 -> 26 -> 27.
    if not refresh_schedule_date(
        target_date,
        xml_path=xml_path,
    ):
        print("[TEST ERROR] Refresh не выполнен.")
        return

    # Один свежий scan после refresh.
    xml_path = booking_flow.dump_ui()

    initial_slots = (
        booking_flow.extract_available_slots(
            xml_path
        )
    )

    watcher_elapsed = (
        time.perf_counter()
        - cycle_started
    )

    print(
        f"[WATCHER READY] Refresh + fresh scan: "
        f"{watcher_elapsed:.3f} sec"
    )

    print(
        f"[WATCHER TEST] Передаём смен: "
        f"{len(initial_slots)}"
    )

    # Время начинаем считать только после того,
    # как watcher уже получил свежий availability.
    started = time.perf_counter()

    result = booking_flow.book_all_work_slots(
        target_date,
        perform_click=False,
        max_cycles=1,
        initial_slots=initial_slots,
    )

    elapsed = time.perf_counter() - started

    print()
    print(
        f"[TOTAL TEST TIME] {elapsed:.3f} sec"
    )
    print(
        f"[RESULT] {result}"
    )


if __name__ == "__main__":
    main()