from detect_state import (
    STATE_SCHEDULE_AVAILABLE_EMPTY,
    STATE_SCHEDULE_AVAILABLE_SLOTS,
    STATE_SCHEDULE_RETRY_MODAL,
)


def decide_retry_action(state, phase):
    """
    Determines a safe action based on the Schedule state.
    It does not use ADB, perform clicks, or wait.
    """

    if phase == "after_cooldown":
        if state == STATE_SCHEDULE_RETRY_MODAL:
            return "RETRY_ALLOWED"
        return "STOP_NO_CLICK"

    if phase == "after_retry":
        if state in (
            STATE_SCHEDULE_AVAILABLE_EMPTY,
            STATE_SCHEDULE_AVAILABLE_SLOTS,
        ):
            return "RECOVERED"

        if state == STATE_SCHEDULE_RETRY_MODAL:
            return "STOP_RETRY_FAILED"

        return "STOP_UNEXPECTED"

    raise ValueError(f"Unknown phase: {phase}")


def main():
    cases = [
        (
            "Error remained after cooldown",
            STATE_SCHEDULE_RETRY_MODAL,
            "after_cooldown",
            "RETRY_ALLOWED",
        ),
        (
            "Error disappeared after cooldown",
            STATE_SCHEDULE_AVAILABLE_EMPTY,
            "after_cooldown",
            "STOP_NO_CLICK",
        ),
        (
            "Retry restored Available",
            STATE_SCHEDULE_AVAILABLE_SLOTS,
            "after_retry",
            "RECOVERED",
        ),
        (
            "Retry did not help",
            STATE_SCHEDULE_RETRY_MODAL,
            "after_retry",
            "STOP_RETRY_FAILED",
        ),
        (
            "Unknown state",
            "unknown_state",
            "after_retry",
            "STOP_UNEXPECTED",
        ),
    ]

    passed = 0

    for name, state, phase, expected in cases:
        result = decide_retry_action(state, phase)

        success = result == expected

        print(
            f"[{'PASS' if success else 'FAIL'}] "
            f"{name}: {result}"
        )

        if success:
            passed += 1

    print()
    print(
        f"[TEST SUMMARY] {passed}/{len(cases)}"
    )

    if passed == len(cases):
        print("[TEST COMPLETED] All scenarios passed.")
    else:
        print("[TEST FAILED] Errors found.")


if __name__ == "__main__":
    main()
