import re
import subprocess
import time
from datetime import date, datetime, timedelta
import xml.etree.ElementTree as ET

from dump_ui import ADB_PATH, dump_ui
from detect_state import (
    STATE_SCHEDULE_SLOT_DETAILS,
    get_current_state,
)


SHIFT_TIME_PATTERN = re.compile(
    r"\b\d{1,2}:\d{2}"
    r"(?:\s*(?:AM|PM))?"
    r"\s*-\s*"
    r".*?"
    r"\b\d{1,2}:\d{2}\s*(?:AM|PM)\b",
    re.IGNORECASE,
)

# Russian month abbreviations
# shown by DoorDash in Schedule.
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


SLOT_INTERVAL_PATTERN = re.compile(
    r"(?P<start_month>\S+)\s+"
    r"(?P<start_day>\d{1,2}),\s*"
    r"(?P<start_time>"
    r"\d{1,2}:\d{2}"
    r"(?:\s*(?:AM|PM))?"
    r")"
    r"\s*-\s*"
    r"(?P<end_month>\S+)\s+"
    r"(?P<end_day>\d{1,2}),\s*"
    r"(?P<end_time>"
    r"\d{1,2}:\d{2}\s*(?:AM|PM)"
    r")",
    re.IGNORECASE,
)


SCHEDULED_INTERVAL_PATTERN = re.compile(
    r"^\s*"
    r"(?P<start_time>\d{1,2}(?::\d{2})?\s*(?:AM|PM))"
    r"\s*-\s*"
    r"(?P<end_time>\d{1,2}(?::\d{2})?\s*(?:AM|PM))"
    r"\s*$",
    re.IGNORECASE,
)


def parse_slot_interval(slot_text):
    """
    Converts an available-shift text value
    into real datetime start and end values.

    Example:
    Aug. 20, 12:00 AM - Aug. 21, 4:00 AM
    """

    match = SLOT_INTERVAL_PATTERN.search(
        slot_text
    )

    if match is None:
        raise ValueError(
            f"Не удалось разобрать смену: {slot_text}"
        )

    start_month_text = (
        match.group("start_month").lower()
    )
    end_month_text = (
        match.group("end_month").lower()
    )

    if start_month_text not in RU_MONTHS:
        raise ValueError(
            f"Неизвестный месяц: {start_month_text}"
        )

    if end_month_text not in RU_MONTHS:
        raise ValueError(
            f"Неизвестный месяц: {end_month_text}"
        )

    start_month = RU_MONTHS[start_month_text]
    end_month = RU_MONTHS[end_month_text]

    start_day = int(
        match.group("start_day")
    )

    end_day = int(
        match.group("end_day")
    )

    start_time_text = (
        match.group("start_time")
        .strip()
        .upper()
    )

    end_time_text = (
        match.group("end_time")
        .strip()
        .upper()
    )

    # DoorDash sometimes abbreviates the range:
    # 9:00 - 9:30 PM
    #
    # If the start time has no AM/PM,
    # use the end range's meridiem.
    if not re.search(
        r"\b(?:AM|PM)\b",
        start_time_text,
    ):
        end_meridiem_match = re.search(
            r"\b(AM|PM)\b",
            end_time_text,
        )

        if end_meridiem_match is None:
            raise ValueError(
                "Не удалось определить AM/PM "
                f"для начала смены: {slot_text}"
            )

        start_time_text = (
            f"{start_time_text} "
            f"{end_meridiem_match.group(1)}"
        )

    start_time = datetime.strptime(
        start_time_text,
        "%I:%M %p",
    ).time()

    end_time = datetime.strptime(
        end_time_text,
        "%I:%M %p",
    ).time()

    today = date.today()

    # First, assume the current year.
    start_date = date(
        today.year,
        start_month,
        start_day,
    )

    # If the date appears to be in the past,
    # treat it as a date in the next year.
    if start_date < today - timedelta(days=30):
        start_date = date(
            today.year + 1,
            start_month,
            start_day,
        )

    start_datetime = datetime.combine(
        start_date,
        start_time,
    )

    # First, assume the end belongs
    # to the same year.
    end_date = date(
        start_date.year,
        end_month,
        end_day,
    )

    # Example:
    # Dec. 31 -> Jan. 1
    # means crossing the New Year.
    if end_date < start_date:
        end_date = date(
            start_date.year + 1,
            end_month,
            end_day,
        )

    end_datetime = datetime.combine(
        end_date,
        end_time,
    )

    if end_datetime <= start_datetime:
        raise ValueError(
            "Конец смены должен быть позже начала: "
            f"{slot_text}"
        )

    return {
        "start": start_datetime,
        "end": end_datetime,
    }


