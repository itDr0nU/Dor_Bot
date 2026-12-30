import re

from dump_ui import dump_ui, extract_texts


STATE_IDENTITY_VERIFICATION_REQUIRED = (
    "identity_verification_required"
)

STATE_IDENTITY_VERIFICATION_SUCCESS = (
    "identity_verification_success"
)

STATE_SCHEDULED_DASH_READY = (
    "scheduled_dash_ready"
)

STATE_DASH_AVAILABLE = (
    "dash_available"
)

STATE_DASH_PAUSED = (
    "dash_paused"
)

STATE_DASH_START_BLOCKED = (
    "dash_start_blocked"
)

STATE_OFFLINE_HEAD_TO_ZONE = (
    "offline_head_to_zone"
)

STATE_OFFLINE_ZONE_FULL = (
    "offline_zone_full"
)

STATE_RATINGS = "ratings"
STATE_EARNINGS = "earnings"

STATE_SCHEDULE_AVAILABLE_EMPTY = (
    "schedule_available_empty"
)

STATE_SCHEDULE_AVAILABLE_SLOTS = (
    "schedule_available_slots"
)

STATE_SCHEDULE_SLOT_DETAILS = (
    "schedule_slot_details"
)

STATE_SCHEDULE_SCHEDULED_SLOTS = "schedule_scheduled_slots"

STATE_SCHEDULE_ERROR_MODAL = (
    "schedule_error_modal"
)

STATE_SCHEDULE_RETRY_MODAL = (
    "schedule_retry_modal"
)

STATE_UNKNOWN = "unknown"

SHIFT_TIME_PATTERN = re.compile(
    r"\b\d{1,2}:\d{2}"
    r"(?:\s*(?:AM|PM))?"
    r"\s*-\s*"
    r".*?"
    r"\b\d{1,2}:\d{2}\s*(?:AM|PM)\b",
    re.IGNORECASE,
)


def detect_state(texts):
    """
    Determines the current Dasher state
    using text from the Android UI hierarchy.
    """

    normalized = {
        text.strip().lower()
        for text in texts
        if text.strip()
    }

    # Check blocking states first.
    if any(
        "verify your identity to continue dashing" in text
        for text in normalized
    ):
        return STATE_IDENTITY_VERIFICATION_REQUIRED

    # Identity verification completed successfully.
    if (
        "your identity was successfully verified" in normalized
        and "got it" in normalized
    ):
        return STATE_IDENTITY_VERIFICATION_SUCCESS

    # Dash cannot start because of an old or missed shift.
    if (
        "can't start this dash right now" in normalized
        and "cannot check in a previous dash" in normalized
        and "got it" in normalized
    ):
        return STATE_DASH_START_BLOCKED

    # Error after attempting to save a shift.
    # DoorDash displays a modal dialog:
    # "Something went wrong" plus a "Got it" button.
    if (
        "something went wrong" in normalized
        and "got it" in normalized
    ):
        return STATE_SCHEDULE_ERROR_MODAL

    # Server or temporary Schedule error.
    # In this case, DoorDash displays
    # "Something went wrong" with a "Retry" button.
    if (
        "something went wrong" in normalized
        and "retry" in normalized
    ):
        return STATE_SCHEDULE_RETRY_MODAL

    # Ratings section.
    # Gold / Platinum levels are not used here,
    # because they may change.
    if (
        "your ratings" in normalized
        and "overall" in normalized
    ):
        return STATE_RATINGS

    # Earnings section.
    # Totals, dates, and promotional blocks are ignored,
    # because they change constantly.
    if (
        "view payout details" in normalized
        and "earnings history" in normalized
    ):
        return STATE_EARNINGS

    # Schedule → Available → no shifts are available.
    if any(
        "nothing available to schedule right now" in text
        for text in normalized
    ):
        return STATE_SCHEDULE_AVAILABLE_EMPTY

    # Shift configuration screen.
    # Start Time and End Time can be configured here,
    # then saved with the Save Dash button.
    if (
        "start time" in normalized
        and "end time" in normalized
        and "save dash" in normalized
        and any(
            text.startswith("choose a time to dash in")
            for text in normalized
        )
    ):
        return STATE_SCHEDULE_SLOT_DETAILS


    # Schedule -> Scheduled screen,
    # where an already booked shift appears.
    #
    # The word Scheduled is not used alone:
    # it also appears as a regular tab.
    if (
        any(
            text.startswith("start around ")
            for text in normalized
        )
        and "start" in normalized
    ):
        return STATE_SCHEDULE_SCHEDULED_SLOTS


    # Schedule → Available → at least one shift is available.
    if any(
        SHIFT_TIME_PATTERN.search(text)
        for text in normalized
    ):
        return STATE_SCHEDULE_AVAILABLE_SLOTS

    # Dash is already running but is paused.
    if (
        "dash paused" in normalized
        and "resume dash" in normalized
        and "end dash" in normalized
    ):
        return STATE_DASH_PAUSED

    if any(
        "start your scheduled dash" in text
        for text in normalized
    ):
        return STATE_DASH_AVAILABLE

    if any(
        "head to zone, offers are waiting" in text
        for text in normalized
    ):
        return STATE_OFFLINE_HEAD_TO_ZONE

    if any(
        "this zone's full right now" in text
        for text in normalized
    ):
        return STATE_OFFLINE_ZONE_FULL

    return STATE_UNKNOWN

def get_state_from_xml(xml_path):
    """
    Determines the current Dasher state
    from Android UI hierarchy text.
    """

    texts = extract_texts(xml_path)

    return detect_state(texts)


def get_current_state():
    """
    Obtains fresh UI data from the phone and returns
    the current Dasher state.
    """
    xml_path = dump_ui()

    return get_state_from_xml(xml_path)


if __name__ == "__main__":
    state = get_current_state()
    print(f"[STATE] {state}")