import re
import subprocess
import time
from datetime import date, datetime, timedelta
import xml.etree.ElementTree as ET

from dump_ui import ADB_PATH, dump_ui
from detect_state import (
    STATE_SCHEDULE_AVAILABLE_EMPTY,
    STATE_SCHEDULE_AVAILABLE_SLOTS,
    STATE_SCHEDULE_SCHEDULED_SLOTS,
    STATE_SCHEDULE_SLOT_DETAILS,
    STATE_UNKNOWN,
    get_state_from_xml,
    get_current_state,
)

# Регулярное выражение для времени вида:
# 12:00 AM
# 4:30 PM
TIME_PATTERN = re.compile(
    r"^\d{1,2}:\d{2}\s*(?:AM|PM)$",
    re.IGNORECASE,
)


# На нашем Redmi выбранная строка колеса времени
# находится примерно в этой вертикальной области.
SELECTED_TOP = 1567
SELECTED_BOTTOM = 1699
# Горизонтальная область левого колеса даты.
DATE_LEFT = 88
DATE_RIGHT = 529


# Русские сокращения месяцев,
# которые сейчас показывает DoorDash.
RU_MONTHS = {
    "янв.": 1,
    "февр.": 2,
    "мар.": 3,
    "апр.": 4,
    "мая": 5,
    "июн.": 6,
    "июл.": 7,
    "авг.": 8,
    "сент.": 9,
    "окт.": 10,
    "нояб.": 11,
    "дек.": 12,
}


