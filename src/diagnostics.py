from datetime import datetime
from pathlib import Path
import shutil
import subprocess

from dump_ui import ADB_PATH, dump_ui


PROJECT_ROOT = Path(__file__).resolve().parent.parent
UNKNOWN_DIR = PROJECT_ROOT / "data" / "unknown"


def capture_device_screen(output_path):
    """
    Captures a screenshot directly through ADB.

    This method does not depend on the scrcpy window:
    scrcpy can be closed, minimized, or not running.
    """

    result = subprocess.run(
        [
            str(ADB_PATH),
            "exec-out",
            "screencap",
            "-p",
        ],
        capture_output=True,
    )

    if result.returncode != 0:
        error_text = result.stderr.decode(
            "utf-8",
            errors="replace",
        ).strip()

        raise RuntimeError(
            error_text
            or "Failed to obtain a screenshot through ADB."
        )

    output_path.write_bytes(result.stdout)


def save_unknown_state():
    """
    Saves diagnostic data for an unknown state:

    1. A screenshot captured directly from Android through ADB.
    2. The Android UI XML hierarchy.

    PNG and XML files receive the same timestamp,
    making it easy to identify that they belong to the same screen.
    """

    UNKNOWN_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    screenshot_path = (
        UNKNOWN_DIR / f"unknown_{timestamp}.png"
    )

    xml_path = (
        UNKNOWN_DIR / f"unknown_{timestamp}.xml"
    )

    # Capture a screenshot directly from the phone.
    capture_device_screen(screenshot_path)

    # Capture the current Android UI XML hierarchy.
    current_xml = dump_ui()

    # Create a separate copy of the XML
    # specifically for this unknown state.
    shutil.copy2(
        current_xml,
        xml_path,
    )

    print(
        f"[DIAGNOSTIC] Screenshot: "
        f"{screenshot_path}"
    )

    print(
        f"[DIAGNOSTIC] UI XML: "
        f"{xml_path}"
    )