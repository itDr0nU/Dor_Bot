import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dump_ui import ADB_PATH, dump_ui


# Центры дней:
# Thursday 2026-08-20
THURSDAY = (395, 408)

# Friday 2026-08-21
FRIDAY = (540, 408)


def tap(point):
    """ADB-тап по координатам."""
    x, y = point

    subprocess.run(
        [
            str(ADB_PATH),
            "shell",
            "input",
            "tap",
            str(x),
            str(y),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )


def scan_ui(scan_number, started_at):
    """
    Сразу после каждого dump читаем именно этот XML,
    пока следующий dump ещё не перезаписал файл.
    """
    xml_path = dump_ui()
    root = ET.parse(xml_path).getroot()

    matches = []

    for node in root.iter():
        class_name = node.attrib.get("class", "")
        text = node.attrib.get("text", "")
        desc = node.attrib.get("content-desc", "")

        combined = f"{class_name} {text} {desc}".lower()

        if (
            "progress" in combined
            or "loading" in combined
            or "refresh" in combined
            or "spinner" in combined
        ):
            matches.append(
                {
                    "class": class_name,
                    "text": text,
                    "desc": desc,
                    "bounds": node.attrib.get("bounds", ""),
                }
            )

    elapsed = time.perf_counter() - started_at

    print(
        f"[SCAN {scan_number}] "
        f"+{elapsed:.3f} sec -> {matches}"
    )


def main():
    print("[TEST] Переключаем Friday -> Thursday...")

    tap(THURSDAY)

    # Только для диагностического теста даём Android
    # гарантированно переключить день.
    time.sleep(0.4)

    print("[TEST] Возвращаемся Thursday -> Friday.")

    started_at = time.perf_counter()
    tap(FRIDAY)

    # ВАЖНО:
    # dump -> сразу parse -> следующий dump.
    for scan_number in range(1, 6):
        scan_ui(scan_number, started_at)


if __name__ == "__main__":
    main()