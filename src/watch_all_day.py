import time
import re
import xml.etree.ElementTree as ET
import mss
from datetime import date, timedelta
from date_verify import verify_selected_date_visual
from telegram_notify import notify_telegram
from pathlib import Path
from datetime import datetime
from mss.tools import to_png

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
from visual_ui import (
    capture_available_frame,
    compare_available_frames,
    get_available_capture_area,
    get_phone_size,
    wait_for_available_stable_frame,
    get_dark_ratio,
    AVAILABLE_ABNORMAL_THRESHOLD,

)
from schedule_slots import (
    bounds_center,
    extract_available_slots,
    extract_scheduled_slots,
    find_schedule_day,
    get_priority_work_slots,
    refresh_schedule_date,
    select_schedule_date,
)

from schedule_time_picker import (
    find_clickable_by_text,
    run_adb,
)

from scrcpy_window import (
    click_scrcpy_android_point,
)

ALL_DAY_OFFSETS = (3,)  # Set through the launch menu.
AVAILABLE_DIFF_THRESHOLD = 0.06
ALL_DAY_0_XML_FALLBACK_AFTER_SKIPS = 10

TEST_MODE = True  # Set through the launch menu.
TEST_MAX_ROUNDS = 15
ALL_DAY_DATE_INTERVAL_SECONDS = 0.0
ALL_DAY_ROUND_INTERVAL_SECONDS = 5.0
WORK_PERIOD = "DAY"
PERFORM_CLICK = False  # Booking is disabled by default.
MAX_BOOKING_CYCLES = 20
RETRY_COOLDOWN_SECONDS = 120.0


def choose_run_settings():
    """Interactive configuration for a single run without editing the .py file."""
    global ALL_DAY_OFFSETS, PERFORM_CLICK, TEST_MODE, WORK_PERIOD

    def ask(question, choices, default):
        while True:
            answer = input(question).strip()
            if not answer:
                return default
            if answer in choices:
                return answer
            print("[MENU] Enter a number from the available options.")

    print("  DOR_BOT — MODE SELECTION")
    print("========================================")
    print("1 — TODAY: today")
    print("2 — FAST DROP: in 3 days")
    print("3 — MULTI DAY: today, tomorrow, day after tomorrow")
    mode = ask("Mode [1]: ", {"1", "2", "3"}, "1")

    print("\n1 — Monitor (no booking)")
    print("2 — Book suitable shifts")
    booking = ask("Action [1]: ", {"1", "2"}, "1")
    
    print("\nWORK SCHEDULE")
    print("1 — DAY: 12 PM – 12 AM")
    print("2 — NIGHT: 12 AM – 12 PM")
    print("3 — ANY TIME: all shifts")

    period = ask("Working hours [1]: ", {"1", "2", "3"}, "1")
    WORK_PERIOD = {
        "1": "DAY",
        "2": "NIGHT",
        "3": "ANY TIME",
    }[period]

    print("\n1 — Test: 15 full passes")
    print("2 — Continuous, until Ctrl+C")
    duration = ask("Duration [1]: ", {"1", "2"}, "1")

    if booking == "2":
        confirm = input(
            "\nWARNING: REAL booking is enabled. "
            "Enter BOOK to confirm: "
        ).strip()
        if confirm != "BOOK":
            print("[MENU] Booking not confirmed. Launch cancelled.")
            return False

    ALL_DAY_OFFSETS = {
        "1": (0,),
        "2": (3,),
        "3": (0, 1, 2),
    }[mode]
    PERFORM_CLICK = booking == "2"
    TEST_MODE = duration == "1"

    mode_names = {"1": "TODAY", "2": "FAST DROP +3", "3": "MULTI DAY 0–2"}
    print("\n[CONFIG] Mode:", mode_names[mode])
    print("[CONFIG] Booking:", "ON" if PERFORM_CLICK else "OFF")
    print("[CONFIG] Working hours:", WORK_PERIOD)    
    print("[CONFIG] Duration:",
          f"{TEST_MAX_ROUNDS} passes" if TEST_MODE else "continuous")
    print(f"[CONFIG] Pause between passes: {ALL_DAY_ROUND_INTERVAL_SECONDS:g} sec.")
    print()
    return True


