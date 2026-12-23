import time
from datetime import date, timedelta

from booking_flow import (
    book_all_work_slots,
    return_to_available,
)
from detect_state import (
    STATE_SCHEDULE_AVAILABLE_EMPTY,
    STATE_SCHEDULE_AVAILABLE_SLOTS,
    STATE_SCHEDULE_SCHEDULED_SLOTS,
    STATE_SCHEDULE_RETRY_MODAL,
    get_state_from_xml,

)
from dump_ui import dump_ui
from schedule_slots import (
    extract_available_slots,
    extract_scheduled_slots,
    get_priority_work_slots,
    refresh_schedule_date,
    select_schedule_date,
)


from schedule_time_picker import (
    find_clickable_by_text,
    run_adb,
)

from visual_ui import detect_available_visual

DAYS_AHEAD = 3
POLL_INTERVAL = 0.0
PERFORM_CLICK = True
MAX_BOOKING_CYCLES = 20
RETRY_COOLDOWN_SECONDS = 120.0

# Ограничиваем количество быстрых refresh подряд.
# По живому тесту ошибка появилась примерно
# после 15 быстрых циклов, поэтому начинаем
# консервативно с 5.
BURST_MAX_CYCLES = 5

# Пауза между сериями быстрых refresh.
# Значение пока экспериментальное.
BURST_COOLDOWN_SECONDS = 30.0

# Режим наблюдения:
# "passive" — спокойный поиск в течение дня;
# "burst"   — быстрый поиск в коротком drop-window.
WATCH_MODE = "burst"

# Пауза между refresh в обычном дневном режиме.
PASSIVE_INTERVAL_SECONDS = 8.0

