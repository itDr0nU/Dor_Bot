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

# Regular expression for time values such as:
# 12:00 AM
# 4:30 PM
TIME_PATTERN = re.compile(
    r"^\d{1,2}:\d{2}\s*(?:AM|PM)$",
    re.IGNORECASE,
)


# On this Redmi device, the selected time-wheel row
# is located approximately in this vertical area.
SELECTED_TOP = 1567
SELECTED_BOTTOM = 1699
# Horizontal area of the left date wheel.
DATE_LEFT = 88
DATE_RIGHT = 529


# Russian month abbreviations
# currently shown by DoorDash.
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
    Executes an ADB command.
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
            or "ADB command failed."
        )

    return result.stdout.strip()


def parse_bounds(bounds):
    """
    Converts a string such as:

    [660,1603][883,1663]

    into four coordinates:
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
            f"Invalid bounds: {bounds}"
        )

    return numbers


def find_clickable_by_text(
    target_text,
    xml_path=None,
):
    """
    Finds a text element in the UI
    and moves up to its nearest clickable parent.

    If xml_path is already provided,
    no new dump_ui() call is performed.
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
    Finds the clickable field
    located immediately after a text label.

    Examples:
    Start time -> Start Time field
    End Time   -> End Time field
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

            # Find the next clickable
            # element among adjacent nodes.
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
    Finds the field after the specified label
    and taps it through ADB.

    Examples:
    Start time
    End Time
    """

    field = find_clickable_after_label(label_text)

    if field is None:
        print(
            f"[FIELD] Field '{label_text}' not found."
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
    Closes the open picker using Cancel
    without changing the field value.
    """

    button = find_clickable_by_text("Cancel")

    if button is None:
        print(
            "[CANCEL] Cancel button not found."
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

    print("[CANCEL] Picker closed.")

    return True


def read_form_datetime(label_text):
    """
    Opens the Start Time or End Time field,
    reads the selected date and time,
    and then closes the picker using Cancel.

    The form value is not changed.
    """

    if not click_field_by_label(label_text):
        return None

    selected_datetime = get_selected_datetime()

    if selected_datetime is None:
        print(
            f"[VERIFY] Could not read "
            f"'{label_text}'."
        )

        # Attempt to close the picker safely.
        click_picker_cancel()
        return None

    print(
        f"[VERIFY] {label_text}: "
        f"{selected_datetime.strftime('%Y-%m-%d %I:%M %p')}"
    )

    if not click_picker_cancel():
        print(
            f"[VERIFY] Could not close "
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
    Verifies the applied
    Start Time and End Time values in the form.

    It does not save anything
    or press Save Dash.
    """

    start_datetime = read_form_datetime(
        "Start time"
    )

    if start_datetime is None:
        print(
            "[FORM VERIFY] "
            "Could not verify Start time."
        )
        return False

    end_datetime = read_form_datetime(
        "End Time"
    )

    if end_datetime is None:
        print(
            "[FORM VERIFY] "
            "Could not verify End Time."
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
        f"Expected: {expected_start}"
    )

    print(
        "[FORM VERIFY] "
        f"End:   {end_datetime} | "
        f"Expected: {expected_end}"
    )

    if start_datetime != expected_start:
        print(
            "[FORM VERIFY ERROR] "
            "Start time does not match."
        )
        return False

    if end_datetime != expected_end:
        print(
            "[FORM VERIFY ERROR] "
            "End Time does not match."
        )
        return False

    if end_datetime <= start_datetime:
        print(
            "[FORM VERIFY ERROR] "
            "End Time must be later than Start time."
        )
        return False

    print(
        "[FORM VERIFY OK] "
        "Start time and End Time confirmed."
    )

    return True


def set_form_datetime(
    label_text,
    target_date,
    target_time,
):
    """
    Sets the date and time
    in the Start Time or End Time field.

    Sequence:
    1. Open the requested field.
    2. Select the date.
    3. Select the time.
    4. Verify the selected datetime.
    5. Press Done.
    6. Recheck the form value.
    """

    print(
        f"[SET FIELD] {label_text} -> "
        f"{target_date} {target_time}"
    )

    # Open the requested picker.
    if not click_field_by_label(label_text):
        print(
            f"[SET FIELD ERROR] "
            f"Could not open '{label_text}'.",
        )
        return False

    # Select the date and time
    # in the already open picker.
    if not select_start_datetime(
        target_date,
        target_time,
    ):
        print(
            f"[SET FIELD ERROR] "
            f"Could not select a value "
            f"for '{label_text}'.",
        )

        click_picker_cancel()
        return False

    # Apply the selected value.
    if not click_picker_done():
        print(
            f"[SET FIELD ERROR] "
            f"Could not press Done "
            f"for '{label_text}'.",
        )
        return False

    # Re-read the form value independently.
    actual_datetime = read_form_datetime(
        label_text
    )

    if actual_datetime is None:
        print(
            f"[SET FIELD ERROR] "
            f"Could not verify '{label_text}'.",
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
            f"expected {expected_datetime}, "
            f"received {actual_datetime}."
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
    Fully prepares the shift form:

    1. Sets Start Time.
    2. Sets End Time.
    3. Rechecks both values.

    Save Dash is not pressed.
    """

    print(
        "[PREPARE FORM] Starting form preparation."
    )

    if not set_form_datetime(
        "Start time",
        target_start_date,
        target_start_time,
    ):
        print(
            "[PREPARE FORM ERROR] "
            "Could not set Start time."
        )
        return False

    if not set_form_datetime(
        "End Time",
        target_end_date,
        target_end_time,
    ):
        print(
            "[PREPARE FORM ERROR] "
            "Could not set End Time."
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
            "Final form verification failed."
        )
        return False

    print(
        "[PREPARE FORM OK] "
        "Start time and End Time set "
        "and confirmed."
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
    Verifies Start Time and End Time
    before pressing Save Dash.

    By default, perform_click=False,
    so the shift is not saved.
    """

    print("[SAVE DASH] Starting final verification.")

    verified = verify_form_datetimes(
        target_start_date,
        target_start_time,
        target_end_date,
        target_end_time,
    )

    if not verified:
        print(
            "[SAVE DASH BLOCKED] "
            "Start/End verification failed."
        )
        return False

    button = find_clickable_by_text("Save Dash")

    if button is None:
        print(
            "[SAVE DASH BLOCKED] "
            "Save Dash button not found."
        )
        return False

    print(
        "[SAVE DASH] Button found: "
        f"{button['bounds']}"
    )

    if not perform_click:
        print(
            "[SAVE DASH READY] "
            "All checks passed. "
            "Dry run: button NOT pressed."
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
        "Save Dash button pressed."
    )


    # After Save Dash, the screen may update
    # after a short delay, so check the state
    # several times.
    for attempt in range(1, 6):
        state = get_current_state()

        print(
            f"[SAVE DASH] Check {attempt}/5: "
            f"{state}"
        )

        if state == STATE_SCHEDULE_SCHEDULED_SLOTS:
            print(
                "[SAVE DASH OK] "
                "Shift successfully appeared in Scheduled."
            )
            return True

        time.sleep(0.7)

    print(
        "[SAVE DASH ERROR] "
        "After pressing Save Dash, "
        "the booked shift was not confirmed."
    )

    return False


def save_current_slot_as_is(
    perform_click=False,
    max_attempts=5,
):
    """
    Saves an already open shift without changing it.

    Start Time and End Time remain unchanged.

    By default, perform_click=False,
    so a safe dry-run is performed.
    """

    # Use one fresh XML file for both state verification
    # and finding the Save Dash button.
    xml_path = dump_ui()

    state = get_state_from_xml(
        xml_path
    )

    # If we are back on Available,
    # the shift form was not actually opened.
    # The shift was likely claimed by a competitor.
    if state in (
        STATE_SCHEDULE_AVAILABLE_SLOTS,
        STATE_SCHEDULE_AVAILABLE_EMPTY,
    ):
        print(
            "[FAST SAVE LOST] "
            "Shift form did not open. "
            f"Current state: {state}"
        )
        return False

    # During a fast card-to-form transition,
    # the first XML may capture an intermediate state.
    # Only in this case, allow one additional heavy check.
    if state == STATE_UNKNOWN:
        print(
            "[FAST SAVE RETRY] "
            "Transient state unknown. "
            "Performing one additional check."
        )

        xml_path = dump_ui()

        state = get_state_from_xml(
            xml_path
        )

    if state != STATE_SCHEDULE_SLOT_DETAILS:
        print(
            "[FAST SAVE BLOCKED] "
            f"Expected {STATE_SCHEDULE_SLOT_DETAILS}, "
            f"received: {state}"
        )
        return False

    button = find_clickable_by_text(
        "Save Dash",
        xml_path=xml_path,
    )

    if button is None:
        print(
            "[FAST SAVE BLOCKED] "
            "Save Dash button not found."
        )
        return False

    print(
        "[FAST SAVE] Button found: "
        f"{button['bounds']}"
    )

    if not perform_click:
        print(
            "[FAST SAVE READY] "
            "Shift is ready to be saved as is. "
            "Save Dash not pressed."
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
        "[FAST SAVE] Save Dash pressed."
    )

    for attempt in range(
        1,
        max_attempts + 1,
    ):
        time.sleep(0.5)

        state = get_current_state()

        print(
            f"[FAST SAVE] Check "
            f"{attempt}/{max_attempts}: {state}"
        )

        if (
            state
            == STATE_SCHEDULE_SCHEDULED_SLOTS
        ):
            print(
                "[FAST SAVE OK] "
                "Shift appeared in Scheduled."
            )
            return True

    print(
        "[FAST SAVE ERROR] "
        "Booking was not confirmed."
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
    Runs the complete booking flow
    for an already open available shift.

    By default, perform_click=False,
    so Save Dash is not actually pressed.
    """

    print("[BOOK SLOT] Starting booking flow.")

    # Verify that we are actually
    # on the shift-editing screen.
    state = get_current_state()

    if state != STATE_SCHEDULE_SLOT_DETAILS:
        print(
            "[BOOK SLOT BLOCKED] "
            f"Invalid state: {state}"
        )
        return False

    # Fully prepare the form.
    if not prepare_dash_form(
        target_start_date,
        target_start_time,
        target_end_date,
        target_end_time,
    ):
        print(
            "[BOOK SLOT ERROR] "
            "Form preparation failed."
        )
        return False

    # Verify the form and, when requested,
    # perform the real Save Dash action.
    if not save_dash_if_verified(
        target_start_date,
        target_start_time,
        target_end_date,
        target_end_time,
        perform_click=perform_click,
    ):
        print(
            "[BOOK SLOT ERROR] "
            "Final booking step failed."
        )
        return False

    if perform_click:
        print(
            "[BOOK SLOT OK] "
            "Shift successfully booked."
        )
    else:
        print(
            "[BOOK SLOT READY] "
            "Dry run completed successfully. "
            "Save Dash not pressed."
        )

    return True


def click_picker_done():
    """
    Finds the Done button in the open picker
    and taps it through ADB.

    This applies the selected date and time,
    but does not press Save Dash.
    """

    button = find_clickable_by_text("Done")

    if button is None:
        print(
            "[DONE] Done button not found."
        )
        return False

    print(
        "[DONE] Button found: "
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
        "[DONE] Tap completed."
    )

    return True


def get_visible_time_options():
    """
    Gets all visible time options
    in the open Start Time / End Time wheel.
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
    Converts picker date text
    into a date object.

    Examples:
    Today
    Tomorrow
    Aug. 16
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
            f"Unknown date format: {date_text}"
        )

    month_text = parts[0]
    day = int(parts[1])

    if month_text not in RU_MONTHS:
        raise ValueError(
            f"Unknown month: {month_text}"
        )

    month = RU_MONTHS[month_text]

    # The picker normally shows nearby future dates.
    year = today.year

    candidate = date(
        year,
        month,
        day,
    )

    # If the month has already passed, this likely
    # refers to the next calendar year.
    if candidate < today - timedelta(days=30):
        candidate = date(
            year + 1,
            month,
            day,
        )

    return candidate


def get_selected_date():
    """
    Determines the date selected
    in the picker's left wheel.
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

        # We only need the left date wheel
        # and the centrally selected row.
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
    Returns the selected date and time
    as one datetime object.

    Example:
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
    Determines the currently selected time.

    An option is considered selected when its center
    lies within the picker's central area.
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
    Moves the wheel forward by one step.

    Example:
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
    Moves the wheel backward by one step.

    Example:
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
    Moves the date wheel forward by one day.

    Example:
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
    Moves the date wheel backward by one day.

    Example:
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
    Selects the required date in the picker's left wheel.

    target_date may be passed as a string:
    "2026-08-16"

    After every swipe, the selected date
    is verified again through the UI.
    """

    if isinstance(target_date, str):
        target_date = date.fromisoformat(target_date)

    for _ in range(max_steps + 1):
        current_date = get_selected_date()

        if current_date is None:
            print("[DATE] Could not determine the selected date.")
            return False

        print(
            f"[DATE] Current: {current_date} | "
            f"Target: {target_date}"
        )

        if current_date == target_date:
            print(
                f"[DATE] Date selected: {current_date}"
            )
            return True

        if current_date < target_date:
            swipe_date_forward()
        else:
            swipe_date_backward()

    print(
        f"[DATE] Could not select {target_date} "
        f"within {max_steps} steps."
    )

    return False


def time_to_minutes(time_text):
    """
    Converts a time value such as:

    12:30 AM
    4:00 PM

    into the number of minutes after midnight.
    """

    match = re.match(
        r"^(\d{1,2}):(\d{2})\s*(AM|PM)$",
        time_text.strip(),
        re.IGNORECASE,
    )

    if not match:
        raise ValueError(
            f"Invalid time: {time_text}"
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
    Selects the required time in the open picker.

    After every swipe, Dor_Bot reads the UI again
    and verifies the currently selected time.

    This function does not press the Done button.
    """

    target_minutes = time_to_minutes(target_time)

    for step in range(max_steps):
        current_time = get_selected_time()

        if current_time is None:
            raise RuntimeError(
                "Could not determine the selected time."
            )

        print(
            f"[STEP {step}] "
            f"Current: {current_time} "
            f"→ target: {target_time}"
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
        f"Could not select {target_time} "
        f"within {max_steps} steps."
    )


def select_start_datetime(
    target_date,
    target_time,
):
    """
    Selects the shift start date and time.

    Important:
    the date is selected first,
    followed by the time, because changing the date
    may automatically change the time.
    """

    print(
        f"[START DATETIME] Target: "
        f"{target_date} {target_time}"
    )

    # Select the date first.
    if not select_date(target_date):
        print(
            "[START DATETIME] "
            "Could not select the date."
        )
        return False

    # After selecting the date, select the time.
    if not select_time(target_time):
        print(
            "[START DATETIME] "
            "Could not select the time."
        )
        return False

    # Perform the final verification through the UI.
    selected_datetime = get_selected_datetime()

    if selected_datetime is None:
        print(
            "[START DATETIME] "
            "Could not read the final value."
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
        "[START DATETIME] Verification: "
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
        f"Expected "
        f"{target_datetime.strftime('%Y-%m-%d %I:%M %p')}, "
        f"received "
        f"{selected_datetime.strftime('%Y-%m-%d %I:%M %p')}"
    )

    return False


if __name__ == "__main__":
    print("=== TIME PICKER ===")

    options = get_visible_time_options()

    print()
    print("Visible options:")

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