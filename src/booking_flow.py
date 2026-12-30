import time

from visual_ui import (
    wait_for_save_dash_visual,
    is_slot_details_visual,
)

from verify_slot_details import verify_slot_details_xml

from detect_state import (
    STATE_SCHEDULE_AVAILABLE_SLOTS,
    STATE_SCHEDULE_AVAILABLE_EMPTY,
    STATE_SCHEDULE_SCHEDULED_SLOTS,
    STATE_SCHEDULE_SLOT_DETAILS,
    STATE_SCHEDULE_ERROR_MODAL,
    get_state_from_xml,
    get_current_state,
)

from dump_ui import dump_ui

from schedule_slots import (
    choose_best_slot,
    extract_available_slots,
    extract_scheduled_slots,
    open_available_slot,
    open_slot,
    get_priority_work_slots,
    refresh_schedule_date,
    select_schedule_date,
)

from schedule_time_picker import (
    book_current_slot,
    find_clickable_by_text,
    run_adb,
    save_current_slot_as_is,
)


def format_picker_time(value):
    """
    Преобразует datetime в формат времени,
    который принимает picker DoorDash.

    Например:
    00:00 -> 12:00 AM
    12:00 -> 12:00 PM
    15:30 -> 3:30 PM
    """

    text = value.strftime("%I:%M %p")

    # Убираем ведущий ноль:
    # 03:30 PM -> 3:30 PM
    return text.lstrip("0")


def book_available_slot(
    target_start_date,
    target_start_time,
    target_end_date,
    target_end_time,
    slot_number=1,
    perform_click=False,
):
    """
    Полный сценарий бронирования
    доступной смены из Schedule -> Available.

    Последовательность:
    1. Проверяем, что видим доступные смены.
    2. Открываем выбранную смену.
    3. Настраиваем Start time и End Time.
    4. Проверяем форму.
    5. При perform_click=True нажимаем Save Dash.
    6. Проверяем успешное появление смены в Scheduled.

    По умолчанию perform_click=False:
    реального бронирования не происходит.
    """

    print(
        "[BOOKING FLOW] "
        "Запуск полного сценария."
    )

    state = get_current_state()

    if state != STATE_SCHEDULE_AVAILABLE_SLOTS:
        print(
            "[BOOKING FLOW BLOCKED] "
            f"Ожидалось состояние "
            f"{STATE_SCHEDULE_AVAILABLE_SLOTS}, "
            f"получено: {state}"
        )
        return False

    slot = open_available_slot(
        slot_number=slot_number
    )

    if slot is None:
        print(
            "[BOOKING FLOW ERROR] "
            "Не удалось открыть доступную смену."
        )
        return False

    print(
        "[BOOKING FLOW] "
        f"Открыта смена: {slot['text']}"
    )

    result = book_current_slot(
        target_start_date,
        target_start_time,
        target_end_date,
        target_end_time,
        perform_click=perform_click,
    )

    if not result:
        print(
            "[BOOKING FLOW ERROR] "
            "Сценарий бронирования не завершён."
        )
        return False

    if perform_click:
        print(
            "[BOOKING FLOW OK] "
            "Смена успешно забронирована."
        )
    else:
        print(
            "[BOOKING FLOW READY] "
            "Полный dry-run успешно завершён. "
            "Save Dash не нажат."
        )

    return True


