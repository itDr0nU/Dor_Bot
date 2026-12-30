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
    Converts a datetime value into the time format
    accepted by the DoorDash time picker.

    Examples:
    00:00 -> 12:00 AM
    12:00 -> 12:00 PM
    15:30 -> 3:30 PM
    """

    text = value.strftime("%I:%M %p")

    # Remove the leading zero:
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
    Runs the complete booking flow for an available
    shift from Schedule -> Available.

    Sequence:
    1. Verify that available shifts are visible.
    2. Open the selected shift.
    3. Configure Start Time and End Time.
    4. Verify the form.
    5. Press Save Dash when perform_click=True.
    6. Verify that the shift appears successfully in Scheduled.

    By default, perform_click=False:
    no real booking is performed.
    """

    print(
        "[BOOKING FLOW] "
        "Starting the full booking flow."
    )

    state = get_current_state()

    if state != STATE_SCHEDULE_AVAILABLE_SLOTS:
        print(
            "[BOOKING FLOW BLOCKED] "
            f"Expected state "
            f"{STATE_SCHEDULE_AVAILABLE_SLOTS}, "
            f"received: {state}"
        )
        return False

    slot = open_available_slot(
        slot_number=slot_number
    )

    if slot is None:
        print(
            "[BOOKING FLOW ERROR] "
            "Failed to open an available shift."
        )
        return False

    print(
        "[BOOKING FLOW] "
        f"Opened shift: {slot['text']}"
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
            "Booking flow did not complete."
        )
        return False

    if perform_click:
        print(
            "[BOOKING FLOW OK] "
            "Shift booked successfully."
        )
    else:
        print(
            "[BOOKING FLOW READY] "
            "Full dry-run completed successfully. "
            "Save Dash was not pressed."
        )

    return True


def book_best_available_slot(
    target_date,
    preferred_start_time="12:00 PM",
    preferred_end_time="12:00 AM",
    perform_click=False,
):
    """
    Automatically selects the best available shift
    for the specified day and books the appropriate
    portion of the desired work window.

    By default, perform_click=False,
    so Save Dash is not actually pressed.
    """

    print(
        "[AUTO BOOK] "
        f"Searching for the best shift on {target_date}."
    )

    state = get_current_state()

    if state != STATE_SCHEDULE_AVAILABLE_SLOTS:
        print(
            "[AUTO BOOK BLOCKED] "
            f"Expected state "
            f"{STATE_SCHEDULE_AVAILABLE_SLOTS}, "
            f"received: {state}"
        )
        return False

    # Get the current availability list.
    xml_path = dump_ui()

    slots = extract_available_slots(
        xml_path,
        target_date,
    )

    if not slots:
        print(
            "[AUTO BOOK] "
            "No available shifts found."
        )
        return False

    # Select the shift with the best overlap
    # with the desired work window.
    best = choose_best_slot(
        slots,
        target_date,
        preferred_start_time,
        preferred_end_time,
    )

    if best is None:
        print(
            "[AUTO BOOK] "
            "No suitable shift found."
        )
        return False

    booking_start = best["booking_start"]
    booking_end = best["booking_end"]

    print(
        "[AUTO BOOK] Selected interval: "
        f"{booking_start} -> {booking_end}"
    )

    # Open exactly the shift
    # that was just selected.
    if not open_slot(best["slot"]):
        print(
            "[AUTO BOOK ERROR] "
            "Failed to open the selected shift."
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
        "[AUTO BOOK] Sending to the form:"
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
            "Booking did not complete."
        )
        return False

    if perform_click:
        print(
            "[AUTO BOOK OK] "
            "Shift booked successfully."
        )
    else:
        print(
            "[AUTO BOOK READY] "
            "Full automatic dry-run completed. "
            "Save Dash was not pressed."
        )

    return True


