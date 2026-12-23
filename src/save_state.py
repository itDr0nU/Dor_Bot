from datetime import datetime
from pathlib import Path
import re
import sys

from screen_capture import capture_screen


PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATES_DIR = PROJECT_ROOT / "data" / "states"


def normalize_label(label):
    """
    Приводит имя состояния к безопасному имени файла.
    """

    label = label.strip().lower()
    label = re.sub(r"\s+", "_", label)
    label = re.sub(r"[^a-z0-9_-]", "", label)

    return label


def main():
    if len(sys.argv) < 2:
        print(
            "Использование:\n"
            "python src\\save_state.py <state_name>"
        )
        raise SystemExit(1)

    state_name = normalize_label(sys.argv[1])

    if not state_name:
        print("[ERROR] Некорректное имя состояния.")
        raise SystemExit(1)

    STATES_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    output_path = STATES_DIR / (
        f"{state_name}_{timestamp}.png"
    )

    image = capture_screen()
    image.save(output_path)

    print(f"[STATE] {state_name}")
    print(f"[SIZE] {image.width} x {image.height}")
    print(f"[SAVED] {output_path}")


if __name__ == "__main__":
    main()