def run_adb(*args):
    """
    Выполняет команду ADB.
    """

    result = subprocess.run(
        [str(ADB_PATH), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip()
            or result.stdout.strip()
            or "Ошибка выполнения ADB."
        )

    return result.stdout.strip()


def parse_bounds(bounds):
    """
    Преобразует строку:

    [660,1603][883,1663]

    в четыре координаты:
    left, top, right, bottom.
    """

    numbers = list(
        map(
            int,
            re.findall(r"\d+", bounds),
        )
    )

    if len(numbers) != 4:
        raise ValueError(
            f"Некорректные bounds: {bounds}"
        )

    return numbers


def find_clickable_by_text(
    target_text,
    xml_path=None,
):
    """
    Находит текстовый элемент в UI
    и поднимается к его ближайшему
    кликабельному родителю.

    Если xml_path уже передан,
    новый dump_ui() не выполняется.
    """

    if xml_path is None:
        xml_path = dump_ui()

    tree = ET.parse(xml_path)
    root = tree.getroot()

    parent_map = {
        child: parent
        for parent in root.iter()
        for child in parent
    }

    target = target_text.strip().lower()

    for node in root.iter("node"):
        text = node.attrib.get("text", "").strip()
        content_desc = (
            node.attrib.get("content-desc", "").strip()
        )

        if (
            text.lower() != target
            and content_desc.lower() != target
        ):
            continue

        current = node

        while current is not None:
            if current.attrib.get("clickable") == "true":
                bounds = current.attrib.get(
                    "bounds",
                    "",
                )

                if not bounds:
                    return None

                left, top, right, bottom = (
                    parse_bounds(bounds)
                )

                center_x = (left + right) // 2
                center_y = (top + bottom) // 2

                return {
                    "text": target_text,
                    "bounds": bounds,
                    "center_x": center_x,
                    "center_y": center_y,
                }

            current = parent_map.get(current)

    return None


def find_clickable_after_label(label_text):
    """
    Находит кликабельное поле,
    расположенное сразу после текстовой метки.

    Например:
    Start time -> поле Start time
    End Time   -> поле End Time
    """

    xml_path = dump_ui()
    tree = ET.parse(xml_path)
    root = tree.getroot()

    target = label_text.strip().lower()

    for parent in root.iter():
        children = list(parent)

        for index, node in enumerate(children):
            text = node.attrib.get("text", "").strip()

            if text.lower() != target:
                continue

            # Ищем следующий кликабельный
            # элемент среди соседних узлов.
            for sibling in children[index + 1:]:
                if sibling.attrib.get("clickable") != "true":
                    continue

                bounds = sibling.attrib.get("bounds", "")

                if not bounds:
                    continue

                left, top, right, bottom = parse_bounds(bounds)

                return {
                    "label": label_text,
                    "bounds": bounds,
                    "center_x": (left + right) // 2,
                    "center_y": (top + bottom) // 2,
                }

    return None


def click_field_by_label(label_text):
    """
    Находит поле после указанной метки
    и нажимает его через ADB.

    Например:
    Start time
    End Time
    """

    field = find_clickable_after_label(label_text)

    if field is None:
        print(
            f"[FIELD] Поле '{label_text}' не найдено."
        )
        return False

    print(
        f"[FIELD] {label_text}: "
        f"{field['bounds']}"
    )

    run_adb(
        "shell",
        "input",
        "tap",
        str(field["center_x"]),
        str(field["center_y"]),
    )

    time.sleep(0.7)

    return True


def click_picker_cancel():
    """
    Закрывает открытый picker через Cancel,
    не изменяя значение поля.
    """

    button = find_clickable_by_text("Cancel")

    if button is None:
        print(
            "[CANCEL] Кнопка Cancel не найдена."
        )
        return False

    run_adb(
        "shell",
        "input",
        "tap",
        str(button["center_x"]),
        str(button["center_y"]),
    )

    time.sleep(0.7)

    print("[CANCEL] Picker закрыт.")

    return True


def read_form_datetime(label_text):
    """
    Открывает поле Start time или End Time,
    считывает выбранные дату и время,
    затем закрывает picker через Cancel.

    Значение формы при этом не изменяется.
    """

    if not click_field_by_label(label_text):
        return None

    selected_datetime = get_selected_datetime()

    if selected_datetime is None:
        print(
            f"[VERIFY] Не удалось прочитать "
            f"'{label_text}'."
        )

        # Пытаемся безопасно закрыть picker.
        click_picker_cancel()
        return None

    print(
        f"[VERIFY] {label_text}: "
        f"{selected_datetime.strftime('%Y-%m-%d %I:%M %p')}"
    )

    if not click_picker_cancel():
        print(
            f"[VERIFY] Не удалось закрыть "
            f"picker '{label_text}'."
        )
        return None

    return selected_datetime


def verify_form_datetimes(
    target_start_date,
    target_start_time,
    target_end_date,
    target_end_time,
):
    """
    Проверяет фактически применённые
    Start time и End Time в форме.

    Ничего не сохраняет
    и не нажимает Save Dash.
    """

    start_datetime = read_form_datetime(
        "Start time"
    )

    if start_datetime is None:
        print(
            "[FORM VERIFY] "
            "Не удалось проверить Start time."
        )
        return False

    end_datetime = read_form_datetime(
        "End Time"
    )

    if end_datetime is None:
        print(
            "[FORM VERIFY] "
            "Не удалось проверить End Time."
        )
        return False

    start_date_obj = (
        date.fromisoformat(target_start_date)
        if isinstance(target_start_date, str)
        else target_start_date
    )

    end_date_obj = (
        date.fromisoformat(target_end_date)
        if isinstance(target_end_date, str)
        else target_end_date
    )

    start_minutes = time_to_minutes(
        target_start_time
    )

    end_minutes = time_to_minutes(
        target_end_time
    )

    expected_start = datetime(
        start_date_obj.year,
        start_date_obj.month,
        start_date_obj.day,
        start_minutes // 60,
        start_minutes % 60,
    )

    expected_end = datetime(
        end_date_obj.year,
        end_date_obj.month,
        end_date_obj.day,
        end_minutes // 60,
        end_minutes % 60,
    )

    print(
        "[FORM VERIFY] "
        f"Start: {start_datetime} | "
        f"Ожидалось: {expected_start}"
    )

    print(
        "[FORM VERIFY] "
        f"End:   {end_datetime} | "
        f"Ожидалось: {expected_end}"
    )

    if start_datetime != expected_start:
        print(
            "[FORM VERIFY ERROR] "
            "Start time не совпадает."
        )
        return False

    if end_datetime != expected_end:
        print(
            "[FORM VERIFY ERROR] "
            "End Time не совпадает."
        )
        return False

    if end_datetime <= start_datetime:
        print(
            "[FORM VERIFY ERROR] "
            "End Time должен быть позже Start time."
        )
        return False

    print(
        "[FORM VERIFY OK] "
        "Start time и End Time подтверждены."
    )

    return True


def set_form_datetime(
    label_text,
    target_date,
    target_time,
):
    """
    Устанавливает дату и время
    в поле Start time или End Time.

    Последовательность:
    1. Открывает нужное поле.
    2. Выбирает дату.
    3. Выбирает время.
    4. Проверяет выбранный datetime.
    5. Нажимает Done.
    6. Повторно проверяет значение формы.
    """

    print(
        f"[SET FIELD] {label_text} -> "
        f"{target_date} {target_time}"
    )

    # Открываем нужный picker.
    if not click_field_by_label(label_text):
        print(
            f"[SET FIELD ERROR] "
            f"Не удалось открыть '{label_text}'."
        )
        return False

    # Выбираем дату и время
    # в уже открытом picker.
    if not select_start_datetime(
        target_date,
        target_time,
    ):
        print(
            f"[SET FIELD ERROR] "
            f"Не удалось выбрать значение "
            f"для '{label_text}'."
        )

        click_picker_cancel()
        return False

    # Применяем выбранное значение.
    if not click_picker_done():
        print(
            f"[SET FIELD ERROR] "
            f"Не удалось нажать Done "
            f"для '{label_text}'."
        )
        return False

    # Независимо перечитываем значение формы.
    actual_datetime = read_form_datetime(
        label_text
    )

    if actual_datetime is None:
        print(
            f"[SET FIELD ERROR] "
            f"Не удалось проверить '{label_text}'."
        )
        return False

    target_date_obj = (
        date.fromisoformat(target_date)
        if isinstance(target_date, str)
        else target_date
    )

    target_minutes = time_to_minutes(
        target_time
    )

    expected_datetime = datetime(
        target_date_obj.year,
        target_date_obj.month,
        target_date_obj.day,
        target_minutes // 60,
        target_minutes % 60,
    )

    if actual_datetime != expected_datetime:
        print(
            f"[SET FIELD ERROR] "
            f"{label_text}: "
            f"ожидалось {expected_datetime}, "
            f"получено {actual_datetime}."
        )
        return False

    print(
        f"[SET FIELD OK] "
        f"{label_text}: {actual_datetime}"
    )

    return True


def prepare_dash_form(
    target_start_date,
    target_start_time,
    target_end_date,
    target_end_time,
):
    """
    Полностью подготавливает форму смены:

    1. Устанавливает Start time.
    2. Устанавливает End Time.
    3. Повторно проверяет оба значения.

    Save Dash не нажимается.
    """

    print(
        "[PREPARE FORM] Начинаем подготовку формы."
    )

    if not set_form_datetime(
        "Start time",
        target_start_date,
        target_start_time,
    ):
        print(
            "[PREPARE FORM ERROR] "
            "Не удалось установить Start time."
        )
        return False

    if not set_form_datetime(
        "End Time",
        target_end_date,
        target_end_time,
    ):
        print(
            "[PREPARE FORM ERROR] "
            "Не удалось установить End Time."
        )
        return False

    if not verify_form_datetimes(
        target_start_date,
        target_start_time,
        target_end_date,
        target_end_time,
    ):
        print(
            "[PREPARE FORM ERROR] "
            "Финальная проверка формы не пройдена."
        )
        return False

    print(
        "[PREPARE FORM OK] "
        "Start time и End Time установлены "
        "и подтверждены."
    )

    return True


def save_dash_if_verified(
    target_start_date,
    target_start_time,
    target_end_date,
    target_end_time,
    perform_click=False,
):
    """
    Проверяет Start time и End Time
    перед нажатием Save Dash.

    По умолчанию perform_click=False,
    поэтому реальное сохранение смены
    не выполняется.
    """

    print("[SAVE DASH] Начинаем финальную проверку.")

    verified = verify_form_datetimes(
        target_start_date,
        target_start_time,
        target_end_date,
        target_end_time,
    )

    if not verified:
        print(
            "[SAVE DASH BLOCKED] "
            "Проверка Start/End не пройдена."
        )
        return False

    button = find_clickable_by_text("Save Dash")

    if button is None:
        print(
            "[SAVE DASH BLOCKED] "
            "Кнопка Save Dash не найдена."
        )
        return False

    print(
        "[SAVE DASH] Кнопка найдена: "
        f"{button['bounds']}"
    )

    if not perform_click:
        print(
            "[SAVE DASH READY] "
            "Все проверки пройдены. "
            "Dry-run: кнопка НЕ нажата."
        )
        return True

    run_adb(
        "shell",
        "input",
        "tap",
        str(button["center_x"]),
        str(button["center_y"]),
    )

    time.sleep(1.0)

    print(
        "[SAVE DASH] "
        "Кнопка Save Dash нажата."
    )


    # После Save Dash экран может обновиться
    # не мгновенно, поэтому проверяем состояние
    # несколько раз.
    for attempt in range(1, 6):
        state = get_current_state()

        print(
            f"[SAVE DASH] Проверка {attempt}/5: "
            f"{state}"
        )

        if state == STATE_SCHEDULE_SCHEDULED_SLOTS:
            print(
                "[SAVE DASH OK] "
                "Смена успешно появилась в Scheduled."
            )
            return True

        time.sleep(0.7)

    print(
        "[SAVE DASH ERROR] "
        "После нажатия Save Dash "
        "забронированная смена не подтверждена."
    )

    return False


def save_current_slot_as_is(
    perform_click=False,
    max_attempts=5,
):
    """
    Сохраняет уже открытую смену как есть.

    Start time и End Time не изменяются.

    По умолчанию perform_click=False,
    поэтому выполняется безопасный dry-run.
    """

    # Один свежий XML используем и для проверки state,
    # и для поиска кнопки Save Dash.
    xml_path = dump_ui()

    state = get_state_from_xml(
        xml_path
    )

    # Если мы уже снова на Available,
    # значит форма смены фактически не открылась.
    # Скорее всего, смену успел забрать конкурент.
    if state in (
        STATE_SCHEDULE_AVAILABLE_SLOTS,
        STATE_SCHEDULE_AVAILABLE_EMPTY,
    ):
        print(
            "[FAST SAVE LOST] "
            "Форма смены не открылась. "
            f"Текущее состояние: {state}"
        )
        return False

    # Во время быстрого перехода карточка -> форма
    # первый XML иногда может попасть в промежуточное
    # состояние. Только в этом случае разрешаем
    # ОДНУ дополнительную тяжёлую проверку.
    if state == STATE_UNKNOWN:
        print(
            "[FAST SAVE RETRY] "
            "Переходное состояние unknown. "
            "Делаем одну повторную проверку."
        )

        xml_path = dump_ui()

        state = get_state_from_xml(
            xml_path
        )

    if state != STATE_SCHEDULE_SLOT_DETAILS:
        print(
            "[FAST SAVE BLOCKED] "
            f"Ожидалось {STATE_SCHEDULE_SLOT_DETAILS}, "
            f"получено: {state}"
        )
        return False

    button = find_clickable_by_text(
        "Save Dash",
        xml_path=xml_path,
    )

    if button is None:
        print(
            "[FAST SAVE BLOCKED] "
            "Кнопка Save Dash не найдена."
        )
        return False

    print(
        "[FAST SAVE] Кнопка найдена: "
        f"{button['bounds']}"
    )

    if not perform_click:
        print(
            "[FAST SAVE READY] "
            "Смена готова к сохранению как есть. "
            "Save Dash не нажат."
        )
        return True

    run_adb(
        "shell",
        "input",
        "tap",
        str(button["center_x"]),
        str(button["center_y"]),
    )

    print(
        "[FAST SAVE] Save Dash нажат."
    )

    for attempt in range(
        1,
        max_attempts + 1,
    ):
        time.sleep(0.5)

        state = get_current_state()

        print(
            f"[FAST SAVE] Проверка "
            f"{attempt}/{max_attempts}: {state}"
        )

        if (
            state
            == STATE_SCHEDULE_SCHEDULED_SLOTS
        ):
            print(
                "[FAST SAVE OK] "
                "Смена появилась в Scheduled."
            )
            return True

    print(
        "[FAST SAVE ERROR] "
        "Бронирование не подтверждено."
    )

    return False


def book_current_slot(
    target_start_date,
    target_start_time,
    target_end_date,
    target_end_time,
    perform_click=False,
):
    """
    Полный сценарий бронирования
    уже открытой доступной смены.

    По умолчанию perform_click=False,
    поэтому Save Dash реально не нажимается.
    """

    print("[BOOK SLOT] Запуск сценария бронирования.")

    # Проверяем, что мы действительно
    # на экране редактирования смены.
    state = get_current_state()

    if state != STATE_SCHEDULE_SLOT_DETAILS:
        print(
            "[BOOK SLOT BLOCKED] "
            f"Неверное состояние: {state}"
        )
        return False

    # Полностью подготавливаем форму.
    if not prepare_dash_form(
        target_start_date,
        target_start_time,
        target_end_date,
        target_end_time,
    ):
        print(
            "[BOOK SLOT ERROR] "
            "Подготовка формы не удалась."
        )
        return False

    # Проверяем форму и при необходимости
    # выполняем реальный Save Dash.
    if not save_dash_if_verified(
        target_start_date,
        target_start_time,
        target_end_date,
        target_end_time,
        perform_click=perform_click,
    ):
        print(
            "[BOOK SLOT ERROR] "
            "Финальный этап бронирования не пройден."
        )
        return False

    if perform_click:
        print(
            "[BOOK SLOT OK] "
            "Смена успешно забронирована."
        )
    else:
        print(
            "[BOOK SLOT READY] "
            "Dry-run успешно завершён. "
            "Save Dash не нажат."
        )

    return True


def click_picker_done():
    """
    Находит кнопку Done в открытом picker
    и нажимает её через ADB.

    Это применяет выбранные дату и время,
    но не нажимает Save Dash.
    """

    button = find_clickable_by_text("Done")

    if button is None:
        print(
            "[DONE] Кнопка Done не найдена."
        )
        return False

    print(
        "[DONE] Найдена кнопка: "
        f"{button['bounds']}"
    )

    run_adb(
        "shell",
        "input",
        "tap",
        str(button["center_x"]),
        str(button["center_y"]),
    )

    time.sleep(0.7)

    print(
        "[DONE] Нажатие выполнено."
    )

    return True


def get_visible_time_options():
    """
    Получает все видимые варианты времени
    из открытого колеса Start time / End Time.
    """

    xml_path = dump_ui()

    tree = ET.parse(xml_path)
    root = tree.getroot()

    options = []

    for node in root.iter("node"):
        text = node.attrib.get("text", "").strip()

        if not TIME_PATTERN.match(text):
            continue

        bounds = node.attrib.get("bounds", "")

        left, top, right, bottom = parse_bounds(
            bounds
        )

        center_y = (top + bottom) // 2

        options.append(
            {
                "text": text,
                "bounds": bounds,
                "center_y": center_y,
            }
        )

    return options


def parse_picker_date(date_text):
    """
    Преобразует текст даты из picker
    в настоящий объект date.

    Примеры:
    Today
    Tomorrow
    авг. 16
    """

    text = date_text.strip().lower()
    today = date.today()

    if text == "today":
        return today

    if text == "tomorrow":
        return today + timedelta(days=1)

    parts = text.split()

    if len(parts) != 2:
        raise ValueError(
            f"Неизвестный формат даты: {date_text}"
        )

    month_text = parts[0]
    day = int(parts[1])

    if month_text not in RU_MONTHS:
        raise ValueError(
            f"Неизвестный месяц: {month_text}"
        )

    month = RU_MONTHS[month_text]

    # Обычно picker показывает ближайшие будущие даты.
    year = today.year

    candidate = date(
        year,
        month,
        day,
    )

    # Если месяц уже прошёл, значит речь,
    # вероятно, о следующем календарном году.
    if candidate < today - timedelta(days=30):
        candidate = date(
            year + 1,
            month,
            day,
        )

    return candidate


def get_selected_date():
    """
    Определяет дату, выбранную
    в левом колесе picker.
    """

    xml_path = dump_ui()

    tree = ET.parse(xml_path)
    root = tree.getroot()

    for node in root.iter("node"):
        text = node.attrib.get("text", "").strip()
        bounds = node.attrib.get("bounds", "")

        if not text or not bounds:
            continue

        try:
            left, top, right, bottom = parse_bounds(
                bounds
            )
        except ValueError:
            continue

        center_x = (left + right) // 2
        center_y = (top + bottom) // 2

        # Нас интересует только левое колесо даты
        # и только центральная выбранная строка.
        if not (
            DATE_LEFT <= center_x <= DATE_RIGHT
            and SELECTED_TOP <= center_y <= SELECTED_BOTTOM
        ):
            continue

        try:
            selected_date = parse_picker_date(text)
        except (ValueError, TypeError):
            continue

        return selected_date

    return None


def get_selected_datetime():
    """
    Возвращает выбранные дату и время
    как единый объект datetime.

    Например:
    2026-08-15 12:00 AM
    """

    selected_date = get_selected_date()
    selected_time = get_selected_time()

    if selected_date is None:
        return None

    if selected_time is None:
        return None

    minutes = time_to_minutes(selected_time)

    hour = minutes // 60
    minute = minutes % 60

    return datetime(
        selected_date.year,
        selected_date.month,
        selected_date.day,
        hour,
        minute,
    )


def get_selected_time():
    """
    Определяет текущее выбранное время.

    Выбранным считаем вариант, центр которого
    находится внутри центральной области picker.
    """

    options = get_visible_time_options()

    for option in options:
        if (
            SELECTED_TOP
            <= option["center_y"]
            <= SELECTED_BOTTOM
        ):
            return option["text"]

    return None


def swipe_time_forward():
    """
    Перемещает колесо на один шаг вперёд.

    Например:
    12:00 AM -> 12:30 AM
    """

    run_adb(
        "shell",
        "input",
        "swipe",
        "770",
        "1730",
        "770",
        "1630",
        "300",
    )

    time.sleep(0.5)


def swipe_time_backward():
    """
    Перемещает колесо на один шаг назад.

    Например:
    12:30 AM -> 12:00 AM
    """

    run_adb(
        "shell",
        "input",
        "swipe",
        "770",
        "1630",
        "770",
        "1730",
        "300",
    )

    time.sleep(0.5)


def swipe_date_forward():
    """
    Перемещает колесо даты на один день вперёд.

    Например:
    2026-08-15 -> 2026-08-16
    """

    run_adb(
        "shell",
        "input",
        "swipe",
        "300",
        "1730",
        "300",
        "1630",
        "300",
    )

    time.sleep(0.5)


def swipe_date_backward():
    """
    Перемещает колесо даты на один день назад.

    Например:
    2026-08-16 -> 2026-08-15
    """

    run_adb(
        "shell",
        "input",
        "swipe",
        "300",
        "1630",
        "300",
        "1730",
        "300",
    )

    time.sleep(0.5)


def select_date(target_date, max_steps=14):
    """
    Выбирает нужную дату в левом колесе picker.

    target_date можно передать строкой:
    "2026-08-16"

    После каждого свайпа выбранная дата
    заново проверяется через UI.
    """

    if isinstance(target_date, str):
        target_date = date.fromisoformat(target_date)

    for _ in range(max_steps + 1):
        current_date = get_selected_date()

        if current_date is None:
            print("[DATE] Не удалось определить выбранную дату.")
            return False

        print(
            f"[DATE] Сейчас: {current_date} | "
            f"Цель: {target_date}"
        )

        if current_date == target_date:
            print(
                f"[DATE] Дата выбрана: {current_date}"
            )
            return True

        if current_date < target_date:
            swipe_date_forward()
        else:
            swipe_date_backward()

    print(
        f"[DATE] Не удалось выбрать {target_date} "
        f"за {max_steps} шагов."
    )

    return False


def time_to_minutes(time_text):
    """
    Преобразует время вида:

    12:30 AM
    4:00 PM

    в количество минут от начала суток.
    """

    match = re.match(
        r"^(\d{1,2}):(\d{2})\s*(AM|PM)$",
        time_text.strip(),
        re.IGNORECASE,
    )

    if not match:
        raise ValueError(
            f"Некорректное время: {time_text}"
        )

    hour = int(match.group(1))
    minute = int(match.group(2))
    period = match.group(3).upper()

    if hour == 12:
        hour = 0

    if period == "PM":
        hour += 12

    return hour * 60 + minute


def select_time(target_time, max_steps=48):
    """
    Выбирает нужное время в открытом picker.

    После каждого свайпа Dor_Bot заново читает UI
    и проверяет, какое время стало выбранным.

    Кнопку Done эта функция НЕ нажимает.
    """

    target_minutes = time_to_minutes(target_time)

    for step in range(max_steps):
        current_time = get_selected_time()

        if current_time is None:
            raise RuntimeError(
                "Не удалось определить выбранное время."
            )

        print(
            f"[STEP {step}] "
            f"Сейчас: {current_time} "
            f"→ цель: {target_time}"
        )

        if current_time.upper() == target_time.upper():
            print(
                f"[SELECTED OK] {current_time}"
            )
            return True

        current_minutes = time_to_minutes(
            current_time
        )

        forward_distance = (
            target_minutes - current_minutes
        ) % (24 * 60)

        backward_distance = (
            current_minutes - target_minutes
        ) % (24 * 60)

        if forward_distance <= backward_distance:
            swipe_time_forward()
        else:
            swipe_time_backward()

    raise RuntimeError(
        f"Не удалось выбрать {target_time} "
        f"за {max_steps} шагов."
    )


def select_start_datetime(
    target_date,
    target_time,
):
    """
    Выбирает дату и время начала смены.

    Важно:
    сначала выбирается дата,
    затем время, потому что смена даты
    может автоматически изменить время.
    """

    print(
        f"[START DATETIME] Цель: "
        f"{target_date} {target_time}"
    )

    # Сначала выбираем дату.
    if not select_date(target_date):
        print(
            "[START DATETIME] "
            "Не удалось выбрать дату."
        )
        return False

    # После выбора даты выбираем время.
    if not select_time(target_time):
        print(
            "[START DATETIME] "
            "Не удалось выбрать время."
        )
        return False

    # Финальная проверка через UI.
    selected_datetime = get_selected_datetime()

    if selected_datetime is None:
        print(
            "[START DATETIME] "
            "Не удалось прочитать итоговое значение."
        )
        return False

    target_date_obj = (
        date.fromisoformat(target_date)
        if isinstance(target_date, str)
        else target_date
    )

    target_minutes = time_to_minutes(target_time)

    target_datetime = datetime(
        target_date_obj.year,
        target_date_obj.month,
        target_date_obj.day,
        target_minutes // 60,
        target_minutes % 60,
    )

    print(
        "[START DATETIME] Проверка: "
        f"{selected_datetime.strftime('%Y-%m-%d %I:%M %p')}"
    )

    if selected_datetime == target_datetime:
        print(
            "[START DATETIME OK] "
            f"{selected_datetime.strftime('%Y-%m-%d %I:%M %p')}"
        )
        return True

    print(
        "[START DATETIME ERROR] "
        f"Ожидалось "
        f"{target_datetime.strftime('%Y-%m-%d %I:%M %p')}, "
        f"получено "
        f"{selected_datetime.strftime('%Y-%m-%d %I:%M %p')}"
    )

    return False


if __name__ == "__main__":
    print("=== TIME PICKER ===")

    options = get_visible_time_options()

    print()
    print("Видимые варианты:")

    for option in options:
        print(
            f"{option['text']} "
            f"(Y={option['center_y']})"
        )

    print()

    selected = get_selected_time()
    selected_date = get_selected_date()
    selected_datetime = get_selected_datetime()

    print(
        f"[SELECTED] {selected}"
    )

    print(
    f"[SELECTED DATE] {selected_date}"
    )

    print(
    "[SELECTED DATETIME] "
    f"{selected_datetime.strftime('%Y-%m-%d %I:%M %p')}"
)