def return_to_available(
    max_attempts=5,
):
    """
    Returns to the Schedule -> Available tab.

    After tapping, it verifies that the
    Available screen was reached.

    Two states are valid:
    - available shifts exist;
    - the Available list is empty.
    """

    button = find_clickable_by_text(
        "Available"
    )

    if button is None:
        print(
            "[RETURN AVAILABLE ERROR] "
            "The Available tab was not found."
        )
        return False

    print(
        "[RETURN AVAILABLE] "
        f"Found tab: {button['bounds']}"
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
            f"[RETURN AVAILABLE] Check "
            f"{attempt}/{max_attempts}: {state}"
        )

        if state in (
            STATE_SCHEDULE_AVAILABLE_SLOTS,
            STATE_SCHEDULE_AVAILABLE_EMPTY,
        ):
            print(
                "[RETURN AVAILABLE OK] "
                "The Available tab is open."
            )
            return True

    print(
        "[RETURN AVAILABLE ERROR] "
        "Could not confirm Available."
    )

    return False


def ensure_available_screen(
    max_attempts=5,
):
    """
    Attempts to return Dor_Bot to Schedule -> Available
    from screens that can appear during booking.
    """

    state = get_current_state()

    if state in (
        STATE_SCHEDULE_AVAILABLE_SLOTS,
        STATE_SCHEDULE_AVAILABLE_EMPTY,
    ):
        return True

    # If DoorDash showed the following message after Save Dash,
    # close the "Something went wrong" modal with Got it.
    #
    if state == STATE_SCHEDULE_ERROR_MODAL:
        print(
            "[ENSURE AVAILABLE] "
            "Detected error Something went wrong."
        )

        got_it_button = find_clickable_by_text(
            "Got it"
        )

        if got_it_button is None:
            print(
                "[ENSURE AVAILABLE ERROR] "
                "The Got it button was not found."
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
            "Got it was tapped."
        )

        time.sleep(0.2)

        # After closing the modal, we usually return
        # to the shift form.
        # Refresh the state and allow the logic below
        # to return us from Back -> Available.
        state = get_current_state()

        print(
            "[ENSURE AVAILABLE] "
            f"After Got it: {state}"
        )

        # Sometimes DoorDash returns directly
        # to Available.
        if state in (
            STATE_SCHEDULE_AVAILABLE_SLOTS,
            STATE_SCHEDULE_AVAILABLE_EMPTY,
        ):
            print(
                "[ENSURE AVAILABLE OK] "
                "After the error, Available is already open."
            )
            return True

    # After a successful Save Dash,
    # DoorDash takes us to Scheduled.
    if state == STATE_SCHEDULE_SCHEDULED_SLOTS:
        return return_to_available(
            max_attempts=max_attempts
        )

    # If a competitor already claimed the shift
    # and we remain inside the form,
    # return using the system Back button.
    if state == STATE_SCHEDULE_SLOT_DETAILS:
        print(
            "[ENSURE AVAILABLE] "
            "Returning from the shift form."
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
                f"[ENSURE AVAILABLE] Check "
                f"{attempt}/{max_attempts}: {state}"
            )

            if state in (
                STATE_SCHEDULE_AVAILABLE_SLOTS,
                STATE_SCHEDULE_AVAILABLE_EMPTY,
            ):
                print(
                    "[ENSURE AVAILABLE OK] "
                    "The Available screen was restored."
                )
                return True

    print(
        "[ENSURE AVAILABLE ERROR] "
        f"Could not restore Available. "
        f"State: {state}"
    )

    return False


