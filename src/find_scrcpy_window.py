import win32gui

from scrcpy_window import (
    find_scrcpy_windows,
    get_client_screen_rect,
)


windows = find_scrcpy_windows()


if not windows:
    print("[NOT FOUND] Active scrcpy window not found.")

else:
    for hwnd, title in windows:
        window_left, window_top, window_right, window_bottom = (
            win32gui.GetWindowRect(hwnd)
        )

        (
            client_left,
            client_top,
            client_right,
            client_bottom,
        ) = get_client_screen_rect(hwnd)

        client_width = client_right - client_left
        client_height = client_bottom - client_top

        print()
        print(f"[FOUND] {title}")
        print(f"HWND: {hwnd}")

        print(
            f"Window rect: "
            f"left={window_left}, "
            f"top={window_top}, "
            f"right={window_right}, "
            f"bottom={window_bottom}"
        )

        print(
            f"Client rect: "
            f"left={client_left}, "
            f"top={client_top}, "
            f"right={client_right}, "
            f"bottom={client_bottom}"
        )

        print(
            f"Client size: "
            f"{client_width} x {client_height}"
        )