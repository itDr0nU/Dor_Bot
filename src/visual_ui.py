import re
import subprocess
import time

import mss
import numpy as np

from dump_ui import ADB_PATH
from scrcpy_window import (
    find_scrcpy_window,
    get_client_screen_rect,
)


# Real Android bounds of the Save Dash button
# on the Redmi Note 8 Pro / Dasher 8.95.6:
# [44,2067][1036,2134]

SAVE_DASH_CENTER_X = 540
SAVE_DASH_CENTER_Y = 2100

# Use the inner area of the button for visual detection.
SAVE_LEFT = 120
SAVE_TOP = 2075
SAVE_RIGHT = 960
SAVE_BOTTOM = 2125

REQUIRED_RED_RATIO = 0.50
REQUIRED_FRAMES = 2

DEFAULT_TIMEOUT = 2.0

# Schedule -> Available list region.
# Exclude the date selector and tabs at the top,
# as well as the Android navigation bar at the bottom.
AVAILABLE_LEFT = 60
AVAILABLE_TOP = 650
AVAILABLE_RIGHT = 1020
AVAILABLE_BOTTOM = 1650
AVAILABLE_CARD_THRESHOLD = 0.0155

# If the value is unexpectedly high,
# the scrcpy window is likely obscured
# by another window, making the frame unreliable.
AVAILABLE_INVALID_THRESHOLD = 0.10

# A normal empty Available screen produced ~0.0135.
# Values near 0.0000 occurred during freezing or
# loading after excessively frequent refreshes.
AVAILABLE_ABNORMAL_THRESHOLD = 0.005

def run_adb(*args):
    """
    Executes an ADB command.
    """
    return subprocess.run(
        [str(ADB_PATH), *args],
        capture_output=True,
        text=True,
        check=True,
    )


def get_phone_size():
    """
    Gets the actual Android screen resolution.
    """
    result = run_adb(
        "shell",
        "wm",
        "size",
    )

    matches = re.findall(
        r"(\d+)x(\d+)",
        result.stdout,
    )

    if not matches:
        raise RuntimeError(
            "Unable to determine Android screen size."
        )

    width, height = matches[-1]

    return int(width), int(height)


def get_red_ratio(screenshot):
    """
    Calculates the proportion of red pixels
    inside the Save Dash area.
    """
    data = screenshot.bgra

    red_pixels = 0
    total = 0

    # Analyze every fourth pixel.
    for index in range(
        0,
        len(data),
        16,
    ):
        blue = data[index]
        green = data[index + 1]
        red = data[index + 2]

        total += 1

        if (
            red > 200
            and green < 120
            and blue < 100
        ):
            red_pixels += 1

    if total == 0:
        return 0.0

    return red_pixels / total


def get_save_dash_capture_area():
    """
    Converts Android coordinates for the
    Save Dash area into scrcpy window coordinates.
    """
    window = find_scrcpy_window()

    if window is None:
        return None

    hwnd, _ = window

    left, top, right, bottom = (
        get_client_screen_rect(hwnd)
    )

    client_width = right - left
    client_height = bottom - top

    phone_width, phone_height = (
        get_phone_size()
    )

    scale_x = (
        client_width / phone_width
    )

    scale_y = (
        client_height / phone_height
    )

    roi_left = (
        left
        + round(SAVE_LEFT * scale_x)
    )

    roi_top = (
        top
        + round(SAVE_TOP * scale_y)
    )

    roi_right = (
        left
        + round(SAVE_RIGHT * scale_x)
    )

    roi_bottom = (
        top
        + round(SAVE_BOTTOM * scale_y)
    )

    return {
        "left": roi_left,
        "top": roi_top,
        "width": roi_right - roi_left,
        "height": roi_bottom - roi_top,
    }

def get_available_capture_area():
    """
    Converts Android coordinates for the
    Available list area into scrcpy window coordinates.
    """
    window = find_scrcpy_window()

    if window is None:
        return None

    hwnd, _ = window

    left, top, right, bottom = (
        get_client_screen_rect(hwnd)
    )

    client_width = right - left
    client_height = bottom - top

    phone_width, phone_height = (
        get_phone_size()
    )

    scale_x = (
        client_width / phone_width
    )

    scale_y = (
        client_height / phone_height
    )

    roi_left = (
        left
        + round(AVAILABLE_LEFT * scale_x)
    )

    roi_top = (
        top
        + round(AVAILABLE_TOP * scale_y)
    )

    roi_right = (
        left
        + round(AVAILABLE_RIGHT * scale_x)
    )

    roi_bottom = (
        top
        + round(AVAILABLE_BOTTOM * scale_y)
    )

    return {
        "left": roi_left,
        "top": roi_top,
        "width": roi_right - roi_left,
        "height": roi_bottom - roi_top,
    }

