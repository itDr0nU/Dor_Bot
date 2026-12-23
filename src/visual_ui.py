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


# Реальные Android bounds кнопки Save Dash
# на Redmi Note 8 Pro / Dasher 8.95.6:
# [44,2067][1036,2134]

SAVE_DASH_CENTER_X = 540
SAVE_DASH_CENTER_Y = 2100

# Для visual detector берём внутреннюю часть кнопки.
SAVE_LEFT = 120
SAVE_TOP = 2075
SAVE_RIGHT = 960
SAVE_BOTTOM = 2125

REQUIRED_RED_RATIO = 0.50
REQUIRED_FRAMES = 2

DEFAULT_TIMEOUT = 2.0

# Область списка Schedule -> Available.
# Верхние даты и вкладки не берём,
# нижнюю навигацию Android тоже не берём.
AVAILABLE_LEFT = 60
AVAILABLE_TOP = 650
AVAILABLE_RIGHT = 1020
AVAILABLE_BOTTOM = 1650
AVAILABLE_CARD_THRESHOLD = 0.0155

# Если значение неожиданно огромное,
# скорее всего окно scrcpy перекрыто
# другим окном и кадру доверять нельзя.
AVAILABLE_INVALID_THRESHOLD = 0.10

# На нормальном пустом Available мы получили ~0.0135.
# Значение около 0.0000 появлялось при зависании /
# загрузке после слишком частых refresh.
AVAILABLE_ABNORMAL_THRESHOLD = 0.005

def run_adb(*args):
    """
    Выполняет ADB-команду.
    """
    return subprocess.run(
        [str(ADB_PATH), *args],
        capture_output=True,
        text=True,
        check=True,
    )


def get_phone_size():
    """
    Получает фактическое разрешение Android.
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
            "Не удалось определить размер экрана Android."
        )

    width, height = matches[-1]

    return int(width), int(height)


def get_red_ratio(screenshot):
    """
    Считает долю красных пикселей
    внутри области Save Dash.
    """
    data = screenshot.bgra

    red_pixels = 0
    total = 0

    # Анализируем каждый четвёртый пиксель.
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
    Преобразует Android-координаты области
    Save Dash в координаты окна scrcpy.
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
    Преобразует Android-координаты области
    списка Available в координаты окна scrcpy.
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
    Быстро захватывает область списка Available из окна scrcpy.

    Для быстрого режима можно передать уже открытый mss.MSS()
    и заранее рассчитанную область capture_area.
    """
    if capture_area is None:
        capture_area = get_available_capture_area()

    if capture_area is None:
        print(
            "[FAST FRAME] "
            "Окно scrcpy не найдено."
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
            f"time={elapsed:.4f} сек."
        )

    return frame

def compare_available_frames(
    frame_a,
    frame_b,
    pixel_threshold=25,
):
    """
    Сравнивает два кадра области Available.

    pixel_threshold задаёт, насколько должен измениться канал цвета,
    чтобы пиксель считался реально изменившимся.

    Возвращает долю изменившихся пикселей от 0.0 до 1.0.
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

    # Альфа-канал нам не нужен.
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
    Ждёт, пока область Available перестанет перерисовываться.

    После переключения даты сначала выдерживает минимальную паузу,
    затем сравнивает последовательные кадры.

    Возвращает последний стабильный кадр.
    """
    started_at = time.perf_counter()

    # Даём DoorDash начать обновление интерфейса.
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
                f"{elapsed:.3f} сек."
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
            # Экран может ненадолго "замереть" во время loading.
            # Поэтому после первой стабилизации ждём ещё немного
            # и подтверждаем её дополнительным кадром.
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
                    f"Экран стабилен через "
                    f"{elapsed:.3f} сек., "
                    f"diff={confirm_diff:.6f}"
                )

                return confirmed_frame

            print(
                "[FAST STABLE RETRY] "
                f"После подтверждения экран изменился: "
                f"diff={confirm_diff:.6f}"
            )

            previous_frame = confirmed_frame
            stable_frames = 0
            continue

        previous_frame = current_frame

def get_dark_ratio(screenshot):
    """
    Считает долю тёмных пикселей
    в области списка Available.

    На пустом экране значение должно быть
    заметно ниже, чем при появлении карточек смен.
    """
    data = (
    screenshot["bgra"]
    if isinstance(screenshot, dict)
    else screenshot.bgra
    )

    dark_pixels = 0
    total = 0

    # Берём каждый четвёртый пиксель,
    # чтобы проверка была очень быстрой.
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
    Делает один быстрый кадр scrcpy
    и возвращает долю тёмных пикселей
    в области списка Available.
    """
    capture_area = (
        get_available_capture_area()
    )

    if capture_area is None:
        print(
            "[VISUAL AVAILABLE] "
            "Окно scrcpy не найдено."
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
        f"time={elapsed:.4f} сек."
    )

    return ratio

def detect_available_visual():
    """
    Быстро определяет состояние области Available.

    Возвращает:
    - "abnormal" — экран загрузки/ошибочное состояние;
    - "empty"   — карточек смен нет;
    - "cards"   — появились карточки;
    - "invalid" — изображению нельзя доверять.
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
    Быстро ждёт визуального появления
    красной кнопки Save Dash через scrcpy.

    dump_ui() НЕ используется.

    Возвращает словарь со статистикой
    или None, если кнопка не обнаружена.
    """
    capture_area = (
        get_save_dash_capture_area()
    )

    if capture_area is None:
        print(
            "[VISUAL SAVE] "
            "Окно scrcpy не найдено."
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
                    f"Save Dash не обнаружена "
                    f"за {timeout:.2f} сек."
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
                    f"Save Dash обнаружена "
                    f"за {elapsed:.3f} сек. "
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
    Быстрая визуальная проверка формы Slot Details.

    Диагностическая функция.
    Не подтверждает дату и время смены.
    """
    window = find_scrcpy_window()

    if window is None:
        print("[SLOT VISUAL] scrcpy не найден.")
        return False

    hwnd, _ = window
    left, top, right, bottom = get_client_screen_rect(hwnd)

    phone_w, phone_h = get_phone_size()

    sx = (right - left) / phone_w
    sy = (bottom - top) / phone_h

    # Область заголовка End Time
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