def book_best_available_slot(
    target_date,
    preferred_start_time="12:00 PM",
    preferred_end_time="12:00 AM",
    perform_click=False,
):
    """
    Автоматически выбирает лучшую доступную смену
    для указанного дня и бронирует подходящую
    часть желаемого рабочего окна.

    По умолчанию perform_click=False,
    поэтому Save Dash реально не нажимается.
    """

    print(
        "[AUTO BOOK] "
        f"Ищем лучшую смену на {target_date}."
    )

    state = get_current_state()

    if state != STATE_SCHEDULE_AVAILABLE_SLOTS:
        print(
            "[AUTO BOOK BLOCKED] "
            f"Ожидалось состояние "
            f"{STATE_SCHEDULE_AVAILABLE_SLOTS}, "
            f"получено: {state}"
        )
        return False

    # Получаем текущий список availability.
    xml_path = dump_ui()

    slots = extract_available_slots(
        xml_path,
        target_date,
    )

    if not slots:
        print(
            "[AUTO BOOK] "
            "Доступных смен не найдено."
        )
        return False

    # Выбираем смену с лучшим пересечением
    # с желаемым рабочим окном.
    best = choose_best_slot(
        slots,
        target_date,
        preferred_start_time,
        preferred_end_time,
    )

    if best is None:
        print(
            "[AUTO BOOK] "
            "Подходящей смены не найдено."
        )
        return False

    booking_start = best["booking_start"]
    booking_end = best["booking_end"]

    print(
        "[AUTO BOOK] Выбран интервал: "
        f"{booking_start} -> {booking_end}"
    )

    # Открываем именно ту смену,
    # которую только что выбрали.
    if not open_slot(best["slot"]):
        print(
            "[AUTO BOOK ERROR] "
            "Не удалось открыть выбранную смену."
        )
        return False

    start_date = booking_start.date().isoformat()
    end_date = booking_end.date().isoformat()

    start_time = format_picker_time(
        booking_start
    )

    end_time = format_picker_time(
        booking_end
    )

    print(
        "[AUTO BOOK] Передаём в форму:"
    )
    print(
        f"[AUTO BOOK] Start: "
        f"{start_date} {start_time}"
    )
    print(
        f"[AUTO BOOK] End:   "
        f"{end_date} {end_time}"
    )

    result = book_current_slot(
        start_date,
        start_time,
        end_date,
        end_time,
        perform_click=perform_click,
    )

    if not result:
        print(
            "[AUTO BOOK ERROR] "
            "Бронирование не завершено."
        )
        return False

    if perform_click:
        print(
            "[AUTO BOOK OK] "
            "Смена успешно забронирована."
        )
    else:
        print(
            "[AUTO BOOK READY] "
            "Полный автоматический dry-run завершён. "
            "Save Dash не нажат."
        )

    return True


def return_to_available(
    max_attempts=5,
):
    """
    Возвращается на вкладку Schedule -> Available.

    После нажатия подтверждает,
    что мы действительно попали на Available.

    Допустимы два состояния:
    - есть доступные смены;
    - список Available пуст.
    """

    button = find_clickable_by_text(
        "Available"
    )

    if button is None:
        print(
            "[RETURN AVAILABLE ERROR] "
            "Вкладка Available не найдена."
        )
        return False

    print(
        "[RETURN AVAILABLE] "
        f"Найдена вкладка: {button['bounds']}"
    )

    run_adb(
        "shell",
        "input",
        "tap",
        str(button["center_x"]),
        str(button["center_y"]),
    )

    for attempt in range(
        1,
        max_attempts + 1,
    ):
        time.sleep(0.5)

        state = get_current_state()

        print(
            f"[RETURN AVAILABLE] Проверка "
            f"{attempt}/{max_attempts}: {state}"
        )

        if state in (
            STATE_SCHEDULE_AVAILABLE_SLOTS,
            STATE_SCHEDULE_AVAILABLE_EMPTY,
        ):
            print(
                "[RETURN AVAILABLE OK] "
                "Вкладка Available открыта."
            )
            return True

    print(
        "[RETURN AVAILABLE ERROR] "
        "Не удалось подтвердить Available."
    )

    return False


