import ctypes
import time

import win32api
import win32con
import win32gui

TARGET_TITLE = "Redmi Note 8 Pro"


# Сообщаем Windows, что приложение умеет правильно работать
# с масштабированием экрана (125%, 150% и т. д.).
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    ctypes.windll.user32.SetProcessDPIAware()


def get_client_screen_rect(hwnd):
    """
    Возвращает координаты клиентской области окна
    в координатах рабочего стола Windows.
    """

    left, top, right, bottom = win32gui.GetClientRect(hwnd)

    screen_left, screen_top = win32gui.ClientToScreen(
        hwnd,
        (left, top),
    )

    screen_right, screen_bottom = win32gui.ClientToScreen(
        hwnd,
        (right, bottom),
    )

    return (
        screen_left,
        screen_top,
        screen_right,
        screen_bottom,
    )


def find_scrcpy_windows():
    """
    Ищет все подходящие рабочие окна scrcpy.
    Свёрнутые и окна с нулевой клиентской областью игнорируются.
    """

    matches = []

    def enum_callback(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return

        if win32gui.IsIconic(hwnd):
            return

        title = win32gui.GetWindowText(hwnd).strip()

        if TARGET_TITLE.lower() not in title.lower():
            return

        left, top, right, bottom = get_client_screen_rect(hwnd)

        width = right - left
        height = bottom - top

        if width <= 0 or height <= 0:
            return

        matches.append((hwnd, title))

    win32gui.EnumWindows(enum_callback, None)

    return matches


def find_scrcpy_window():
    """
    Возвращает одно рабочее окно scrcpy.

    Результат:
        (hwnd, title)

    Если окно не найдено:
        None
    """

    windows = find_scrcpy_windows()

    if not windows:
        return None

    return windows[0]

def click_scrcpy_android_point(
    android_x,
    android_y,
    phone_width,
    phone_height,
):
    """
    Выполняет реальный Windows-клик по окну scrcpy
    в координатах Android.

    После клика возвращает курсор пользователя
    на прежнее место.
    """
    window = find_scrcpy_window()

    if window is None:
        print(
            "[SCRCPY CLICK ERROR] "
            "Окно scrcpy не найдено."
        )
        return False

    hwnd, _ = window

    left, top, right, bottom = (
        get_client_screen_rect(hwnd)
    )

    client_width = right - left
    client_height = bottom - top

    if (
        client_width <= 0
        or client_height <= 0
    ):
        print(
            "[SCRCPY CLICK ERROR] "
            "Некорректный размер окна scrcpy."
        )
        return False

    client_x = round(
        android_x
        * client_width
        / phone_width
    )

    client_y = round(
        android_y
        * client_height
        / phone_height
    )

    screen_x = left + client_x
    screen_y = top + client_y

    old_position = (
        win32api.GetCursorPos()
    )

    try:
        print(
            "[SCRCPY CLICK] "
            f"android=({android_x},{android_y}) "
            f"client=({client_x},{client_y}) "
            f"screen=({screen_x},{screen_y}) "
            f"window=({left},{top},{right},{bottom})"
        )
        win32api.SetCursorPos((screen_x, screen_y))
        time.sleep(0.02)
        win32api.mouse_event(
            win32con.MOUSEEVENTF_LEFTDOWN,
            0,
            0,
            0,
            0,
        )

        time.sleep(0.01)

        win32api.mouse_event(
            win32con.MOUSEEVENTF_LEFTUP,
            0,
            0,
            0,
            0,
        )

    finally:
        # Сначала завершаем касание.
        time.sleep(0.05)

        # Возвращаем курсор пользователя.
        win32api.SetCursorPos(old_position)

    return True