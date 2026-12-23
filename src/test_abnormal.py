
from visual_ui import (
    get_dark_ratio,
    AVAILABLE_ABNORMAL_THRESHOLD,
    AVAILABLE_INVALID_THRESHOLD,
)


def make_frame(red, green, blue):
    width = 100
    height = 100

    pixel = bytes([blue, green, red, 255])

    return {
        "bgra": pixel * (width * height),
        "width": width,
        "height": height,
    }


def classify_frame(frame):
    ratio = get_dark_ratio(frame)

    if ratio < AVAILABLE_ABNORMAL_THRESHOLD:
        state = "abnormal"
    elif ratio >= AVAILABLE_INVALID_THRESHOLD:
        state = "invalid"
    else:
        state = "normal"

    return ratio, state


def main():
    print("[TEST ABNORMAL] Начинаем диагностику.")

    cases = [
        ("WHITE", make_frame(255, 255, 255), "abnormal"),
        ("BLACK", make_frame(0, 0, 0), "invalid"),
        ("GRAY", make_frame(150, 150, 150), "abnormal"),
    ]

    all_passed = True

    for name, frame, expected in cases:
        ratio, state = classify_frame(frame)
        passed = state == expected

        print(
            f"[TEST {name}] "
            f"Dark ratio={ratio:.4f}, "
            f"state={state}, "
            f"result={'PASS' if passed else 'FAIL'}"
        )

        if not passed:
            all_passed = False

    if all_passed:
        print("[TEST COMPLETED] Все проверки пройдены.")
    else:
        print("[TEST FAILED] Обнаружены ошибки.")


if __name__ == "__main__":
    main()
