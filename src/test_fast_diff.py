
import time
import mss
from datetime import date

from dump_ui import dump_ui

from detect_state import (
    STATE_SCHEDULE_AVAILABLE_EMPTY,
    STATE_SCHEDULE_AVAILABLE_SLOTS,
    get_state_from_xml,
)

from schedule_slots import extract_available_slots

from visual_ui import (
    get_available_capture_area,
    wait_for_available_stable_frame,
    compare_available_frames,
)

DIFF_THRESHOLD = 0.060
TEST_DURATION_SECONDS = 60
CHECK_INTERVAL_SECONDS = 0.20


def main():
    print("[TEST FAST DIFF] Автоматическая диагностика.")

    target_date = date.fromisoformat(
        input(
            "Дата, на которую переключимся "
            "(YYYY-MM-DD): "
        ).strip()
    )

    area = get_available_capture_area()

    if area is None:
        print("[TEST ERROR] Окно scrcpy не найдено.")
        return

    print(f"[CAPTURE AREA] {area}")

    with mss.MSS() as sct:

        input(
            "\nОткрой Schedule → Available "
            "с пустым списком.\n"
            "Нажми Enter для создания эталона..."
        )

        reference = wait_for_available_stable_frame(
            sct=sct,
            capture_area=area,
        )

        if reference is None:
            print("[TEST ERROR] Эталон не получен.")
            return

        print("[BASELINE OK] Эталон сохранён.")
        print(
            "[TEST WATCH] "
            f"Наблюдаем {TEST_DURATION_SECONDS} сек."
        )
        print(
            "[TEST WATCH] "
            "Проверка выполняется автоматически."
        )

        started_at = time.perf_counter()
        checks = 0
        max_diff = 0.0

        while (
            time.perf_counter() - started_at
            < TEST_DURATION_SECONDS
        ):
            current = wait_for_available_stable_frame(
                sct=sct,
                capture_area=area,
            )

            if current is None:
                print(
                    "[TEST WARNING] "
                    "Нет стабильного кадра."
                )
                time.sleep(CHECK_INTERVAL_SECONDS)
                continue

            diff = compare_available_frames(
                reference,
                current,
            )

            if diff is None:
                print(
                    "[TEST ERROR] "
                    "Кадры нельзя сравнить."
                )
                return

            checks += 1
            max_diff = max(max_diff, diff)

            print(
                f"[FAST DIFF] Проверка {checks}: "
                f"{diff:.6f} "
                f"({diff * 100:.3f}%)"
            )

            if diff >= DIFF_THRESHOLD:
                print()
                print(
                    "[FAST XML TRIGGER] "
                    "Изменение превысило порог."
                )
                print(
                    f"[DETECTION OK] "
                    f"DIFF={diff:.6f}, "
                    f"threshold={DIFF_THRESHOLD:.3f}"
                )

                print("[XML TEST] Получаем XML...")
                xml_path = dump_ui()

                state = get_state_from_xml(xml_path)

                print(f"[XML STATE] {state}")

                if state == STATE_SCHEDULE_AVAILABLE_SLOTS:
                    slots = extract_available_slots(
                        xml_path,
                        target_date,
                    )

                    print(
                        f"[XML SLOTS] "
                        f"Найдено интервалов: {len(slots)}"
                    )

                    for index, slot in enumerate(slots, 1):
                        print(
                            f"[XML SLOT {index}] {slot}"
                        )

                    print(
                        "[TEST COMPLETED] "
                        "FAST DIFF → XML → SLOTS выполнено."
                    )

                elif state == STATE_SCHEDULE_AVAILABLE_EMPTY:
                    print(
                        "[XML EMPTY] "
                        "Доступных смен нет."
                    )

                else:
                    print(
                        "[XML UNEXPECTED] "
                        "Получено неожиданное состояние."
                    )

                return

            time.sleep(CHECK_INTERVAL_SECONDS)

        print()
        print("[TEST TIMEOUT] Изменение не обнаружено.")
        print(f"[TEST SUMMARY] Проверок: {checks}")
        print(
            f"[TEST SUMMARY] "
            f"Максимальный DIFF: {max_diff:.6f}"
        )
        print("[TEST COMPLETED] Время теста истекло.")


if __name__ == "__main__":
    main()
