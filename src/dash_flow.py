import time

from detect_state import (
    STATE_DASH_AVAILABLE,
    STATE_DASH_PAUSED,
    STATE_DASH_START_BLOCKED,
    STATE_IDENTITY_VERIFICATION_REQUIRED,
    STATE_IDENTITY_VERIFICATION_SUCCESS,
    get_current_state,
)
from dump_ui import dump_ui
from schedule_time_picker import (
    find_clickable_by_text,
    run_adb,
)

def dismiss_verification_success():
    """
    Dismisses the successful verification screen
    using the Got it button.
    """

    xml_path = dump_ui()

    button = find_clickable_by_text(
        "Got it",
        xml_path=xml_path,
    )

    if button is None:
        print(
            "[DASH FLOW VERIFY ERROR] "
            "Got it button not found."
        )
        return False

    run_adb(
        "shell",
        "input",
        "tap",
        str(button["center_x"]),
        str(button["center_y"]),
    )

    print(
        "[DASH FLOW VERIFY OK] "
        "Got it button pressed."
    )

    time.sleep(0.8)

    return True


def try_start_dash(
    perform_click=False,
):
    """
    Attempts to start Dash from the main screen.

    By default, it runs safely:
    it finds the button but does not press it.

    Returns True only if
    the Dash button is found and the
    start attempt is allowed.
    """

    state = get_current_state()

    print(
        "[DASH FLOW] "
        f"Current state: {state}"
    )

    if state != STATE_DASH_AVAILABLE:
        print(
            "[DASH FLOW BLOCKED] "
            "Dash is currently unavailable."
        )
        return False

    xml_path = dump_ui()

    dash_button = find_clickable_by_text(
        "Dash",
        xml_path=xml_path,
    )

    if dash_button is None:
        print(
            "[DASH FLOW ERROR] "
            "Dash button not found."
        )
        return False

    print(
        "[DASH FLOW] "
        f"Dash button found: "
        f"{dash_button['bounds']}"
    )

    if not perform_click:
        print(
            "[DASH FLOW TEST] "
            "Clicking is disabled."
        )
        return True

    run_adb(
        "shell",
        "input",
        "tap",
        str(dash_button["center_x"]),
        str(dash_button["center_y"]),
    )

    print(
        "[DASH FLOW] "
        "Dash button pressed."
    )

    time.sleep(1.0)

    result_state = get_current_state()

    print(
        "[DASH FLOW RESULT] "
        f"State after click: {result_state}"
    )

    if result_state == STATE_DASH_PAUSED:
        print(
            "[DASH FLOW SUCCESS] "
            "Dash started successfully."
        )
        return True

    if (
        result_state
        == STATE_IDENTITY_VERIFICATION_REQUIRED
    ):
        print(
            "[DASH FLOW VERIFY] "
            "Manual verification is required."
        )
        return False

    if (
        result_state
        == STATE_IDENTITY_VERIFICATION_SUCCESS
    ):
        print(
            "[DASH FLOW VERIFY OK] "
            "Verification completed successfully."
        )

        if not dismiss_verification_success():
            return False

        result_state = get_current_state()

        print(
            "[DASH FLOW AFTER VERIFY] "
            f"State after Got it: {result_state}"
        )

        if result_state == STATE_DASH_PAUSED:
            print(
                "[DASH FLOW SUCCESS] "
                "Dash started successfully after verification."
            )
            return True

        return False

    if result_state == STATE_DASH_START_BLOCKED:
        print(
            "[DASH FLOW BLOCKED] "
            "DoorDash did not allow Dash to start."
        )
        print(
            "[DASH FLOW BLOCKED] "
            "No automatic retry will be made."
        )
        return False

    print(
        "[DASH FLOW UNKNOWN] "
        "Unexpected state received after pressing Dash: "
        f"{result_state}"
    )

    return False


if __name__ == "__main__":
    try_start_dash(
        perform_click=False,
    )