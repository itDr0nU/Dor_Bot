from pathlib import Path

import mss
import mss.tools

from scrcpy_window import (
    find_scrcpy_window,
    get_client_screen_rect,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CAPTURES_DIR = PROJECT_ROOT / "captures"


window = find_scrcpy_window()

if window is None:
    print('[NOT FOUND] Рабочее окно scrcpy не найдено.')
    raise SystemExit(1)


hwnd, title = window

left, top, right, bottom = get_client_screen_rect(hwnd)

width = right - left
height = bottom - top


capture_area = {
    "left": left,
    "top": top,
    "width": width,
    "height": height,
}


CAPTURES_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

output_path = CAPTURES_DIR / "scrcpy_capture.png"


with mss.MSS() as sct:
    screenshot = sct.grab(capture_area)

    mss.tools.to_png(
        screenshot.rgb,
        screenshot.size,
        output=str(output_path),
    )


print(f"[FOUND] {title}")
print(f"Capture area: {width} x {height}")
print(f"[SAVED] {output_path}")