def capture_available_frame(
    sct=None,
    capture_area=None,
    log=True,
):
    """
    Quickly captures the Available list area from the scrcpy window.

    For fast mode, an existing mss.MSS() instance
    and a precomputed capture_area can be supplied.
    """
    if capture_area is None:
        capture_area = get_available_capture_area()

    if capture_area is None:
        print(
            "[FAST FRAME] "
            "scrcpy window not found."
        )
        return None

    owns_sct = False

    if sct is None:
        sct = mss.MSS()
        owns_sct = True

    started_at = time.perf_counter()

    try:
        screenshot = sct.grab(capture_area)
    finally:
        if owns_sct:
            sct.close()

    elapsed = (
        time.perf_counter()
        - started_at
    )

    frame = {
        "bgra": bytes(screenshot.bgra),
        "width": screenshot.width,
        "height": screenshot.height,
        "elapsed": elapsed,
    }

    if log:
        print(
            "[FAST FRAME] "
            f"{frame['width']}x{frame['height']}, "
            f"time={elapsed:.4f} sec."
        )

    return frame

def compare_available_frames(
    frame_a,
    frame_b,
    pixel_threshold=25,
):
    """
    Compares two frames of the Available area.

    pixel_threshold specifies how much a color channel must change
    before a pixel is considered truly changed.

    Returns the proportion of changed pixels from 0.0 to 1.0.
    """
    if frame_a is None or frame_b is None:
        return None

    if (
        frame_a["width"] != frame_b["width"]
        or frame_a["height"] != frame_b["height"]
    ):
        return None

    array_a = np.frombuffer(
        frame_a["bgra"],
        dtype=np.uint8,
    ).reshape(
        frame_a["height"],
        frame_a["width"],
        4,
    )

    array_b = np.frombuffer(
        frame_b["bgra"],
        dtype=np.uint8,
    ).reshape(
        frame_b["height"],
        frame_b["width"],
        4,
    )

    # The alpha channel is not needed.
    rgb_a = array_a[:, :, :3].astype(np.int16)
    rgb_b = array_b[:, :, :3].astype(np.int16)

    channel_diff = np.abs(
        rgb_a - rgb_b
    )

    changed_pixels = np.any(
        channel_diff >= pixel_threshold,
        axis=2,
    )

    return float(
        np.mean(changed_pixels)
    )

def wait_for_available_stable_frame(
    sct,
    capture_area,
    min_wait=0.20,
    timeout=1.00,
    sample_interval=0.04,
    stable_diff_threshold=0.005,
    required_stable_frames=2,
):
    """
    Waits until the Available area stops redrawing.

    After a date switch, it first applies a minimum wait,
    then compares consecutive frames.

    Returns the final stable frame.
    """
    started_at = time.perf_counter()

    # Give DoorDash time to start updating the interface.
    time.sleep(min_wait)

    previous_frame = capture_available_frame(
        sct=sct,
        capture_area=capture_area,
        log=False,
    )

    if previous_frame is None:
        return None

    stable_frames = 0

    while True:
        elapsed = (
            time.perf_counter()
            - started_at
        )

        if elapsed >= timeout:
            print(
                "[FAST STABLE TIMEOUT] "
                f"{elapsed:.3f} sec."
            )
            return previous_frame

        time.sleep(sample_interval)

        current_frame = capture_available_frame(
            sct=sct,
            capture_area=capture_area,
            log=False,
        )

        if current_frame is None:
            return None

        diff_ratio = compare_available_frames(
            previous_frame,
            current_frame,
        )

        if diff_ratio is None:
            return None

        if diff_ratio <= stable_diff_threshold:
            stable_frames += 1
        else:
            stable_frames = 0
        if stable_frames >= required_stable_frames:
            # The screen may briefly freeze during loading.
            # Therefore, after the first stable point, wait longer
            # and confirm stability with another frame.
            time.sleep(0.20)

            confirmed_frame = capture_available_frame(
                sct=sct,
                capture_area=capture_area,
                log=False,
            )

            if confirmed_frame is None:
                return None

            confirm_diff = compare_available_frames(
                current_frame,
                confirmed_frame,
            )

            if confirm_diff is None:
                return None

            if confirm_diff <= stable_diff_threshold:
                elapsed = (
                    time.perf_counter()
                    - started_at
                )

                print(
                    "[FAST STABLE] "
                    f"Screen stable after "
                    f"{elapsed:.3f} sec., "
                    f"diff={confirm_diff:.6f}"
                )

                return confirmed_frame

            print(
                "[FAST STABLE RETRY] "
                f"Screen changed after confirmation: "
                f"diff={confirm_diff:.6f}"
            )

            previous_frame = confirmed_frame
            stable_frames = 0
            continue

        previous_frame = current_frame

def get_dark_ratio(screenshot):
    """
    Calculates the proportion of dark pixels
    in the Available list area.

    On an empty screen, the value should be
    noticeably lower than when shift cards appear.
    """
    data = (
    screenshot["bgra"]
    if isinstance(screenshot, dict)
    else screenshot.bgra
    )

    dark_pixels = 0
    total = 0

    # Sample every fourth pixel
    # to keep the check very fast.
    for index in range(
        0,
        len(data),
        16,
    ):
        blue = data[index]
        green = data[index + 1]
        red = data[index + 2]

        total += 1

        if (
            red < 120
            and green < 120
            and blue < 120
        ):
            dark_pixels += 1

    if total == 0:
        return 0.0

    return dark_pixels / total


