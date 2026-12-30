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
            "Кнопка Got it не найдена."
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
        "Кнопка Got it нажата."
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
        f"Текущее состояние: {state}"
    )

    if state != STATE_DASH_AVAILABLE:
        print(
            "[DASH FLOW BLOCKED] "
            "Dash сейчас недоступен."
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
            "Кнопка Dash не найдена."
        )
        return False

    print(
        "[DASH FLOW] "
        f"Dash найдена: "
        f"{dash_button['bounds']}"
    )

    if not perform_click:
        print(
            "[DASH FLOW TEST] "
            "Клик отключён."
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
        "Кнопка Dash нажата."
    )

    time.sleep(1.0)

    result_state = get_current_state()

    print(
        "[DASH FLOW RESULT] "
        f"Состояние после клика: {result_state}"
    )

    if result_state == STATE_DASH_PAUSED:
        print(
            "[DASH FLOW SUCCESS] "
            "Dash успешно запущен."
        )
        return True

    if (
        result_state
        == STATE_IDENTITY_VERIFICATION_REQUIRED
    ):
        print(
            "[DASH FLOW VERIFY] "
            "Требуется ручная верификация."
        )
        return False

    if (
        result_state
        == STATE_IDENTITY_VERIFICATION_SUCCESS
    ):
        print(
            "[DASH FLOW VERIFY OK] "
            "Верификация успешно завершена."
        )

        if not dismiss_verification_success():
            return False

        result_state = get_current_state()

        print(
            "[DASH FLOW AFTER VERIFY] "
            f"Состояние после Got it: {result_state}"
        )

        if result_state == STATE_DASH_PAUSED:
            print(
                "[DASH FLOW SUCCESS] "
                "Dash успешно запущен после верификации."
            )
            return True

        return False

    if result_state == STATE_DASH_START_BLOCKED:
        print(
            "[DASH FLOW BLOCKED] "
            "DoorDash не разрешил начать Dash."
        )
        print(
            "[DASH FLOW BLOCKED] "
            "Повторную попытку автоматически не делаем."
        )
        return False

    print(
        "[DASH FLOW UNKNOWN] "
        "После нажатия Dash получено "
        f"неожиданное состояние: {result_state}"
    )

    return False


if __name__ == "__main__":
    try_start_dash(
        perform_click=False,
    )