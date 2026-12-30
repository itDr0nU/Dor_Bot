import xml.etree.ElementTree as ET
from datetime import datetime

from dump_ui import dump_ui
from detect_state import (
    get_state_from_xml,
    STATE_SCHEDULE_SLOT_DETAILS,
)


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


def parse_form_time(text, year):
    parts = text.strip().split(" at ")

    if len(parts) != 2:
        return None

    date_part, time_part = parts

    tokens = date_part.split()
    if len(tokens) != 2:
        return None

    month = RU_MONTHS.get(tokens[0].lower())
    if month is None:
        return None

    try:
        day = int(tokens[1])
        clock = datetime.strptime(
            time_part, "%I:%M %p"
        )
        return datetime(
            year, month, day,
            clock.hour, clock.minute
        )
    except ValueError:
        return None


def verify_slot_details_xml(slot, xml_path=None):
    if xml_path is None:
        xml_path = dump_ui()

    state = get_state_from_xml(xml_path)

    if state != STATE_SCHEDULE_SLOT_DETAILS:
        print(
            "[SLOT VERIFY BLOCKED] "
            f"Incorrect screen: {state}"
        )
        return False

    root = ET.parse(xml_path).getroot()

    values = {}

    for node in root.iter("node"):
        resource_id = node.get("resource-id", "")

        if resource_id in (
            "schedule_start_time_field",
            "schedule_end_time_field",
        ):
            values[resource_id] = node.get("text", "")

    start = slot["start"]
    end = slot["end"]

    actual_start = parse_form_time(
        values.get("schedule_start_time_field", ""),
        start.year,
    )

    actual_end = parse_form_time(
        values.get("schedule_end_time_field", ""),
        end.year,
    )

    valid = (
        actual_start == start
        and actual_end == end
    )

    print(
        "[SLOT VERIFY] "
        f"Start: {actual_start} / expected: {start}"
    )
    print(
        "[SLOT VERIFY] "
        f"End: {actual_end} / expected: {end}"
    )
    print(
        "[SLOT VERIFY] "
        f"{'PASS' if valid else 'BLOCKED'}"
    )

    return valid