def ensure_available_screen(
    max_attempts=5,
):
    """
    Пытается вернуть Dor_Bot на Schedule -> Available
    из тех экранов, которые возможны во время бронирования.
    """

    state = get_current_state()

    if state in (
        STATE_SCHEDULE_AVAILABLE_SLOTS,
        STATE_SCHEDULE_AVAILABLE_EMPTY,
    ):
        return True

    # Если после Save Dash DoorDash показал
    # модальное окно "Something went wrong",
    # закрываем его через Got it.
    if state == STATE_SCHEDULE_ERROR_MODAL:
        print(
            "[ENSURE AVAILABLE] "
            "Обнаружена ошибка Something went wrong."
        )

        got_it_button = find_clickable_by_text(
            "Got it"
        )

        if got_it_button is None:
            print(
                "[ENSURE AVAILABLE ERROR] "
                "Кнопка Got it не найдена."
            )
            return False

        run_adb(
            "shell",
            "input",
            "tap",
            str(got_it_button["center_x"]),
            str(got_it_button["center_y"]),
        )

        print(
            "[ENSURE AVAILABLE] "
            "Got it нажата."
        )

        time.sleep(0.2)

        # После закрытия modal обычно снова
        # оказываемся в форме смены.
        # Обновляем state и позволяем логике ниже
        # вернуть нас Back -> Available.
        state = get_current_state()

        print(
            "[ENSURE AVAILABLE] "
            f"После Got it: {state}"
        )

        # Иногда DoorDash сам уже возвращает
        # непосредственно в Available.
        if state in (
            STATE_SCHEDULE_AVAILABLE_SLOTS,
            STATE_SCHEDULE_AVAILABLE_EMPTY,
        ):
            print(
                "[ENSURE AVAILABLE OK] "
                "После ошибки Available уже открыт."
            )
            return True

    # После успешного Save Dash
    # DoorDash переводит нас в Scheduled.
    if state == STATE_SCHEDULE_SCHEDULED_SLOTS:
        return return_to_available(
            max_attempts=max_attempts
        )

    # Если смену успел забрать конкурент
    # и мы остались внутри формы,
    # возвращаемся системной кнопкой Back.
    if state == STATE_SCHEDULE_SLOT_DETAILS:
        print(
            "[ENSURE AVAILABLE] "
            "Возвращаемся назад из формы смены."
        )

        run_adb(
            "shell",
            "input",
            "keyevent",
            "4",
        )

        for attempt in range(
            1,
            max_attempts + 1,
        ):
            time.sleep(0.5)

            state = get_current_state()

            print(
                f"[ENSURE AVAILABLE] Проверка "
                f"{attempt}/{max_attempts}: {state}"
            )

            if state in (
                STATE_SCHEDULE_AVAILABLE_SLOTS,
                STATE_SCHEDULE_AVAILABLE_EMPTY,
            ):
                print(
                    "[ENSURE AVAILABLE OK] "
                    "Экран Available восстановлен."
                )
                return True

    print(
        "[ENSURE AVAILABLE ERROR] "
        f"Не удалось восстановить Available. "
        f"Состояние: {state}"
    )

    return False


def book_priority_work_slot_as_is(
    target_date,
    perform_click=False,
    occupied_slots=None,
):
    """
    Находит самую длинную подходящую смену
    внутри рабочего окна 12 PM -> 12 AM
    и пытается забронировать её целиком.

    Start time и End Time не изменяются.
    """

    if occupied_slots is None:
        occupied_slots = []


    print(
        "[FAST BOOK] "
        f"Ищем смену на {target_date}."
    )

    state = get_current_state()

    if state != STATE_SCHEDULE_AVAILABLE_SLOTS:
        print(
            "[FAST BOOK BLOCKED] "
            f"Неверное состояние: {state}"
        )
        return False

    slots = extract_available_slots(
        dump_ui(),
        target_date,
    )

    priority_slots = get_priority_work_slots(
        slots,
        target_date,
        occupied_slots=occupied_slots,
    )

    if not priority_slots:
        print(
            "[FAST BOOK] "
            "Подходящих смен нет."
        )
        return False

    # Список уже отсортирован:
    # самая длинная смена стоит первой.
    slot = priority_slots[0]

    hours = (
        slot["duration_seconds"] / 3600
    )

    print(
        "[FAST BOOK] Берём первую: "
        f"{slot['text']} "
        f"({hours:.1f} ч.)"
    )

    if not open_slot(slot):
        print(
            "[FAST BOOK ERROR] "
            "Не удалось открыть смену."
        )
        return False

    # Проверяем точный интервал перед Save Dash.
    if not verify_slot_details_xml(slot):
        print(
            "[FAST BOOK BLOCKED] "
            "Дата или время смены не совпадают."
        )
        return False

    if not save_current_slot_as_is(
        perform_click=perform_click
    ):
        print(
            "[FAST BOOK ERROR] "
            "Сохранение смены не завершено."
        )
        return False

    if perform_click:
        print(
            "[FAST BOOK OK] "
            "Смена забронирована."
        )
    else:
        print(
            "[FAST BOOK READY] "
            "Dry-run завершён. "
            "Смена не забронирована."
        )

    return True