def bounds_center(bounds):
    """
    Accepts a string in the format:
    [0,898][1080,1139]

    Returns the center coordinates:
    (540, 1018)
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

    left, top, right, bottom = numbers

    x = (left + right) // 2
    y = (top + bottom) // 2

    return x, y


WEEKDAY_NAMES = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def get_schedule_day_desc(target_date):
    """
    Returns the content-desc for the DoorDash calendar day.

    Example:
    Friday 2026-08-21
    """
    weekday = WEEKDAY_NAMES[target_date.weekday()]

    return f"{weekday} {target_date:%Y-%m-%d}"


def find_schedule_day(xml_path, target_date):
    """
    Finds the required day in the DoorDash calendar.

    DoorDash stores the date content-desc and checked state
    in separate UI elements with identical bounds.
    Therefore, the elements are associated by bounds.
    """
    root = ET.parse(xml_path).getroot()

    target_desc = get_schedule_day_desc(target_date)

    # First, find the element with the exact content-desc:
    # for example, "Friday 2026-08-21".
    target_bounds = None

    for node in root.iter():
        content_desc = node.attrib.get(
            "content-desc",
            "",
        )

        if (
            content_desc == target_desc
            or content_desc.endswith(
                f", {target_desc}"
            )
        ):
            target_bounds = node.attrib.get(
                "bounds",
                "",
            )
            break

    if not target_bounds:
        return None

    # Now, among elements with the same bounds, find
    # the clickable container for the required day.
    clickable_node = None

    for node in root.iter():
        if node.attrib.get("bounds") != target_bounds:
            continue

        if node.attrib.get("clickable") == "true":
            clickable_node = node

            # This checkable container is the best match,
            # because DoorDash stores checked=true/false in it.
            if node.attrib.get("checkable") == "true":
                break

    if clickable_node is None:
        return None

    return {
        "desc": target_desc,
        "bounds": target_bounds,
        "checked": (
            clickable_node.attrib.get("checkable") == "true"
            and clickable_node.attrib.get("checked") == "true"
        ),
    }


def select_schedule_date(target_date, max_attempts=3):
    """
    Selects the required date in the DoorDash calendar.

    After tapping, verifies that the clickable container
    for the required day has checked=true.
    """
    if isinstance(target_date, str):
        target_date = date.fromisoformat(target_date)

    print(
        f"[SELECT DATE] Выбираем дату "
        f"{target_date:%Y-%m-%d}."
    )

    for attempt in range(1, max_attempts + 1):
        xml_path = dump_ui()
        day = find_schedule_day(
            xml_path,
            target_date,
        )

        if day is None:
            print(
                "[SELECT DATE ERROR] "
                "Нужный день не найден в календаре."
            )
            return False

        if day["checked"]:
            print(
                "[SELECT DATE OK] "
                "Нужная дата уже выбрана."
            )
            return True

        x, y = bounds_center(day["bounds"])

        print(
            f"[SELECT DATE] Попытка "
            f"{attempt}/{max_attempts}: "
            f"tap {x},{y}"
        )

        subprocess.run(
            [
                str(ADB_PATH),
                "shell",
                "input",
                "tap",
                str(x),
                str(y),
            ],
            check=True,
        )

        time.sleep(0.25)

    # Final verification.
    xml_path = dump_ui()

    day = find_schedule_day(
        xml_path,
        target_date,
    )

    if day and day["checked"]:
        print(
            "[SELECT DATE OK] "
            "Дата успешно выбрана."
        )
        return True

    print(
        "[SELECT DATE ERROR] "
        "Не удалось подтвердить выбранную дату."
    )

    return False

def refresh_schedule_date(
    target_date,
    xml_path=None,
):
    """
    Forces Available to refresh for the target date:

    1. Tap an adjacent day.
    2. Wait briefly.
    3. Return to the target day.

    Coordinates for both dates come from one fresh XML file,
    so no additional dump_ui() calls are needed.
    """

    if xml_path is None:
        xml_path = dump_ui()

    target_day = find_schedule_day(
        xml_path,
        target_date,
    )

    if target_day is None:
        print(
            "[REFRESH DATE ERROR] "
            "Целевая дата не найдена."
        )
        return False

    if not target_day["checked"]:
        print(
            "[REFRESH DATE ERROR] "
            "Целевая дата сейчас не выбрана."
        )
        return False

    # Try the previous day first.
    neighbor_date = target_date - timedelta(days=1)

    neighbor_day = find_schedule_day(
        xml_path,
        neighbor_date,
    )

    # If the previous day is not in the current calendar,
    # use the next day.
    if neighbor_day is None:
        neighbor_date = target_date + timedelta(days=1)

        neighbor_day = find_schedule_day(
            xml_path,
            neighbor_date,
        )

    if neighbor_day is None:
        print(
            "[REFRESH DATE ERROR] "
            "Соседняя дата не найдена."
        )
        return False

    neighbor_x, neighbor_y = bounds_center(
        neighbor_day["bounds"]
    )

    target_x, target_y = bounds_center(
        target_day["bounds"]
    )

    print(
        "[REFRESH DATE] "
        f"{target_date:%Y-%m-%d} -> "
        f"{neighbor_date:%Y-%m-%d} -> "
        f"{target_date:%Y-%m-%d}"
    )

    try:
        # Send the first tap asynchronously:
        # switch to the adjacent date.
        first_tap = subprocess.Popen(
            [
                str(ADB_PATH),
                "shell",
                "input",
                "tap",
                str(neighbor_x),
                str(neighbor_y),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Allow DoorDash time to start processing
        # the switch to the adjacent date.
        time.sleep(0.25)

        # Send the second tap asynchronously:
        # return to the target date.
        second_tap = subprocess.Popen(
            [
                str(ADB_PATH),
                "shell",
                "input",
                "tap",
                str(target_x),
                str(target_y),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Before exiting, ensure
        # both ADB commands have completed.
        first_tap.wait()
        second_tap.wait()

    except OSError as error:
        print(
            "[REFRESH DATE ERROR] "
            f"Не удалось выполнить переключение дат: {error}"
        )
        return False

    print(
        "[REFRESH DATE OK] "
        "Переключение дат выполнено."
    )

    return True

def extract_available_slots(
    xml_path,
    target_date,
):
    """
    Extracts available shifts from the UI hierarchy.

    The live DoorDash Available view may show:
    9:00 - 9:30 PM
    8:30 - 10:00 PM
    11:30 PM - 12:00 AM

    The date comes from target_date.
    """

    if isinstance(target_date, str):
        target_date = date.fromisoformat(
            target_date
        )

    tree = ET.parse(xml_path)
    root = tree.getroot()

    # ElementTree does not retain parent references,
    # so build a child -> parent lookup table.
    parent_map = {
        child: parent
        for parent in root.iter()
        for child in parent
    }

    slots = []
    seen = set()

    # Short, real Available interval format.
    short_interval_pattern = re.compile(
        r"^\s*"
        r"(?P<start_clock>\d{1,2}:\d{2})"
        r"(?:\s*(?P<start_meridiem>AM|PM))?"
        r"\s*-\s*"
        r"(?P<end_clock>\d{1,2}:\d{2})"
        r"\s*(?P<end_meridiem>AM|PM)"
        r"\s*$",
        re.IGNORECASE,
    )

    for node in root.iter("node"):
        text = node.attrib.get(
            "text",
            "",
        ).strip()

        if not text:
            continue

        if not SHIFT_TIME_PATTERN.search(text):
            continue

        # Move upward from the text
        # until the nearest clickable element is found.
        clickable_node = parent_map.get(node)

        while clickable_node is not None:
            if (
                clickable_node.attrib.get(
                    "clickable"
                )
                == "true"
            ):
                break

            clickable_node = parent_map.get(
                clickable_node
            )

        if clickable_node is None:
            continue

        bounds = clickable_node.attrib.get(
            "bounds",
            "",
        )

        # Guard against possible duplicates.
        key = (
            text,
            bounds,
        )

        if key in seen:
            continue

        seen.add(key)

        short_match = (
            short_interval_pattern.fullmatch(
                text
            )
        )

        if short_match is not None:
            start_meridiem = (
                short_match.group(
                    "start_meridiem"
                )
                or short_match.group(
                    "end_meridiem"
                )
            )

            start_time_text = (
                f"{short_match.group('start_clock')} "
                f"{start_meridiem}"
            ).upper()

            end_time_text = (
                f"{short_match.group('end_clock')} "
                f"{short_match.group('end_meridiem')}"
            ).upper()

            start_time = datetime.strptime(
                start_time_text,
                "%I:%M %p",
            ).time()

            end_time = datetime.strptime(
                end_time_text,
                "%I:%M %p",
            ).time()

            start_datetime = datetime.combine(
                target_date,
                start_time,
            )

            end_datetime = datetime.combine(
                target_date,
                end_time,
            )

            # Example:
            # 11:30 PM - 12:00 AM
            if end_datetime <= start_datetime:
                end_datetime += timedelta(
                    days=1
                )

            interval = {
                "start": start_datetime,
                "end": end_datetime,
            }

        else:
            # Retain the old full format
            # as a compatible fallback.
            interval = parse_slot_interval(
                text
            )

        slots.append(
            {
                "text": text,
                "bounds": bounds,
                "start": interval["start"],
                "end": interval["end"],
            }
        )

    return slots


def extract_scheduled_slots(
    xml_path,
    target_date,
):
    """
    Extracts already booked shifts
    from Schedule -> Scheduled.

    Example text:
    5 PM - 9:30 PM
    11 PM - 12 AM
    """

    if isinstance(target_date, str):
        target_date = date.fromisoformat(
            target_date
        )

    tree = ET.parse(xml_path)
    root = tree.getroot()

    slots = []
    seen = set()

    for node in root.iter("node"):
        text = node.attrib.get(
            "text",
            "",
        ).strip()

        if not text:
            continue

        match = SCHEDULED_INTERVAL_PATTERN.fullmatch(
            text
        )

        if match is None:
            continue

        if text in seen:
            continue

        seen.add(text)

        start_text = match.group(
            "start_time"
        ).upper()

        end_text = match.group(
            "end_time"
        ).upper()

        # Scheduled may use either "5 PM"
        # or "5:30 PM".
        def parse_time(value):
            for fmt in (
                "%I:%M %p",
                "%I %p",
            ):
                try:
                    return datetime.strptime(
                        value,
                        fmt,
                    ).time()
                except ValueError:
                    pass

            raise ValueError(
                f"Не удалось разобрать время: {value}"
            )

        start_time = parse_time(
            start_text
        )

        end_time = parse_time(
            end_text
        )

        start_datetime = datetime.combine(
            target_date,
            start_time,
        )

        end_datetime = datetime.combine(
            target_date,
            end_time,
        )

        # Example:
        # 11 PM -> 12 AM
        # the end belongs to the following day.
        if end_datetime <= start_datetime:
            end_datetime += timedelta(
                days=1
            )

        slots.append(
            {
                "text": text,
                "start": start_datetime,
                "end": end_datetime,
            }
        )

    print(
        "[SCHEDULED SLOTS] "
        f"Найдено занятых смен: {len(slots)}"
    )

    for index, slot in enumerate(
        slots,
        start=1,
    ):
        print(
            f"[SCHEDULED {index}] "
            f"{slot['start']} -> "
            f"{slot['end']}"
        )

    return slots


def slots_overlap(
    slot,
    occupied_slot,
):
    """
    Checks whether two intervals overlap.

    Shared boundary times are not considered overlapping:
    5:00 PM - 9:30 PM
    9:30 PM - 11:00 PM
    can be booked consecutively.
    """

    return (
        slot["start"] < occupied_slot["end"]
        and slot["end"] > occupied_slot["start"]
    )


def has_scheduled_overlap(
    slot,
    occupied_slots,
):
    """
    Returns True if the available shift
    overlaps at least one scheduled shift.
    """

    return any(
        slots_overlap(
            slot,
            occupied_slot,
        )
        for occupied_slot in occupied_slots
    )


def parse_clock_time(time_text):
    """
    Converts a time value such as:
    12:00 PM
    4:30 AM

    into a time object.
    """

    return datetime.strptime(
        time_text.strip().upper(),
        "%I:%M %p",
    ).time()


def choose_best_slot(
    slots,
    target_date,
    preferred_start_time="12:00 PM",
    preferred_end_time="12:00 AM",
):
    """
    Selects the shift with the greatest overlap
    with the desired work window.

    Example:
    desired window:
    12:00 PM -> 12:00 AM

    available shift:
    12:00 AM -> 4:00 AM the following day

    result:
    12:00 PM -> 12:00 AM
    """

    if isinstance(target_date, str):
        target_date = date.fromisoformat(
            target_date
        )

    preferred_start = parse_clock_time(
        preferred_start_time
    )

    preferred_end = parse_clock_time(
        preferred_end_time
    )

    target_start = datetime.combine(
        target_date,
        preferred_start,
    )

    target_end = datetime.combine(
        target_date,
        preferred_end,
    )

    # Example:
    # 12:00 PM -> 12:00 AM
    # means crossing midnight.
    if target_end <= target_start:
        target_end += timedelta(days=1)

    candidates = []

    for slot in slots:
        overlap_start = max(
            slot["start"],
            target_start,
        )

        overlap_end = min(
            slot["end"],
            target_end,
        )

        if overlap_end <= overlap_start:
            continue

        duration_seconds = (
            overlap_end - overlap_start
        ).total_seconds()

        candidates.append(
            {
                "slot": slot,
                "booking_start": overlap_start,
                "booking_end": overlap_end,
                "duration_seconds": duration_seconds,
            }
        )

    if not candidates:
        print(
            "[BEST SLOT] "
            "Подходящих смен не найдено."
        )
        return None

    candidates.sort(
        key=lambda item: item["duration_seconds"],
        reverse=True,
    )

    best = candidates[0]

    print(
        "[BEST SLOT] Исходная смена: "
        f"{best['slot']['text']}"
    )

    print(
        "[BEST SLOT] Бронируем: "
        f"{best['booking_start']} -> "
        f"{best['booking_end']}"
    )

    print(
        "[BEST SLOT] Длительность: "
        f"{best['duration_seconds'] / 3600:.1f} ч."
    )

    return best


def get_priority_work_slots(
    slots,
    target_date,
    occupied_slots=None,
    work_period="DAY",
):
    """
    Retains only shifts that fully fit within
    the selected work period:

    - DAY: 12:00 PM -> 12:00 AM the following day
    - NIGHT: 12:00 AM -> 12:00 PM
    - ANY TIME: 12:00 AM -> 12:00 AM the following day

    Priority:
    1. Longer duration.
    2. For equal durations, earlier start time.
    """
    if occupied_slots is None:
        occupied_slots = []

    if isinstance(target_date, str):
        target_date = date.fromisoformat(
            target_date
        )

    work_windows = {
        "DAY": ("12:00 PM", "12:00 AM", 1),
        "NIGHT": ("12:00 AM", "12:00 PM", 0),
        "ANY TIME": ("12:00 AM", "12:00 AM", 1),
    }

    if work_period not in work_windows:
        raise ValueError(f"Unknown work period: {work_period}")

    start_time, end_time, end_day_offset = work_windows[work_period]

    work_start = datetime.combine(
        target_date,
        parse_clock_time(start_time),
    )

    work_end = datetime.combine(
        target_date + timedelta(days=end_day_offset),
        parse_clock_time(end_time),
    )

    print(
        f"[WORK PERIOD] {work_period}: "
        f"{work_start} -> {work_end}"
    )

    eligible = []

    for slot in slots:
        slot_start = slot["start"]
        slot_end = slot["end"]
        # Already occupied Scheduled intervals
        # exclude before selecting the priority shift.
        if has_scheduled_overlap(
            slot,
            occupied_slots,
        ):
            print(
                "[WORK SLOT SKIP] "
                f"Пересечение с Scheduled: "
                f"{slot['text']}"
            )
            continue
        # Do not cut the shift.
        # It must fit completely
        # within the selected work window.
        if slot_start < work_start:
            continue

        if slot_end > work_end:
            continue

        duration_seconds = (
            slot_end - slot_start
        ).total_seconds()

        eligible.append(
            {
                **slot,
                "duration_seconds": duration_seconds,
            }
        )

    # Start with the longest shift.
    # For equal durations,
    # prefer the earlier start time.
    eligible.sort(
        key=lambda slot: (
            -slot["duration_seconds"],
            slot["start"],
        )
    )

    if eligible:
        print(
            f"[WORK SLOTS] "
            f"Подходящих смен: {len(eligible)}"
        )

    for index, slot in enumerate(
        eligible,
        start=1,
    ):
        hours = (
            slot["duration_seconds"] / 3600
        )

        print(
            f"[PRIORITY {index}] "
            f"{slot['start']} -> {slot['end']} "
            f"({hours:.1f} ч.)"
        )

    return eligible


def open_slot(
    slot,
    max_attempts=5,
    verify_open=True,
):
    """
    Opens a specific, previously selected shift.

    slot must be an object
    obtained from extract_available_slots().
    """

    x, y = bounds_center(
        slot["bounds"]
    )

    print(
        "[OPEN SLOT] Выбрана смена: "
        f"{slot['text']}"
    )

    print(
        f"[OPEN SLOT] Tap: X={x}, Y={y}"
    )

    # Fast path:
    # Send the tap asynchronously and immediately
    # pass control to the visual detector.
    if not verify_open:
        try:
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
        except OSError as error:
            print(
                "[OPEN SLOT ERROR] "
                f"Не удалось запустить ADB tap: {error}"
            )
            return False

        print(
            "[OPEN SLOT FAST] "
            "Асинхронный tap отправлен."
        )
        return True

    # Standard safe path:
    # Wait for the ADB tap to complete,
    # then verify that the form has opened.
    try:
        subprocess.run(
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
            check=True,
        )
    except (
        OSError,
        subprocess.CalledProcessError,
    ) as error:
        print(
            "[OPEN SLOT ERROR] "
            f"Не удалось открыть смену: {error}"
        )
        return False

    # DoorDash may open the form
    # with a slight delay.
    for attempt in range(1, max_attempts + 1):
        time.sleep(0.5)

        state = get_current_state()

        print(
            f"[OPEN SLOT] Проверка "
            f"{attempt}/{max_attempts}: {state}"
        )

        if state == STATE_SCHEDULE_SLOT_DETAILS:
            print(
                "[OPEN SLOT OK] "
                "Форма смены успешно открыта."
            )
            return True

    print(
        "[OPEN SLOT ERROR] "
        "Форма смены не была подтверждена."
    )

    return False


def open_available_slot(
    target_date,
    slot_number=1,
    max_attempts=5,
):
    """
    Finds available shifts on the Available screen
    and opens the specified shift.

    slot_number starts at 1:
    1 = first shift found,
    2 = second shift, and so on.

    After tapping, verifies
    that DoorDash actually transitioned
    to the schedule_slot_details screen.
    """

    xml_path = dump_ui()
    slots = extract_available_slots(
        xml_path,
        target_date,
    )

    if not slots:
        print(
            "[OPEN SLOT] "
            "Доступные смены не найдены."
        )
        return None

    if slot_number < 1 or slot_number > len(slots):
        print(
            "[OPEN SLOT ERROR] "
            f"Запрошена смена №{slot_number}, "
            f"но найдено только {len(slots)}."
        )
        return None

    slot = slots[slot_number - 1]

    x, y = bounds_center(
        slot["bounds"]
    )

    print(
        f"[OPEN SLOT] Смена №{slot_number}: "
        f"{slot['text']}"
    )

    print(
        f"[OPEN SLOT] Tap: X={x}, Y={y}"
    )

    result = subprocess.run(
        [
            str(ADB_PATH),
            "shell",
            "input",
            "tap",
            str(x),
            str(y),
        ],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        print(
            "[OPEN SLOT ERROR] "
            "ADB tap завершился ошибкой."
        )
        return None

    # After the tap, DoorDash may
    # take some time to open the form.
    for attempt in range(1, max_attempts + 1):
        time.sleep(0.5)

        state = get_current_state()

        print(
            f"[OPEN SLOT] Проверка "
            f"{attempt}/{max_attempts}: {state}"
        )

        if state == STATE_SCHEDULE_SLOT_DETAILS:
            print(
                "[OPEN SLOT OK] "
                "Форма смены успешно открыта."
            )
            return slot

    print(
        "[OPEN SLOT ERROR] "
        "После нажатия форма смены "
        "не была подтверждена."
    )

    return None


if __name__ == "__main__":
    target_date = date.today()

    xml_path = dump_ui()
    slots = extract_available_slots(
        xml_path,
        target_date,
    )

    print(f"[FOUND] {len(slots)} available slot(s)")
    print()

    for index, slot in enumerate(slots, start=1):
        x, y = bounds_center(slot["bounds"])

        print(f"[SLOT {index}]")
        print(f"Text:   {slot['text']}")
        print(f"Start:  {slot['start']}")
        print(f"End:    {slot['end']}")
        print(f"Bounds: {slot['bounds']}")
        print(f"Center: X={x}, Y={y}")
        print()