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

# Limit the number of consecutive fast refresh operations.
# Live testing showed an error after roughly
# 15 fast cycles, so the initial limit is conservative at 5.
BURST_MAX_CYCLES = 5

# Pause between fast-refresh series.
# This value is still experimental.
BURST_COOLDOWN_SECONDS = 30.0

# Watch mode:
# "passive" — steady search throughout the day;
# "burst"   — fast search inside a short drop window.
WATCH_MODE = "burst"

# Pause between refreshes in passive mode.
PASSIVE_INTERVAL_SECONDS = 8.0

def main():
    """
    Quickly watches for suitable shifts.

    IMPORTANT:
    this watcher does not currently refresh DoorDash itself.
    It monitors changes to an already open Available screen.
    The refresh mechanism may be added separately after testing.
    """

    target_date = date.today() + timedelta(
        days=DAYS_AHEAD
    )

    print(
        "[WATCH AVAILABLE] "
        f"Target date: {target_date}"
    )

    # Select the required date once automatically.
    if not select_schedule_date(target_date):
        print(
            "[WATCH AVAILABLE ERROR] "
            "Failed to select target date."
        )
        return

    # -------------------------------------------------
    # Read already booked Scheduled shifts once.
    # This runs only at watcher startup,
    # so the hot loop is not slowed down.
    # -------------------------------------------------

    scheduled_button = find_clickable_by_text(
        "Scheduled"
    )

    if scheduled_button is None:
        print(
            "[WATCH AVAILABLE ERROR] "
            "Scheduled tab not found."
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
        # Scheduled may be empty.
        occupied_slots = []

        print(
            "[WATCH OCCUPIED] "
            "No booked shifts found."
        )

    print(
        "[WATCH OCCUPIED] "
        f"Occupied intervals in memory: "
        f"{len(occupied_slots)}"
    )

    # Return to Available
    # before starting the fast watcher.
    if not return_to_available():
        print(
            "[WATCH AVAILABLE ERROR] "
            "Failed to return to Available "
            "after reading Scheduled."
        )
        return

    print(
        "[WATCH AVAILABLE] "
        "Date selected. Starting monitoring."
    )
    if PERFORM_CLICK:
        print(
            "[WATCH AVAILABLE MODE] "
            "Live mode: Save Dash will be tapped."
        )
    else:
        print(
            "[WATCH AVAILABLE MODE] "
            "Dry-run: Save Dash will not be tapped."
        )
    print()

    # The first XML provides the initial calendar map.
    # Later cycles reuse the fresh XML from the previous scan.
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
                    f"Completed {burst_cycles} "
                    "fast cycles."
                )
                print(
                    "[WATCH BURST] "
                    f"Pausing for "
                    f"{BURST_COOLDOWN_SECONDS:.0f} seconds."
                )

                time.sleep(
                    BURST_COOLDOWN_SECONDS
                )

                burst_cycles = 0

                print(
                    "[WATCH BURST] "
                    "Monitoring continues."
                )
            cycle_started = time.perf_counter()

            if not refresh_schedule_date(
                target_date,
                xml_path=xml_path,
            ):
                print(
                    "[WATCH AVAILABLE ERROR] "
                    "Date refresh failed."
                )
                return

            if WATCH_MODE == "burst":
                burst_cycles += 1

            # First, perform a very fast
            # visual check through scrcpy.
            visual_state = (
                detect_available_visual()
            )

            # In combat mode, do not trust a visual "empty" result.
            # Real Available cards have previously caused false negatives,
            # so force an XML recheck.
            if visual_state == "empty":
                print(
                    "[WATCH COMBAT XML] "
                    "Visual check reported empty → verifying with XML."
                )
                visual_state = "invalid"

            # In PASSIVE mode after a server refresh,
            # do not sleep blindly. While waiting for the next refresh,
            # monitor scrcpy locally.
            #
            # This does not create additional DoorDash requests.
            if (
                WATCH_MODE == "passive"
                and visual_state == "empty"
            ):
                print(
                    "[WATCH PASSIVE] "
                    f"Monitoring the screen locally for "
                    f"{PASSIVE_INTERVAL_SECONDS:.0f} seconds."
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
                            f"Detected: {visual_state}"
                        )
                        break

            # Abnormal screen state:
            # loading, server error, or frozen Schedule.
            # Stop refreshing immediately
            # to avoid aggravating a potential rate limit.
            if visual_state == "abnormal":
                print()
                print(
                    "[WATCH ABNORMAL] "
                    "Abnormal Schedule screen state "
                    "detected."
                )
                print(
                    "[WATCH ABNORMAL] "
                    "Refreshing temporarily paused."
                )

                # Use XML to verify whether DoorDash
                # displayed Something went wrong / Retry.
                retry_xml = dump_ui()

                retry_state = get_state_from_xml(
                    retry_xml
                )

                print(
                    "[WATCH RETRY] "
                    f"State: {retry_state}"
                )

                if (
                    retry_state
                    != STATE_SCHEDULE_RETRY_MODAL
                ):
                    print(
                        "[WATCH RETRY] "
                        "Retry modal not confirmed. "
                        "Stopping watcher."
                    )
                    return

                print(
                    "[WATCH RETRY] "
                    f"Cooldown: "
                    f"{RETRY_COOLDOWN_SECONDS:.0f} seconds."
                )

                # During cooldown, leave Schedule untouched
                # and do not switch dates.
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
                        "Retry button not found."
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
                    "Retry tapped."
                )

                # Give DoorDash time to complete
                # another Schedule request.
                time.sleep(2.0)

                recovery_xml = dump_ui()

                recovery_state = (
                    get_state_from_xml(
                        recovery_xml
                    )
                )

                print(
                    "[WATCH RETRY] "
                    f"After Retry: "
                    f"{recovery_state}"
                )

                if recovery_state in (
                    STATE_SCHEDULE_AVAILABLE_SLOTS,
                    STATE_SCHEDULE_AVAILABLE_EMPTY,
                ):
                    print(
                        "[WATCH RETRY OK] "
                        "Schedule recovered."
                    )

                    # After recovery, verify again
                    # that the target date is selected.
                    if not select_schedule_date(
                        target_date
                    ):
                        print(
                            "[WATCH RETRY ERROR] "
                            "Failed to restore "
                            "target date."
                        )
                        return

                    # Create a fresh calendar map
                    # for the next refresh.
                    xml_path = dump_ui()

                    print(
                        "[WATCH RETRY OK] "
                        "Watcher will continue running."
                    )

                    continue

                if (
                    recovery_state
                    == STATE_SCHEDULE_RETRY_MODAL
                ):
                    print(
                        "[WATCH RETRY BLOCKED] "
                        "Error persists after cooldown."
                    )
                    print(
                        "[WATCH RETRY BLOCKED] "
                        "Watcher stopped."
                    )
                    return

                print(
                    "[WATCH RETRY ERROR] "
                    "Unexpected state after Retry: "
                    f"{recovery_state}"
                )
                return
            # If no cards are present, skip
            # the expensive dump_ui() call.
            if visual_state == "empty":
                cycle_elapsed = (
                    time.perf_counter()
                    - cycle_started
                )

                print(
                    "[WATCH CYCLE FAST] "
                    f"Refresh + passive watch: "
                    f"{cycle_elapsed:.3f} seconds."
                )

                if (
                    WATCH_MODE != "passive"
                    and POLL_INTERVAL > 0
                ):
                    time.sleep(
                        POLL_INTERVAL
                    )

                continue

            # If cards are visible or the visual frame cannot be trusted,
            # perform a normal XML scan.
            if visual_state == "invalid":
                print(
                    "[WATCH VISUAL] "
                    "Frame is unreliable. "
                    "Using XML fallback."
                )

            xml_path = dump_ui()

            cycle_elapsed = (
                time.perf_counter()
                - cycle_started
            )

            print(
                "[WATCH CYCLE XML] "
                f"Refresh + visual + XML: "
                f"{cycle_elapsed:.3f} seconds."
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
                        f"Suitable shifts found: "
                        f"{len(priority_slots)}"
                    )
                    print(
                        "[WATCH AVAILABLE HIT] "
                        f"Scan: {cycle_elapsed:.3f} seconds."
                    )

                    # Pass the already fresh list.
                    # book_all_work_slots does not perform
                    # a repeated first dump_ui().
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

                    # In dry-run mode, stop after the first check
                    # to avoid automatically opening anything extra.
                    if not PERFORM_CLICK:
                        print(
                            "[WATCH AVAILABLE] "
                            "Dry-run complete."
                        )
                        return

                    # In combat mode, continue watching
                    # after processing the current shifts.
                    if result:
                        print(
                            "[WATCH AVAILABLE] "
                            "Live cycle complete. "
                            "Continuing monitoring."
                        )
                    else:
                        print(
                            "[WATCH AVAILABLE] "
                            "Booking incomplete. "
                            "Continuing monitoring."
                        )

                    continue

            elif state == STATE_SCHEDULE_AVAILABLE_EMPTY:
                pass

            else:
                print(
                    "[WATCH AVAILABLE] "
                    f"Screen changed: {state}"
                )

            time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        print()
        print(
            "[WATCH AVAILABLE STOPPED] "
            "Monitoring stopped."
        )


if __name__ == "__main__":
    main()