def measure_available_visual():
    """
    Captures one fast scrcpy frame
    and returns the proportion of dark pixels
    in the Available list area.
    """
    capture_area = (
        get_available_capture_area()
    )

    if capture_area is None:
        print(
            "[VISUAL AVAILABLE] "
            "scrcpy window not found."
        )
        return None

    started_at = time.perf_counter()

    with mss.MSS() as sct:
        screenshot = sct.grab(
            capture_area
        )

    ratio = get_dark_ratio(
        screenshot
    )

    elapsed = (
        time.perf_counter()
        - started_at
    )

    print(
        "[VISUAL AVAILABLE] "
        f"Dark ratio={ratio:.4f}, "
        f"time={elapsed:.4f} sec."
    )

    return ratio

def detect_available_visual():
    """
    Quickly determines the state of the Available area.

    Returns:
    - "abnormal" — loading or error state;
    - "empty"   — no shift cards;
    - "cards"   — shift cards are present;
    - "invalid" — the image cannot be trusted.
    """
    ratio = measure_available_visual()

    if ratio is None:
        return "invalid"

    if ratio < AVAILABLE_ABNORMAL_THRESHOLD:
        print(
            "[VISUAL AVAILABLE STATE] "
            "abnormal"
        )
        return "abnormal"

    if ratio >= AVAILABLE_INVALID_THRESHOLD:
        print(
            "[VISUAL AVAILABLE STATE] "
            "invalid"
        )
        return "invalid"

    if ratio >= AVAILABLE_CARD_THRESHOLD:
        print(
            "[VISUAL AVAILABLE STATE] "
            "cards"
        )
        return "cards"

    print(
        "[VISUAL AVAILABLE STATE] "
        "empty"
    )
    return "empty"

def wait_for_save_dash_visual(
    timeout=DEFAULT_TIMEOUT,
):
    """
    Quickly waits for the red Save Dash button
    to appear through scrcpy.

    dump_ui() is not used.

    Returns a dictionary with detection statistics
    or None if the button is not detected.
    """
    capture_area = (
        get_save_dash_capture_area()
    )

    if capture_area is None:
        print(
            "[VISUAL SAVE] "
            "scrcpy window not found."
        )
        return None

    started_at = time.perf_counter()

    detected_frames = 0
    frames = 0
    peak_ratio = 0.0

    with mss.MSS() as sct:

        while True:
            elapsed = (
                time.perf_counter()
                - started_at
            )

            if elapsed >= timeout:
                print(
                    "[VISUAL SAVE TIMEOUT] "
                    f"Save Dash not detected "
                    f"within {timeout:.2f} sec."
                )

                return None

            screenshot = sct.grab(
                capture_area
            )

            ratio = get_red_ratio(
                screenshot
            )

            frames += 1

            peak_ratio = max(
                peak_ratio,
                ratio,
            )

            if ratio >= REQUIRED_RED_RATIO:
                detected_frames += 1
            else:
                detected_frames = 0

            if (
                detected_frames
                >= REQUIRED_FRAMES
            ):
                elapsed = (
                    time.perf_counter()
                    - started_at
                )

                print(
                    "[VISUAL SAVE OK] "
                    f"Save Dash detected "
                    f"after {elapsed:.3f} sec. "
                    f"Peak={peak_ratio:.3f}"
                )

                return {
                    "elapsed": elapsed,
                    "peak_ratio": peak_ratio,
                    "frames": frames,
                    "center_x": SAVE_DASH_CENTER_X,
                    "center_y": SAVE_DASH_CENTER_Y,
                }

def is_slot_details_visual():
    """
    Performs a fast visual check for the Slot Details form.

    This is a diagnostic function.
    It does not verify the shift date or time.
    """
    window = find_scrcpy_window()

    if window is None:
        print("[SLOT VISUAL] scrcpy not found.")
        return False

    hwnd, _ = window
    left, top, right, bottom = get_client_screen_rect(hwnd)

    phone_w, phone_h = get_phone_size()

    sx = (right - left) / phone_w
    sy = (bottom - top) / phone_h

    # End Time header area
    x1, y1, x2, y2 = 44, 888, 311, 959

    area = {
        "left": left + round(x1 * sx),
        "top": top + round(y1 * sy),
        "width": round(x2 * sx) - round(x1 * sx),
        "height": round(y2 * sy) - round(y1 * sy),
    }

    with mss.MSS() as sct:
        shot = sct.grab(area)

    pixels = np.asarray(shot)[:, :, :3]

    mean = float(pixels.mean())
    std = float(pixels.std())

    detected = (
        190.0 <= mean <= 215.0
        and 85.0 <= std <= 100.0
    )

    print(
        f"[SLOT VISUAL] Mean={mean:.2f}, "
        f"Std={std:.2f}, Detected={detected}"
    )

    return detected