def book_priority_work_slot_as_is(
    target_date,
    perform_click=False,
    occupied_slots=None,
):
    """
    Finds the highest-priority available shift using
    get_priority_work_slots() and attempts to book it.

    The exact shift date and interval are verified before saving.
    Start Time and End Time are not changed.
    """

    if occupied_slots is None:
        occupied_slots = []


    print(
        "[FAST BOOK] "
        f"Searching for a shift on {target_date}."
    )

    state = get_current_state()

    if state != STATE_SCHEDULE_AVAILABLE_SLOTS:
        print(
            "[FAST BOOK BLOCKED] "
            f"Invalid state: {state}"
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
            "No suitable shifts."
        )
        return False

    # The list is already sorted:
    # the highest-priority shift is first.
    slot = priority_slots[0]

    hours = (
        slot["duration_seconds"] / 3600
    )

    print(
        "[FAST BOOK] Using the first: "
        f"{slot['text']} "
        f"({hours:.1f} hr.)"
    )

    if not open_slot(slot):
        print(
            "[FAST BOOK ERROR] "
            "Failed to open the shift."
        )
        return False

    # Verify the exact interval before Save Dash.
    if not verify_slot_details_xml(slot):
        print(
            "[FAST BOOK BLOCKED] "
            "The shift date or time does not match."
        )
        return False

    if not save_current_slot_as_is(
        perform_click=perform_click
    ):
        print(
            "[FAST BOOK ERROR] "
            "Shift saving did not complete."
        )
        return False

    if perform_click:
        print(
            "[FAST BOOK OK] "
            "Shift booked."
        )
    else:
        print(
            "[FAST BOOK READY] "
            "Dry-run completed. "
            "The shift was not booked."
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
    Books all suitable shifts for target_date.

    Rules:
    - the work period is selected with work_period
      (DAY, NIGHT, or ANY TIME);
    - shifts are not edited;
    - the highest-priority shift is attempted first;
    - a new scan is performed after every attempt;
    - for equal durations, the earlier shift has priority.

    perform_click=False:
    safe dry-run for the first shift only.

    perform_click=True:
    real sequential booking.
    """
    if occupied_slots is None:
        occupied_slots = []
    print(
        "[BOOK ALL] "
        f"Starting for {target_date}."
    )

    booked_count = 0
    failed_slots = []

    for cycle in range(1, max_cycles + 1):
        print(
            f"[BOOK ALL] Cycle {cycle}/{max_cycles}"
        )

        # On the first cycle, the watcher may provide
        # a fresh, already prepared list of shifts.
        #
        # In that case, an additional dump_ui() is not needed.
        if initial_slots is not None:
            print(
                "[BOOK ALL FAST START] "
                "Using a fresh scan already prepared by the watcher."
            )

            slots = initial_slots

            # initial_slots can be used only once.
            # If another cycle is needed,
            # it must perform a fresh scan.
            initial_slots = None

        else:
            # Standard autonomous mode:
            # obtain fresh XML independently.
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
                    f"Available needs to be restored. "
                    f"Current state: {state}"
                )

                if not ensure_available_screen():
                    print(
                        "[BOOK ALL ERROR] "
                        "Could not open Available."
                    )
                    return False

                xml_path = dump_ui()

                state = get_state_from_xml(
                    xml_path
                )

            if state == STATE_SCHEDULE_AVAILABLE_EMPTY:
                print(
                    "[BOOK ALL DONE] "
                    "Available is empty."
                )
                print(
                    f"[BOOK ALL] Booked: "
                    f"{booked_count}"
                )
                return True

            if state != STATE_SCHEDULE_AVAILABLE_SLOTS:
                print(
                    "[BOOK ALL ERROR] "
                    f"Unexpected state: {state}"
                )
                return False

            # Use the same XML for the shift list.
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

        # Do not retry shifts that already received Something went wrong
        # during the current visit to this date.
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
                        f"Skipping after previous error: "
                        f"{candidate['text']}"
                    )
                    continue

                filtered_priority_slots.append(
                    candidate
                )

            priority_slots = (
                filtered_priority_slots
            )

        # Availability exists, but no suitable shifts
        # remain in the selected work period.
        if not priority_slots:
            print(
                "[BOOK ALL DONE] "
                "No more suitable shifts remain."
            )
            print(
                f"[BOOK ALL] Booked: "
                f"{booked_count}"
            )
            return True

        # The highest-priority suitable shift
        # is always first.
        slot = priority_slots[0]

        hours = (
            slot["duration_seconds"] / 3600
        )

        print(
            "[BOOK ALL] Next target: "
            f"{slot['text']} "
            f"({hours:.1f} hr.)"
        )

        # A competitor may have claimed this shift
        # between the scan and the tap.
        if not open_slot(
            slot,
            verify_open=not perform_click,
        ):
            print(
                "[BOOK ALL RETRY] "
                "The shift disappeared before it could be opened. "
                "Performing a new scan."
            )

            time.sleep(0.2)
            continue

        # First, try to detect Save Dash
        # with the visual detector through scrcpy.
        #
        # In the normal case, a second dump_ui()
        # is no longer needed.
        visual_save = wait_for_save_dash_visual()
        # Additional visual verification of the form.
        # Currently used only for Dry-run.
        if not perform_click:
            if not is_slot_details_visual():
                print(
                    "[BOOK ALL VISUAL BLOCKED] "
                    "The Slot Details form was not confirmed."
                )

                if not ensure_available_screen():
                    print(
                        "[BOOK ALL VISUAL ERROR] "
                        "Could not return to Available."
                    )

                return False
        # Verify the shift date and time in Dry-run.
        # Do not press Save Dash.
        if not perform_click:
            if not verify_slot_details_xml(slot):
                print(
                    "[BOOK ALL VERIFY BLOCKED] "
                    "The date or time does not match "
                    "the selected shift."
                )

                if not ensure_available_screen():
                    print(
                        "[BOOK ALL VERIFY ERROR] "
                        "Could not return to Available."
                    )

                return False
        # -------------------------------------------------
        # DRY-RUN
        # -------------------------------------------------
        if not perform_click:

            if visual_save is not None:
                print(
                    "[BOOK ALL VISUAL READY] "
                    "Save Dash was detected visually. "
                    "Dry-run: the button was NOT pressed."
                )

            else:
                print(
                    "[BOOK ALL VISUAL FALLBACK] "
                    "The visual detector did not find Save Dash. "
                    "Falling back to XML verification."
                )

                if not save_current_slot_as_is(
                    perform_click=False
                ):
                    print(
                        "[BOOK ALL ERROR] "
                        "Dry-run failed."
                    )
                    return False

            print(
                "[BOOK ALL READY] "
                "Dry-run for the first-priority "
                "shift succeeded."
            )

            # Return to Available.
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
                    "Could not return to Available."
                )
                return False

            return True

        # -------------------------------------------------
        # PRODUCTION MODE
        # -------------------------------------------------


        # Fast-booking protection:
        # verify the form before pressing Save Dash.

        if not is_slot_details_visual():
            print(
                "[BOOK ALL VISUAL WARNING] "
                "The form was not visually confirmed. "
                "Checking the date and time through XML."
            )

        # Mandatory interval verification
        # before pressing Save Dash for real.
        if not verify_slot_details_xml(slot):
            print(
                "[BOOK ALL TIME BLOCKED] "
                "The date or time does not match "
                "the selected shift."
            )

            if not ensure_available_screen():
                print(
                    "[BOOK ALL TIME ERROR] "
                    "Could not return to Available."
                )

            return False

        # Verify Save Dash again after the XML check.
        # Do not trust the previous visual result.
        if visual_save is not None:
            fresh_save = wait_for_save_dash_visual(
                timeout=0.5
            )

            if fresh_save is None:
                print(
                    "[BOOK ALL STALE SAVE] "
                    "Save Dash is no longer detected."
                )

                if not ensure_available_screen():
                    print(
                        "[BOOK ALL STALE SAVE ERROR] "
                        "Could not return to Available."
                    )

                return False

            visual_save = fresh_save

        if visual_save is not None:

            print(
                "[BOOK ALL VISUAL] "
                "Save Dash was detected visually. "
                "Pressing it directly."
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
                "Save Dash was pressed."
            )

            # Verify that the shift actually
            # appeared in Scheduled.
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
                        "DoorDash showed Something went wrong."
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
                            "Got it was tapped."
                        )
                    else:
                        print(
                            "[BOOK ALL SAVE ERROR] "
                            "The Got it button was not found."
                        )

                    break

            if save_error_modal:
                # This specific shift failed at Save Dash.
                # Do not retry it during the current
                # visit to this date.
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
                    f"Temporarily excluding shift: "
                    f"{slot['text']}"
                )
                # After Got it, the Available list on screen
                # may be stale. The current shifts
                # must not be reused.
                time.sleep(0.1)

                if not ensure_available_screen():
                    print(
                        "[BOOK ALL SAVE ERROR] "
                        "Could not return to Available."
                    )
                    return False

                print(
                    "[BOOK ALL SAVE ERROR] "
                    "Got it handled. "
                    "Forcing a date refresh."
                )

                if not refresh_schedule_date(
                    target_date
                ):
                    print(
                        "[BOOK ALL SAVE ERROR] "
                        "Could not refresh Available."
                    )
                    return False

                print(
                    "[BOOK ALL SAVE ERROR] "
                    "Screen refreshed. "
                    "Old shifts discarded."
                )

                # The next cycle will perform a new dump_ui(),
                # so the old slots list is no longer
                # used.
                continue

            # If the booking is not confirmed
            # after every check,
            # it is not considered successful.
            if not save_confirmed:
                print(
                    "[BOOK ALL SAVE UNCONFIRMED] "
                    "Save Dash was pressed, "
                    "but the booking was not confirmed."
                )

                print(
                    "[BOOK ALL SAVE UNCONFIRMED] "
                    "The shift was not added to "
                    "occupied_slots."
                )

                # Return the interface to Available
                # and start a new search cycle.
                ensure_available_screen()

                time.sleep(0.2)
                continue

        else:
            # The visual detector did not work.
            # Use the previous XML-based fallback.
            print(
                "[BOOK ALL VISUAL FALLBACK] "
                "Save Dash was not detected visually. "
                "Using the XML fallback."
            )

            if not save_current_slot_as_is(
                perform_click=True
            ):
                print(
                    "[BOOK ALL RETRY] "
                    "Could not save the shift. "
                    "Rescanning Available."
                )

                ensure_available_screen()
                time.sleep(0.2)
                continue

        # Confirm the exact interval in Scheduled.
        # This runs AFTER Save Dash.

        if not select_schedule_date(target_date):
            print(
                "[BOOK ALL CONFIRM ERROR] "
                "Could not select the date in Scheduled."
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
                "The exact shift was not found in Scheduled. "
                "Stopping booking."
            )
            return False

        print(
            "[BOOK ALL CONFIRMED] "
            f"{slot['start']} -> {slot['end']}"
        )

        booked_count += 1

        # The shift was booked successfully.
        # Immediately add it to the occupied interval cache
        # so subsequent cycles do not attempt overlapping
        # Available shifts.

        occupied_slots.append(
            {
                "text": slot["text"],
                "start": slot["start"],
                "end": slot["end"],
            }
        )

        print(
            "[BOOK ALL OCCUPIED] "
            f"Added occupied interval: "
            f"{slot['start']} -> {slot['end']}"
        )
        print(
            "[BOOK ALL OK] "
            f"Shift #{booked_count} booked."
        )

        from telegram_notify import notify_telegram

        notify_telegram(
            f"✅ Dor_Bot — Shift #{booked_count} booked!\n"
            f"📅 Date: {target_date}\n"
            f"🕒 Time: {slot['start']} → {slot['end']}\n"
            "✅ Confirmed in Scheduled"
        )

        # After Save Dash, we are in Scheduled.
        # Return to Available.
        if not ensure_available_screen():
            print(
                "[BOOK ALL ERROR] "
                "Shift booked, "
                "but could not return to Available."
            )
            return False

        # After a successful Save Dash, DoorDash may
        # reset the selected date. Before the next cycle,
        # select target_date again.
        print(
            "[BOOK ALL DATE] "
            f"Selecting date {target_date} again."
        )

        if not select_schedule_date(
            target_date
        ):
            print(
                "[BOOK ALL DATE ERROR] "
                "Could not select the "
                "target date again."
            )
            return False

        print(
            "[BOOK ALL DATE OK] "
            "The target date was selected again."
        )

        # A very short pause,
        # followed by a NEW scan of the remaining shifts.
        time.sleep(0.2)

    if booked_count > 0:
        print(f"[BOOK ALL DONE] Booked: {booked_count}")
        return True

    print(
        "[BOOK ALL ERROR] "
        f"Reached the limit of {max_cycles} cycles."
    )

    print(
        f"[BOOK ALL] Booked: "
        f"{booked_count}"
    )

    return False


if __name__ == "__main__":
    print(
        "booking_flow.py is ready. "
        "Use book_available_slot(...)"
    )