def main():
    """
    Быстрый watcher появления подходящих смен.

    ВАЖНО:
    пока этот watcher сам не выполняет refresh DoorDash.
    Он отслеживает изменения уже открытого экрана Available.
    Механизм refresh добавим отдельно после тестов.
    """

    target_date = date.today() + timedelta(
        days=DAYS_AHEAD
    )

    print(
        "[WATCH AVAILABLE] "
        f"Целевая дата: {target_date}"
    )

    # Один раз автоматически выбираем нужную дату.
    if not select_schedule_date(target_date):
        print(
            "[WATCH AVAILABLE ERROR] "
            "Не удалось выбрать целевую дату."
        )
        return

    # -------------------------------------------------
    # Один раз читаем уже забронированные Scheduled.
    # Это выполняется только при запуске watcher,
    # поэтому горячий цикл не замедляется.
    # -------------------------------------------------

    scheduled_button = find_clickable_by_text(
        "Scheduled"
    )

    if scheduled_button is None:
        print(
            "[WATCH AVAILABLE ERROR] "
            "Вкладка Scheduled не найдена."
        )
        return

    run_adb(
        "shell",
        "input",
        "tap",
        str(scheduled_button["center_x"]),
        str(scheduled_button["center_y"]),
    )

    time.sleep(0.5)

    scheduled_xml = dump_ui()

    scheduled_state = get_state_from_xml(
        scheduled_xml
    )

    if scheduled_state == STATE_SCHEDULE_SCHEDULED_SLOTS:
        occupied_slots = extract_scheduled_slots(
            scheduled_xml,
            target_date,
        )
    else:
        # Scheduled может быть пустым.
        occupied_slots = []

        print(
            "[WATCH OCCUPIED] "
            "Забронированных смен не найдено."
        )

    print(
        "[WATCH OCCUPIED] "
        f"Занятых интервалов в памяти: "
        f"{len(occupied_slots)}"
    )

    # Возвращаемся обратно в Available
    # перед запуском быстрого watcher.
    if not return_to_available():
        print(
            "[WATCH AVAILABLE ERROR] "
            "Не удалось вернуться в Available "
            "после чтения Scheduled."
        )
        return

    print(
        "[WATCH AVAILABLE] "
        "Дата выбрана. Начинаем наблюдение."
    )
    if PERFORM_CLICK:
        print(
            "[WATCH AVAILABLE MODE] "
            "БОЕВОЙ режим: Save Dash будет нажиматься."
        )
    else:
        print(
            "[WATCH AVAILABLE MODE] "
            "Dry-run: Save Dash НЕ нажимается."
        )
    print()

    # Первый XML нужен как исходная карта календаря.
    # В следующих циклах будем переиспользовать
    # свежий XML предыдущего scan.
    xml_path = dump_ui()

    burst_cycles = 0

    try:
        while True:
            if (
                WATCH_MODE == "burst"
                and burst_cycles >= BURST_MAX_CYCLES
            ):
                print()
                print(
                    "[WATCH BURST] "
                    f"Выполнено {burst_cycles} "
                    "быстрых циклов."
                )
                print(
                    "[WATCH BURST] "
                    f"Пауза "
                    f"{BURST_COOLDOWN_SECONDS:.0f} сек."
                )

                time.sleep(
                    BURST_COOLDOWN_SECONDS
                )

                burst_cycles = 0

                print(
                    "[WATCH BURST] "
                    "Продолжаем наблюдение."
                )
            cycle_started = time.perf_counter()

            if not refresh_schedule_date(
                target_date,
                xml_path=xml_path,
            ):
                print(
                    "[WATCH AVAILABLE ERROR] "
                    "Refresh даты не выполнен."
                )
                return

            if WATCH_MODE == "burst":
                burst_cycles += 1

            # Сначала делаем очень быструю
            # визуальную проверку через scrcpy.
            visual_state = (
                detect_available_visual()
            )

            # В боевом режиме не доверяем visual "empty".
            # Реальные Available-карточки уже давали
            # false-negative, поэтому заставляем код
            # перепроверить экран через XML.
            if visual_state == "empty":
                print(
                    "[WATCH COMBAT XML] "
                    "Visual показал empty → проверяем XML."
                )
                visual_state = "invalid"

            # В PASSIVE-режиме после server refresh
            # не спим вслепую. Пока ждём следующий
            # refresh, локально наблюдаем scrcpy.
            #
            # Это не создаёт новых запросов к DoorDash.
            if (
                WATCH_MODE == "passive"
                and visual_state == "empty"
            ):
                print(
                    "[WATCH PASSIVE] "
                    f"Локально наблюдаем экран "
                    f"{PASSIVE_INTERVAL_SECONDS:.0f} сек."
                )

                passive_deadline = (
                    time.perf_counter()
                    + PASSIVE_INTERVAL_SECONDS
                )

                while (
                    time.perf_counter()
                    < passive_deadline
                ):
                    time.sleep(0.10)

                    visual_state = (
                        detect_available_visual()
                    )

                    if visual_state != "empty":
                        print(
                            "[WATCH PASSIVE CHANGE] "
                            f"Обнаружено: {visual_state}"
                        )
                        break

            # Ненормальное состояние экрана:
            # loading / server error / зависший Schedule.
            # Refresh немедленно прекращаем,
            # чтобы не усугублять возможный rate-limit.
            if visual_state == "abnormal":
                print()
                print(
                    "[WATCH ABNORMAL] "
                    "Обнаружено ненормальное состояние "
                    "экрана Schedule."
                )
                print(
                    "[WATCH ABNORMAL] "
                    "Refresh временно остановлен."
                )

                # Проверяем через XML, действительно ли
                # DoorDash показал Something went wrong / Retry.
                retry_xml = dump_ui()

                retry_state = get_state_from_xml(
                    retry_xml
                )

                print(
                    "[WATCH RETRY] "
                    f"Состояние: {retry_state}"
                )

                if (
                    retry_state
                    != STATE_SCHEDULE_RETRY_MODAL
                ):
                    print(
                        "[WATCH RETRY] "
                        "Retry modal не подтверждён. "
                        "Останавливаем watcher."
                    )
                    return

                print(
                    "[WATCH RETRY] "
                    f"Cooldown "
                    f"{RETRY_COOLDOWN_SECONDS:.0f} сек."
                )

                # Во время cooldown вообще не трогаем
                # Schedule и не переключаем даты.
                time.sleep(
                    RETRY_COOLDOWN_SECONDS
                )

                retry_button = (
                    find_clickable_by_text(
                        "Retry",
                        xml_path=retry_xml,
                    )
                )

                if retry_button is None:
                    print(
                        "[WATCH RETRY ERROR] "
                        "Кнопка Retry не найдена."
                    )
                    return

                run_adb(
                    "shell",
                    "input",
                    "tap",
                    str(
                        retry_button[
                            "center_x"
                        ]
                    ),
                    str(
                        retry_button[
                            "center_y"
                        ]
                    ),
                )

                print(
                    "[WATCH RETRY] "
                    "Retry нажата."
                )

                # Даём DoorDash время выполнить
                # повторный запрос к Schedule.
                time.sleep(2.0)

                recovery_xml = dump_ui()

                recovery_state = (
                    get_state_from_xml(
                        recovery_xml
                    )
                )

                print(
                    "[WATCH RETRY] "
                    f"После Retry: "
                    f"{recovery_state}"
                )

                if recovery_state in (
                    STATE_SCHEDULE_AVAILABLE_SLOTS,
                    STATE_SCHEDULE_AVAILABLE_EMPTY,
                ):
                    print(
                        "[WATCH RETRY OK] "
                        "Schedule восстановился."
                    )

                    # После recovery заново убеждаемся,
                    # что выбрана именно целевая дата.
                    if not select_schedule_date(
                        target_date
                    ):
                        print(
                            "[WATCH RETRY ERROR] "
                            "Не удалось восстановить "
                            "целевую дату."
                        )
                        return

                    # Создаём свежую карту календаря
                    # для следующего refresh.
                    xml_path = dump_ui()

                    print(
                        "[WATCH RETRY OK] "
                        "Watcher продолжает работу."
                    )

                    continue

                if (
                    recovery_state
                    == STATE_SCHEDULE_RETRY_MODAL
                ):
                    print(
                        "[WATCH RETRY BLOCKED] "
                        "Ошибка после cooldown "
                        "ещё сохраняется."
                    )
                    print(
                        "[WATCH RETRY BLOCKED] "
                        "Watcher остановлен."
                    )
                    return

                print(
                    "[WATCH RETRY ERROR] "
                    "После Retry получено "
                    f"неожиданное состояние: "
                    f"{recovery_state}"
                )
                return
            # Если карточек нет — дорогой dump_ui()
            # вообще не выполняем.
            if visual_state == "empty":
                cycle_elapsed = (
                    time.perf_counter()
                    - cycle_started
                )

                print(
                    "[WATCH CYCLE FAST] "
                    f"Refresh + passive watch: "
                    f"{cycle_elapsed:.3f} сек."
                )

                if (
                    WATCH_MODE != "passive"
                    and POLL_INTERVAL > 0
                ):
                    time.sleep(
                        POLL_INTERVAL
                    )

                continue

            # Если увидели карточки или визуальному
            # кадру нельзя доверять, выполняем
            # нормальный XML scan.
            if visual_state == "invalid":
                print(
                    "[WATCH VISUAL] "
                    "Кадру нельзя доверять. "
                    "Используем XML fallback."
                )

            xml_path = dump_ui()

            cycle_elapsed = (
                time.perf_counter()
                - cycle_started
            )

            print(
                "[WATCH CYCLE XML] "
                f"Refresh + visual + XML: "
                f"{cycle_elapsed:.3f} сек."
            )

            state = get_state_from_xml(
                xml_path
            )

            if state == STATE_SCHEDULE_AVAILABLE_SLOTS:
                slots = extract_available_slots(
                    xml_path,
                    target_date,
                )

                priority_slots = get_priority_work_slots(
                    slots,
                    target_date,
                    occupied_slots=occupied_slots,
                )

                if priority_slots:


                    print()
                    print(
                        "[WATCH AVAILABLE HIT] "
                        f"Найдено подходящих смен: "
                        f"{len(priority_slots)}"
                    )
                    print(
                        "[WATCH AVAILABLE HIT] "
                        f"Scan: {cycle_elapsed:.3f} сек."
                    )

                    # Передаём УЖЕ СВЕЖИЙ список.
                    # book_all_work_slots не делает
                    # повторный первый dump_ui().
                    result = book_all_work_slots(
                        target_date,
                        perform_click=PERFORM_CLICK,
                        max_cycles=MAX_BOOKING_CYCLES,
                        initial_slots=slots,
                        occupied_slots=occupied_slots,
                    )

                    print(
                        "[WATCH AVAILABLE RESULT] "
                        f"{result}"
                    )

                    # В dry-run после первой проверки
                    # останавливаемся, чтобы ничего лишнего
                    # автоматически не открывать.
                    if not PERFORM_CLICK:
                        print(
                            "[WATCH AVAILABLE] "
                            "Dry-run завершён."
                        )
                        return

                    # В боевом режиме после обработки
                    # текущих смен продолжаем наблюдение.
                    if result:
                        print(
                            "[WATCH AVAILABLE] "
                            "Боевой цикл завершён. "
                            "Продолжаем наблюдение."
                        )
                    else:
                        print(
                            "[WATCH AVAILABLE] "
                            "Бронирование не завершено. "
                            "Продолжаем наблюдение."
                        )

                    continue

            elif state == STATE_SCHEDULE_AVAILABLE_EMPTY:
                pass

            else:
                print(
                    "[WATCH AVAILABLE] "
                    f"Экран изменился: {state}"
                )

            time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        print()
        print(
            "[WATCH AVAILABLE STOPPED] "
            "Наблюдение остановлено."
        )


if __name__ == "__main__":
    main()