def book_all_work_slots(
    target_date,
    perform_click=False,
    max_cycles=20,
    initial_slots=None,
    occupied_slots=None,
    work_period="DAY",
):
    """
    Бронирует все подходящие смены на target_date.

    Правила:
    - рабочее окно: 12:00 PM -> 12:00 AM;
    - смены не редактируются;
    - сначала берётся самая длинная;
    - после каждой попытки выполняется новый scan;
    - при одинаковой длительности приоритет
      у более ранней смены.

    perform_click=False:
    безопасный dry-run только для первой смены.

    perform_click=True:
    реальное последовательное бронирование.
    """
    if occupied_slots is None:
        occupied_slots = []
    print(
        "[BOOK ALL] "
        f"Запуск на {target_date}."
    )

    booked_count = 0
    failed_slots = []

    for cycle in range(1, max_cycles + 1):
        print(
            f"[BOOK ALL] Цикл {cycle}/{max_cycles}"
        )

         # На первом цикле watcher сможет передать
        # уже готовый свежий список смен.
        #
        # Тогда повторный dump_ui() НЕ нужен.
        if initial_slots is not None:
            print(
                "[BOOK ALL FAST START] "
                "Используем уже готовый scan от watcher."
            )

            slots = initial_slots

            # initial_slots можно использовать только один раз.
            # Если дальше понадобится новый цикл,
            # он обязан сделать свежий scan.
            initial_slots = None

        else:
            # Обычный автономный режим:
            # получаем свежий XML самостоятельно.
            xml_path = dump_ui()

            state = get_state_from_xml(
                xml_path
            )

            if state not in (
                STATE_SCHEDULE_AVAILABLE_SLOTS,
                STATE_SCHEDULE_AVAILABLE_EMPTY,
            ):
                print(
                    "[BOOK ALL] "
                    f"Нужно восстановить Available. "
                    f"Текущее состояние: {state}"
                )

                if not ensure_available_screen():
                    print(
                        "[BOOK ALL ERROR] "
                        "Не удалось открыть Available."
                    )
                    return False

                xml_path = dump_ui()

                state = get_state_from_xml(
                    xml_path
                )

            if state == STATE_SCHEDULE_AVAILABLE_EMPTY:
                print(
                    "[BOOK ALL DONE] "
                    "Available пуст."
                )
                print(
                    f"[BOOK ALL] Забронировано: "
                    f"{booked_count}"
                )
                return True

            if state != STATE_SCHEDULE_AVAILABLE_SLOTS:
                print(
                    "[BOOK ALL ERROR] "
                    f"Неожиданное состояние: {state}"
                )
                return False

            # Этот же XML используем для списка смен.
            slots = extract_available_slots(
                xml_path,
                target_date,
            )

        priority_slots = get_priority_work_slots(
            slots,
            target_date,
            occupied_slots=occupied_slots,
            work_period=work_period,
        )

        # Смены, которые уже получили Something went wrong
        # в текущем заходе на эту дату, повторно не трогаем.
        if failed_slots:
            filtered_priority_slots = []

            for candidate in priority_slots:
                already_failed = any(
                    candidate["start"] == failed["start"]
                    and candidate["end"] == failed["end"]
                    for failed in failed_slots
                )

                if already_failed:
                    print(
                        "[BOOK ALL FAILED SKIP] "
                        f"Пропускаем после предыдущей ошибки: "
                        f"{candidate['text']}"
                    )
                    continue

                filtered_priority_slots.append(
                    candidate
                )

            priority_slots = (
                filtered_priority_slots
            )

        # Availability есть, но ничего
        # внутри нашего окна 12 PM -> 12 AM нет.
        if not priority_slots:
            print(
                "[BOOK ALL DONE] "
                "Подходящих смен больше нет."
            )
            print(
                f"[BOOK ALL] Забронировано: "
                f"{booked_count}"
            )
            return True

        # Самая длинная подходящая смена
        # всегда находится первой.
        slot = priority_slots[0]

        hours = (
            slot["duration_seconds"] / 3600
        )

        print(
            "[BOOK ALL] Следующая цель: "
            f"{slot['text']} "
            f"({hours:.1f} ч.)"
        )

        # Между scan и tap конкурент уже мог
        # забрать эту смену.
        if not open_slot(
            slot,
            verify_open=not perform_click,
        ):
            print(
                "[BOOK ALL RETRY] "
                "Смена исчезла до открытия. "
                "Делаем новый scan."
            )

            time.sleep(0.2)
            continue

        # Сначала пытаемся обнаружить Save Dash
        # быстрым visual detector через scrcpy.
        #
        # В нормальном случае второй dump_ui()
        # здесь больше не нужен.
        visual_save = wait_for_save_dash_visual()
        # Дополнительная визуальная проверка формы.
        # Пока только для Dry-run.
        if not perform_click:
            if not is_slot_details_visual():
                print(
                    "[BOOK ALL VISUAL BLOCKED] "
                    "Форма Slot Details не подтверждена."
                )

                if not ensure_available_screen():
                    print(
                        "[BOOK ALL VISUAL ERROR] "
                        "Не удалось вернуться в Available."
                    )

                return False
        # Проверяем дату и время смены в Dry-run.
        # Save Dash не нажимаем.
        if not perform_click:
            if not verify_slot_details_xml(slot):
                print(
                    "[BOOK ALL VERIFY BLOCKED] "
                    "Дата или время формы не совпадают "
                    "с выбранной сменой."
                )

                if not ensure_available_screen():
                    print(
                        "[BOOK ALL VERIFY ERROR] "
                        "Не удалось вернуться в Available."
                    )

                return False
        # -------------------------------------------------
        # DRY-RUN
        # -------------------------------------------------
        if not perform_click:

            if visual_save is not None:
                print(
                    "[BOOK ALL VISUAL READY] "
                    "Save Dash визуально обнаружена. "
                    "Dry-run: кнопка НЕ нажата."
                )

            else:
                print(
                    "[BOOK ALL VISUAL FALLBACK] "
                    "Visual detector не обнаружил Save Dash. "
                    "Переходим на XML-проверку."
                )

                if not save_current_slot_as_is(
                    perform_click=False
                ):
                    print(
                        "[BOOK ALL ERROR] "
                        "Dry-run не пройден."
                    )
                    return False

            print(
                "[BOOK ALL READY] "
                "Dry-run первой приоритетной "
                "смены успешен."
            )

            # Возвращаемся обратно в Available.
            run_adb(
                "shell",
                "input",
                "keyevent",
                "4",
            )

            time.sleep(0.5)

            if not ensure_available_screen():
                print(
                    "[BOOK ALL DRY-RUN ERROR] "
                    "Не удалось вернуться в Available."
                )
                return False

            return True

        # -------------------------------------------------
        # БОЕВОЙ РЕЖИМ
        # -------------------------------------------------


        # Защита быстрого Booking:
        # проверяем форму перед нажатием Save Dash.

        if not is_slot_details_visual():
            print(
                "[BOOK ALL VISUAL WARNING] "
                "Форма визуально не подтверждена. "
                "Проверяем дату и время через XML."
            )

        # Обязательная проверка интервала
        # перед реальным Save Dash.
        if not verify_slot_details_xml(slot):
            print(
                "[BOOK ALL TIME BLOCKED] "
                "Дата или время не совпадают "
                "с выбранной сменой."
            )

            if not ensure_available_screen():
                print(
                    "[BOOK ALL TIME ERROR] "
                    "Не удалось вернуться в Available."
                )

            return False

        # Повторно проверяем Save Dash после XML.
        # Старому визуальному результату не доверяем.
        if visual_save is not None:
            fresh_save = wait_for_save_dash_visual(
                timeout=0.5
            )

            if fresh_save is None:
                print(
                    "[BOOK ALL STALE SAVE] "
                    "Save Dash больше не обнаружена."
                )

                if not ensure_available_screen():
                    print(
                        "[BOOK ALL STALE SAVE ERROR] "
                        "Не удалось вернуться в Available."
                    )

                return False

            visual_save = fresh_save

        if visual_save is not None:

            print(
                "[BOOK ALL VISUAL] "
                "Save Dash визуально обнаружена. "
                "Нажимаем напрямую."
            )

            run_adb(
                "shell",
                "input",
                "tap",
                str(visual_save["center_x"]),
                str(visual_save["center_y"]),
            )

            print(
                "[BOOK ALL VISUAL] "
                "Save Dash нажата."
            )

            # Проверяем, что смена действительно
            # появилась в Scheduled.
            save_confirmed = False
            save_error_modal = False

            for attempt in range(1, 6):

                state = get_current_state()

                print(
                    "[BOOK ALL SAVE CHECK] "
                    f"{attempt}/5: {state}"
                )

                if (
                    state
                    == STATE_SCHEDULE_SCHEDULED_SLOTS
                ):
                    save_confirmed = True
                    break

                if state == STATE_SCHEDULE_ERROR_MODAL:
                    save_error_modal = True

                    print(
                        "[BOOK ALL SAVE ERROR] "
                        "DoorDash показал Something went wrong."
                    )

                    got_it_button = find_clickable_by_text(
                        "Got it"
                    )

                    if got_it_button is not None:
                        run_adb(
                            "shell",
                            "input",
                            "tap",
                            str(got_it_button["center_x"]),
                            str(got_it_button["center_y"]),
                        )
                        print(
                            "[BOOK ALL SAVE ERROR] "
                            "Got it нажата."
                        )
                    else:
                        print(
                            "[BOOK ALL SAVE ERROR] "
                            "Кнопка Got it не найдена."
                        )

                    break

            if save_error_modal:
                # Эта конкретная смена не прошла Save Dash.
                # В рамках текущего захода на дату
                # повторно её не пробуем.
                if not any(
                    slot["start"] == failed["start"]
                    and slot["end"] == failed["end"]
                    for failed in failed_slots
                ):
                    failed_slots.append(
                        {
                            "text": slot["text"],
                            "start": slot["start"],
                            "end": slot["end"],
                        }
                    )

                print(
                    "[BOOK ALL FAILED] "
                    f"Временно исключаем смену: "
                    f"{slot['text']}"
                )
                # После Got it список Available на экране
                # может быть устаревшим. Повторно использовать
                # текущие смены нельзя.
                time.sleep(0.1)

                if not ensure_available_screen():
                    print(
                        "[BOOK ALL SAVE ERROR] "
                        "Не удалось вернуться в Available."
                    )
                    return False

                print(
                    "[BOOK ALL SAVE ERROR] "
                    "Got it обработана. "
                    "Принудительно обновляем дату."
                )

                if not refresh_schedule_date(
                    target_date
                ):
                    print(
                        "[BOOK ALL SAVE ERROR] "
                        "Не удалось обновить Available."
                    )
                    return False

                print(
                    "[BOOK ALL SAVE ERROR] "
                    "Экран обновлён. "
                    "Старые смены отброшены."
                )

                # В следующем цикле будет новый dump_ui(),
                # поэтому старый список slots больше
                # нигде не используется.
                continue

            # Если после всех проверок бронь
            # так и не была подтверждена,
            # успешной её НЕ считаем.
            if not save_confirmed:
                print(
                    "[BOOK ALL SAVE UNCONFIRMED] "
                    "Save Dash была нажата, "
                    "но бронь не подтверждена."
                )

                print(
                    "[BOOK ALL SAVE UNCONFIRMED] "
                    "Смену в occupied_slots "
                    "не добавляем."
                )

                # Возвращаем интерфейс в Available
                # и делаем новый цикл поиска.
                ensure_available_screen()

                time.sleep(0.2)
                continue

        else:
            # Visual detector не сработал.
            # Используем старый XML-путь как fallback.
            print(
                "[BOOK ALL VISUAL FALLBACK] "
                "Save Dash визуально не обнаружена. "
                "Используем XML fallback."
            )

            if not save_current_slot_as_is(
                perform_click=True
            ):
                print(
                    "[BOOK ALL RETRY] "
                    "Сохранить смену не удалось. "
                    "Пересканируем Available."
                )

                ensure_available_screen()
                time.sleep(0.2)
                continue

        # Подтверждаем точный интервал в Scheduled.
        # Выполняется ПОСЛЕ Save Dash.

        if not select_schedule_date(target_date):
            print(
                "[BOOK ALL CONFIRM ERROR] "
                "Не удалось выбрать дату в Scheduled."
            )
            return False

        booking_confirmed = False

        for attempt in range(1, 3):
            scheduled_xml = dump_ui()
            scheduled_state = get_state_from_xml(
                scheduled_xml
            )

            if scheduled_state == STATE_SCHEDULE_SCHEDULED_SLOTS:
                scheduled_slots = extract_scheduled_slots(
                    scheduled_xml,
                    target_date,
                )

                booking_confirmed = any(
                    item["start"] == slot["start"]
                    and item["end"] == slot["end"]
                    for item in scheduled_slots
                )

            if booking_confirmed:
                break

            time.sleep(0.4)

        if not booking_confirmed:
            print(
                "[BOOK ALL UNCONFIRMED] "
                "Точная смена не найдена в Scheduled. "
                "Останавливаем Booking."
            )
            return False

        print(
            "[BOOK ALL CONFIRMED] "
            f"{slot['start']} -> {slot['end']}"
        )

        booked_count += 1

        # Смена успешно забронирована.
        # Сразу добавляем её в кэш занятых интервалов,
        # чтобы следующие циклы не пытались брать
        # пересекающиеся Available-смены.

        occupied_slots.append(
            {
                "text": slot["text"],
                "start": slot["start"],
                "end": slot["end"],
            }
        )

        print(
            "[BOOK ALL OCCUPIED] "
            f"Добавлен занятый интервал: "
            f"{slot['start']} -> {slot['end']}"
        )
        print(
            "[BOOK ALL OK] "
            f"Смена №{booked_count} забронирована."
        )

        from telegram_notify import notify_telegram

        notify_telegram(
            f"✅ Dor_Bot — смена №{booked_count} забронирована!\n"
            f"📅 Дата: {target_date}\n"
            f"🕒 Время: {slot['start']} → {slot['end']}\n"
            "✅ Подтверждено в Scheduled"
        )

        # После Save Dash мы оказываемся
        # в Scheduled. Возвращаемся в Available.
        if not ensure_available_screen():
            print(
                "[BOOK ALL ERROR] "
                "Смена забронирована, "
                "но вернуться в Available "
                "не удалось."
            )
            return False

        # После успешного Save Dash DoorDash может
        # сбросить выбранную дату. Перед следующим
        # циклом снова выбираем target_date.
        print(
            "[BOOK ALL DATE] "
            f"Повторно выбираем дату {target_date}."
        )

        if not select_schedule_date(
            target_date
        ):
            print(
                "[BOOK ALL DATE ERROR] "
                "Не удалось повторно выбрать "
                "целевую дату."
            )
            return False

        print(
            "[BOOK ALL DATE OK] "
            "Целевая дата снова выбрана."
        )

        # Очень короткая пауза,
        # затем НОВЫЙ scan оставшихся смен.
        time.sleep(0.2)

    if booked_count > 0:
        print(f"[BOOK ALL DONE] Забронировано: {booked_count}")
        return True

    print(
        "[BOOK ALL ERROR] "
        f"Достигнут лимит {max_cycles} циклов."
    )

    print(
        f"[BOOK ALL] Забронировано: "
        f"{booked_count}"
    )

    return False


if __name__ == "__main__":
    print(
        "booking_flow.py готов. "
        "Используй book_available_slot(...)"
    )