from datetime import datetime
from pathlib import Path
import shutil
import subprocess

from dump_ui import ADB_PATH, dump_ui


PROJECT_ROOT = Path(__file__).resolve().parent.parent
UNKNOWN_DIR = PROJECT_ROOT / "data" / "unknown"


def capture_device_screen(output_path):
    """
    Делает screenshot непосредственно через ADB.

    Этот способ не зависит от окна scrcpy:
    scrcpy может быть закрыт, свёрнут или вообще не запущен.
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
            or "Не удалось получить screenshot через ADB."
        )

    output_path.write_bytes(result.stdout)


def save_unknown_state():
    """
    Сохраняет диагностические данные неизвестного состояния:

    1. Screenshot непосредственно с Android через ADB.
    2. XML Android UI hierarchy.

    PNG и XML получают одинаковую временную метку,
    поэтому легко понять, что это один и тот же экран.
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

    # Получаем screenshot прямо с телефона.
    capture_device_screen(screenshot_path)

    # Получаем XML текущего интерфейса Android.
    current_xml = dump_ui()

    # Создаём отдельную копию XML,
    # относящуюся именно к этому unknown-состоянию.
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