def single_date_refresh_neighbor(target_date):
    """Select an adjacent date to refresh Schedule."""
    if target_date == date.today():
        return target_date + timedelta(days=1)
    return target_date - timedelta(days=1)


def main():
    """
    Quickly watches for suitable shifts.

    IMPORTANT:
    this watcher does not currently refresh DoorDash itself.
    It monitors changes to an already open Available screen.
    The refresh mechanism may be added separately after testing.
    """

    target_dates = [
        date.today() + timedelta(days=offset)
        for offset in ALL_DAY_OFFSETS
    ]

    # Temporarily retain target_date
    # while migrating the legacy logic
    # from a single date to multiple dates.
    target_date = target_dates[-1]

    print(
        "[ALL DAY] "
        "Observed dates: "
        + ", ".join(
            target.isoformat()
            for target in target_dates
        )
    )

    # Do not select a specific date here for ALL_DAY.
    # Dates are checked sequentially
    # within the main loop.
    print(
        "[ALL DAY] "
        f"Total dates to check: {len(target_dates)}"
    )

    # -------------------------------------------------
    # Read already booked Scheduled shifts once.
    # This runs only at watcher startup,
    # so the hot loop is not slowed down.
    # -------------------------------------------------

    scheduled_button = find_clickable_by_text(
        "Scheduled"
    )

    # If launched from the main Dash screen,
    # open Schedule using the calendar button.
    if scheduled_button is None:
        root = ET.parse(dump_ui()).getroot()

        dash_screen = any(
            node.get("resource-id") == "offline_screen"
            for node in root.iter()
        )

        if dash_screen:
            dash_button = next(
                (
                    node for node in root.iter()
                    if node.get("resource-id") == "offline_view_primary_action"
                    and node.get("clickable") == "true"
                    and node.get("enabled") == "true"
                ),
                None,
            )

            primary_label = ""
            if dash_button is not None:
                primary_label = " ".join(
                    (node.get("text") or "").strip()
                    for node in dash_button.iter()
                    if (node.get("text") or "").strip()
                ).strip().lower()

            if primary_label in ("dash", "dash now"):
                print("[DASH NOW DETECTED] Dash button is available.")
                notify_telegram(
                    "🚨 Dor_Bot: DASH NOW!\n"
                    "📍 Staten Island\n"
                    "✅ Dash button is available.\n"
                    "🔒 Automatic shift booking is disabled."
                )

            if primary_label == "schedule":
                calendar_button = dash_button
                print("[STARTUP SCHEDULE] Main Schedule button found.")
            else:
                calendar_button = next(
                    (
                        node for node in root.iter()
                        if node.get("resource-id") == "offline_view_secondary_action"
                        and node.get("clickable") == "true"
                        and node.get("enabled") == "true"
                    ),
                    None,
                )

            if calendar_button is not None:
                coords = re.findall(
                    r"\d+",
                    calendar_button.get("bounds", "")
                )

                if len(coords) == 4:
                    x1, y1, x2, y2 = map(int, coords)
                    x = (x1 + x2) // 2
                    y = (y1 + y2) // 2

                    print("[STARTUP DASH] Opening Schedule.")
                    run_adb(
                        "shell", "input", "tap",
                        str(x), str(y)
                    )

                    for attempt in range(3):
                        time.sleep(1)
                        scheduled_button = find_clickable_by_text(
                            "Scheduled"
                        )
                        if scheduled_button is not None:
                            print("[STARTUP DASH OK] Schedule opened.")
                            break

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

    # Wait until Scheduled is fully open
    # and the calendar is ready for date selection.
    scheduled_ready = False

    for attempt in range(1, 6):
        print(
            "[ALL DAY SCHEDULED READY] "
            f"Check {attempt}/5."
        )

        if select_schedule_date(
            target_dates[0]
        ):
            scheduled_ready = True
            break

        time.sleep(0.5)

    if not scheduled_ready:
        print(
            "[ALL DAY ERROR] "
            "Scheduled did not open correctly."
        )
        return

    # Remember already booked shifts separately for each date.
    occupied_slots_by_date = {}

    for scheduled_date in target_dates:
        print(
            "[ALL DAY OCCUPIED] "
            f"Checking Scheduled: {scheduled_date}"
        )

        if not select_schedule_date(
            scheduled_date
        ):
            print(
                "[ALL DAY OCCUPIED ERROR] "
                f"Failed to read Scheduled "
                f"for {scheduled_date}."
            )

            print(
                "[ALL DAY ERROR] "
                "Monitoring stopped to avoid treating "
                "an unread date as empty."
            )
            return

        time.sleep(0.2)

        scheduled_xml = dump_ui()

        scheduled_state = get_state_from_xml(
            scheduled_xml
        )

        if (
            scheduled_state
            == STATE_SCHEDULE_SCHEDULED_SLOTS
        ):
            occupied_slots_by_date[
                scheduled_date
            ] = extract_scheduled_slots(
                scheduled_xml,
                scheduled_date,
            )
        else:
            occupied_slots_by_date[
                scheduled_date
            ] = []

        print(
            "[ALL DAY OCCUPIED] "
            f"{scheduled_date}: "
            f"{len(occupied_slots_by_date[scheduled_date])} "
            "occupied intervals."
        )

    # Temporarily retain the legacy variable
    # until the main loop is migrated.
    occupied_slots = (
        occupied_slots_by_date[
            target_date
        ]
    )
    # Return to Available
    # before starting the fast watcher.

    print(
        "[ALL DAY START] "
        f"Returning to date {target_dates[0]}."
    )

    if not select_schedule_date(
        target_dates[0]
    ):
        print(
            "[ALL DAY ERROR] "
            "Failed to restore the first date."
        )
        return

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
            "LIVE mode: Save Dash will be clicked."
        )
    else:
        print(
            "[WATCH AVAILABLE MODE] "
            "Dry run: Save Dash will NOT be clicked."
        )
    print()

    # ALL_DAY rotates through dates.
    # Dark ratio and burst mode are not used here.
    date_index = 0

    # -------------------------------------------------
    # FAST ALL_DAY
    # Obtain coordinates for all dates once.
    # The hot loop no longer needs dump_ui() to select dates.
    # -------------------------------------------------

    fast_map_xml = dump_ui()

    fast_date_coords = {}

    for fast_date in target_dates:
        fast_day = find_schedule_day(
            fast_map_xml,
            fast_date,
        )

        if fast_day is None:
            print(
                "[FAST INIT ERROR] "
                f"Date not found: {fast_date}."
            )
            return

        fast_date_coords[fast_date] = (
            bounds_center(
                fast_day["bounds"]
            )
        )

        print(
            "[FAST INIT] "
            f"{fast_date}: "
            f"{fast_date_coords[fast_date]}"
        )

    fast_capture_area = (
        get_available_capture_area()
    )

    # For single-date monitoring, use an adjacent date to refresh:
    # ALL DAY 0: tomorrow (yesterday is unavailable).
    # FAST DROP +3: the previous day.
    refresh_date = None
    if len(target_dates) == 1:
        refresh_date = single_date_refresh_neighbor(target_dates[0])
        refresh_day = find_schedule_day(
            fast_map_xml,
            refresh_date,
        )

        if refresh_day is None:
            print("[FAST INIT ERROR] Refresh date not found.")
            return

        fast_date_coords[refresh_date] = bounds_center(
            refresh_day["bounds"]
        )

    fast_phone_width, fast_phone_height = (
        get_phone_size()
    )

    if fast_capture_area is None:
        print(
            "[FAST INIT ERROR] "
            "Failed to determine the Available area."
        )
        return

    # Keep a single MSS instance open.
    fast_sct = mss.MSS()

    # Maintain a separate reference frame for each date.
    # Keep one last frame for each date.
    fast_reference_frames = {}
    xml_skips_since_scan = 0

    # Startup has already returned the calendar
    # to the first target date.
    current_fast_date = target_dates[0]

    print(
        "[FAST INIT OK] "
        "Fast ALL_DAY is ready."
    )

    rounds_started = 0

    try:
        while True:

            if date_index == 0:
                if (
                    TEST_MODE
                    and rounds_started >= TEST_MAX_ROUNDS
                ):
                    print()
                    print(
                        "[TEST COMPLETED] "
                        f"Successfully completed "
                        f"{rounds_started} full passes."
                    )
                    return

                rounds_started += 1

                if TEST_MODE:
                    print(
                        "[TEST ROUND] "
                        f"Starting pass "
                        f"{rounds_started}/{TEST_MAX_ROUNDS}"
                    )

            target_date = target_dates[
                date_index
            ]

            # Prepare the next date immediately
            # for the next loop pass.
            date_index = (
                date_index + 1
            ) % len(target_dates)

            occupied_slots = (
                occupied_slots_by_date[
                    target_date
                ]
            )

            print()
            print(
                "[ALL DAY DATE] "
                f"{time.strftime('%H:%M:%S')}."
                f"{(time.time_ns() // 1_000_000) % 1000:03d} "
                f"Checking {target_date}"
            )

            # Explicitly select the required date
            # before every check.
            cycle_started = (
                time.perf_counter()
            )

            # -----------------------------------------
            # FAST DATE SWITCH
            # -----------------------------------------

            # If the date is already selected, tapping it again
            # does not refresh DoorDash. Instead, switch once
            # to an adjacent date and then return.
            if current_fast_date == target_date:
                neighbor_date = (
                    refresh_date
                    if len(target_dates) == 1
                    else (
                        target_dates[1]
                        if target_date == target_dates[0]
                        else target_dates[0]
                    )
                )

                neighbor_x, neighbor_y = (
                    fast_date_coords[
                        neighbor_date
                    ]
                )

                click_ok = (
                    click_scrcpy_android_point(
                        neighbor_x,
                        neighbor_y,
                        fast_phone_width,
                        fast_phone_height,
                    )
                )

                if not click_ok:
                    run_adb(
                        "shell",
                        "input",
                        "tap",
                        str(neighbor_x),
                        str(neighbor_y),
                    )

                time.sleep(0.25)

            target_x, target_y = (
                fast_date_coords[
                    target_date
                ]
            )

            click_ok = (
                click_scrcpy_android_point(
                    target_x,
                    target_y,
                    fast_phone_width,
                    fast_phone_height,
                )
            )

            if not click_ok:
                click_ok = (
                    click_scrcpy_android_point(
                        target_x,
                        target_y,
                        fast_phone_width,
                        fast_phone_height,
                    )
                )

                if not click_ok:
                    run_adb(
                        "shell",
                        "input",
                        "tap",
                        str(target_x),
                        str(target_y),
                    )

            # -----------------------------------------
            # DATE VERIFY
            # -----------------------------------------

            date_verified = False

            for verify_attempt in range(1, 4):
                time.sleep(0.35)

                date_verified = verify_selected_date_visual(
                    target_x,
                    target_y,
                    fast_phone_width,
                    fast_phone_height,
                )

                if date_verified:
                    print(
                        "[DATE VERIFY OK] "
                        f"{target_date}: "
                        f"attempt {verify_attempt}/3"
                    )
                    break

                print(
                    "[DATE VERIFY RETRY] "
                    f"{target_date}: "
                    f"attempt {verify_attempt}/3"
                )

                if verify_attempt < 3:
                    click_ok = click_scrcpy_android_point(
                        target_x,
                        target_y,
                        fast_phone_width,
                        fast_phone_height,
                    )

                    if not click_ok:
                        run_adb(
                            "shell",
                            "input",
                            "tap",
                            str(target_x),
                            str(target_y),
                        )

            if not date_verified:
                print(
                    "[DATE VERIFY FAILED] "
                    f"{target_date}: "
                    "Date did not switch. "
                    "Stopping monitoring."
                )
                return

            current_fast_date = target_date

            # -----------------------------------------
            # FAST STABLE FRAME
            # -----------------------------------------

            current_frame = (
                wait_for_available_stable_frame(
                    sct=fast_sct,
                    capture_area=fast_capture_area,
                )
            )

            if current_frame is None:
                print(
                    "[FAST ERROR] "
                    "Failed to get frame."
                )
                return

            reference_frame = (
                fast_reference_frames.get(
                    target_date
                )
            )

            # On the first visit to each date:
            # always perform an XML scan
            # while establishing the reference frame.
            if reference_frame is None:
                should_scan_xml = True

                print(
                    "[FAST BASELINE] "
                    f"{target_date}: "
                    "first frame, XML required."
                )

            else:
                diff_ratio = (
                    compare_available_frames(
                        reference_frame,
                        current_frame,
                    )
                )

                if diff_ratio is None:
                    should_scan_xml = True

                    print(
                        "[FAST DIFF] "
                        "Frames cannot be compared. "
                        "Using XML."
                    )

                else:
                    should_scan_xml = (
                        diff_ratio
                        >= AVAILABLE_DIFF_THRESHOLD
                    )

                    print(
                        "[FAST DIFF] "
                        f"{target_date}: "
                        f"{diff_ratio:.6f} "
                        f"(threshold="
                        f"{AVAILABLE_DIFF_THRESHOLD:.3f})"
                    )

            # -----------------------------------------
            # FAST ABNORMAL CHECK
            # -----------------------------------------

            dark_ratio = get_dark_ratio(
                current_frame
            )

            visual_state = "invalid"

            if dark_ratio < AVAILABLE_ABNORMAL_THRESHOLD:
                visual_state = "abnormal"

                # Do not allow FAST SKIP XML:
                # the error state must be verified.
                should_scan_xml = True

                print(
                    "[FAST ABNORMAL] "
                    f"Dark ratio={dark_ratio:.4f}. "
                    "XML check required."
                )

            # No visual changes detected:
            # skip the expensive dump_ui() call.
            if (
                not should_scan_xml
                and xml_skips_since_scan >= ALL_DAY_0_XML_FALLBACK_AFTER_SKIPS
            ):
                should_scan_xml = True
                print(
                    "[FAST PERIODIC XML] "
                    f"{target_date}: backup XML check."
                )

            if not should_scan_xml:
                xml_skips_since_scan += 1

                cycle_elapsed = (
                    time.perf_counter()
                    - cycle_started
                )

                print(
                    "[FAST SKIP XML] "
                    f"{target_date}: "
                    f"{cycle_elapsed:.3f} sec."
                )

                if date_index == 0:
                    print(
                        "[ALL DAY ROUND] "
                        "All dates checked. "
                        f"Pause "
                        f"{ALL_DAY_ROUND_INTERVAL_SECONDS:.0f} sec."
                    )

                    time.sleep(
                        ALL_DAY_ROUND_INTERVAL_SECONDS
                    )
                else:
                    time.sleep(
                        ALL_DAY_DATE_INTERVAL_SECONDS
                    )

                continue

            print(
                "[FAST XML TRIGGER] "
                f"{target_date}: "
                "screen changed, checking XML."
            )

            # Retain the existing Retry and error-handling logic below.

            # Abnormal screen state:
            # loading, server error, or frozen Schedule.
            # Stop refreshing immediately
            # to avoid aggravating a potential rate limit.
            if visual_state == "abnormal":
                print()
                print(
                    "[WATCH ABNORMAL] "
                    "Abnormal state detected "
                    "on Schedule screen."
                )
                print(
                    "[WATCH ABNORMAL] "
                    "Refresh temporarily stopped."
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
                    f"Cooldown "
                    f"{RETRY_COOLDOWN_SECONDS:.0f} sec."
                )

                # During cooldown, leave Schedule untouched
                # and do not switch dates.
                time.sleep(
                    RETRY_COOLDOWN_SECONDS
                )

                # After cooldown, verify again
                # the actual state of the interface.
                retry_xml = dump_ui()

                retry_state = get_state_from_xml(
                    retry_xml
                )

                print(
                    "[WATCH RETRY RECHECK] "
                    f"After cooldown: {retry_state}"
                )

                # The error may have resolved on its own.
                # Do not press Retry based on stale XML.
                if (
                    retry_state
                    != STATE_SCHEDULE_RETRY_MODAL
                ):
                    print(
                        "[WATCH RETRY RECHECK] "
                        "Retry modal no longer confirmed. "
                        "Stopping watcher without click."
                    )
                    return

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
                    "Retry pressed."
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

                    # After recovery, confirm again
                    # that the target date is selected.
                    if not select_schedule_date(
                        target_date
                    ):
                        print(
                            "[WATCH RETRY ERROR] "
                            "Failed to recover "
                            "target date."
                        )
                        return

                    # Create a fresh calendar map
                    # for the next refresh.
                    xml_path = dump_ui()


                    # After recovery, previous
                    # visual reference frames are unreliable.
                    fast_reference_frames.clear()

                    print(
                        "[WATCH RETRY RESET] "
                        "FAST DIFF references cleared."
                    )

                    print(
                        "[WATCH RETRY OK] "
                        "Watcher continues."
                    )

                    continue

                if (
                    recovery_state
                    == STATE_SCHEDULE_RETRY_MODAL
                ):
                    print(
                        "[WATCH RETRY BLOCKED] "
                        "Error after cooldown "
                        "still persists."
                    )
                    print(
                        "[WATCH RETRY BLOCKED] "
                        "Watcher stopped."
                    )
                    return

                print(
                    "[WATCH RETRY ERROR] "
                    "After Retry unexpected state: "
                    f"{recovery_state}"
                )
                return

            # If shift cards are detected or the visual
            # frame is unreliable, perform
            # a standard XML scan.
            if visual_state == "invalid":
                print(
                    "[WATCH VISUAL] "
                    "Frame cannot be trusted. "
                    "Using XML fallback."
                )

            xml_path = dump_ui()
            # Diagnostic PNG for comparison with XML.
            diagnostic_dir = (
                Path(__file__).resolve().parent.parent
                / "data" / "diagnostics"
            )
            diagnostic_dir.mkdir(parents=True, exist_ok=True)

            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            image_path = diagnostic_dir / f"available_{stamp}.png"

            bgra = current_frame["bgra"]
            rgb = bytearray(current_frame["width"] * current_frame["height"] * 3)
            rgb[0::3] = bgra[2::4]
            rgb[1::3] = bgra[1::4]
            rgb[2::3] = bgra[0::4]

            to_png(
                bytes(rgb),
                (current_frame["width"], current_frame["height"]),
                output=str(image_path),
            )

            print(f"[FAST DIAGNOSTIC] {image_path.name}")

            xml_skips_since_scan = 0

            cycle_elapsed = (
                time.perf_counter()
                - cycle_started
            )

            print(
                "[WATCH CYCLE XML] "
                f"Refresh + visual + XML: "
                f"{cycle_elapsed:.3f} sec."
            )

            state = get_state_from_xml(
                xml_path
            )

            # Update the reference frame only after confirming
            # that Schedule is in a normal state.
            if state in (
                STATE_SCHEDULE_AVAILABLE_SLOTS,
                STATE_SCHEDULE_AVAILABLE_EMPTY,
            ):
                fast_reference_frames[
                    target_date
                ] = current_frame

            if state == STATE_SCHEDULE_AVAILABLE_SLOTS:
                slots = extract_available_slots(
                    xml_path,
                    target_date,
                )

                priority_slots = get_priority_work_slots(
                    slots,
                    target_date,
                    occupied_slots=occupied_slots,
                    work_period=WORK_PERIOD
                )

                if priority_slots:

                    print()
                    print(
                        "[WATCH AVAILABLE HIT] "
                        f"Found suitable shifts: "
                        f"{len(priority_slots)}"
                    )
                    print(
                        "[WATCH AVAILABLE HIT] "
                        f"Scan: {cycle_elapsed:.3f} sec."
                    )

                    # In monitor-only mode, only record
                    # the presence of suitable shifts.
                    # Do not open or book any shifts.
                    if not PERFORM_CLICK:
                        print(
                            "[WATCH MONITOR ONLY] "
                            "Shift detected. "
                            "Click and booking skipped."
                        )

                    else:
                        # Pass the freshly retrieved shift list.
                        # book_all_work_slots does not perform
                        # a repeated first dump_ui().
                        result = book_all_work_slots(
                            target_date,
                            perform_click=True,
                            max_cycles=MAX_BOOKING_CYCLES,
                            initial_slots=slots,
                            occupied_slots=occupied_slots,
                            work_period=WORK_PERIOD
                        )

                        print(
                            "[WATCH AVAILABLE RESULT] "
                            f"{result}"
                        )

                        if result:
                            print(
                                "[WATCH AVAILABLE] "
                                "Combat cycle completed. "
                                "Continuing monitoring."
                            )
                        else:
                            print(
                                "[WATCH AVAILABLE] "
                                "Booking not completed. "
                                "Continuing monitoring."
                            )


                    if date_index == 0:
                        print(
                            "[ALL DAY ROUND] "
                            "All dates checked. "
                            f"Pause "
                            f"{ALL_DAY_ROUND_INTERVAL_SECONDS:.0f} sec."
                        )
                        time.sleep(
                            ALL_DAY_ROUND_INTERVAL_SECONDS
                        )
                    else:
                        time.sleep(
                            ALL_DAY_DATE_INTERVAL_SECONDS
                        )

                    continue


            elif state == STATE_SCHEDULE_AVAILABLE_EMPTY:
                pass

            else:
                print(
                    "[WATCH AVAILABLE] "
                    f"Screen changed: {state}"
                )

            if date_index == 0:
                print(
                    "[ALL DAY ROUND] "
                    f"All dates checked. "
                    f"Pause "
                    f"{ALL_DAY_ROUND_INTERVAL_SECONDS:.0f} sec."
                )

                time.sleep(
                    ALL_DAY_ROUND_INTERVAL_SECONDS
                )
        else:
            time.sleep(
                ALL_DAY_DATE_INTERVAL_SECONDS
            )

    except KeyboardInterrupt:
        print()
        print(
            "[WATCH AVAILABLE STOPPED] "
            "Monitoring stopped."
        )

        notify_telegram(
            "🔴 Dor_Bot stopped.\n"
            "🛑 DoorDash shift monitoring ended manually."
        )

if __name__ == "__main__":
    from telegram_notify import notify_telegram

    try:
        if choose_run_settings():
            notify_telegram(
                "🟢 Dor_Bot started!\n"
                "👀 DoorDash shift monitoring is starting."
            )
            main()

    except KeyboardInterrupt:
        print("\n[WATCH AVAILABLE STOPPED] Monitoring stopped.")

        notify_telegram(
            "🔴 Dor_Bot stopped.\n"
            "🛑 DoorDash monitoring ended manually."
        )

    except Exception as exc:
        notify_telegram(
            "⚠️ Dor_Bot — critical error!\n"
            f"Error type: {type(exc).__name__}\n"
            "Monitoring terminated unexpectedly."
        )
        raise