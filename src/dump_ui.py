from pathlib import Path
import subprocess
import shutil
import xml.etree.ElementTree as ET


PROJECT_ROOT = Path(__file__).resolve().parent.parent

LOCAL_ADB_PATH = (
    PROJECT_ROOT
    / "tools"
    / "scrcpy-win64-v4.1"
    / "adb.exe"
)

ADB_PATH = (
    str(LOCAL_ADB_PATH)
    if LOCAL_ADB_PATH.is_file()
    else shutil.which("adb")
)

DATA_DIR = PROJECT_ROOT / "data" / "ui_dumps"
REMOTE_XML = "/sdcard/dor_bot_ui.xml"
LOCAL_XML = DATA_DIR / "current_ui.xml"


def run_adb(*args):
    import time

    started = time.perf_counter()
    if ADB_PATH is None:
        raise FileNotFoundError(
            "ADB не найден. Установите Android Platform Tools "
            "и добавьте adb в PATH."
        )
    command = [str(ADB_PATH), *args]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
    except subprocess.TimeoutExpired as exc:
        print(
            "[ADB TIMEOUT] "
            f"{' '.join(args)}: "
            "превышено 10 секунд."
        )
        raise RuntimeError(
            "ADB command timed out"
        ) from exc

    elapsed = time.perf_counter() - started

    print(
        "[ADB EXEC] "
        f"{' '.join(args)}: "
        f"{elapsed:.3f} сек."
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip()
            or result.stdout.strip()
            or "ADB command failed"
        )

    return result.stdout.strip()


def dump_ui():
    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    run_adb(
        "shell",
        "uiautomator",
        "dump",
        REMOTE_XML,
    )

    run_adb(
        "pull",
        REMOTE_XML,
        str(LOCAL_XML),
    )

    return LOCAL_XML


def extract_texts(xml_path):
    tree = ET.parse(xml_path)
    root = tree.getroot()

    texts = []

    for node in root.iter("node"):
        text = node.attrib.get("text", "").strip()
        description = node.attrib.get(
            "content-desc",
            "",
        ).strip()

        if text:
            texts.append(text)

        if description and description != text:
            texts.append(description)

    return texts


if __name__ == "__main__":
    xml_path = dump_ui()
    texts = extract_texts(xml_path)

    print(f"[SAVED] {xml_path}")
    print()
    print("=== UI TEXT ===")

    for text in texts:
        print(text)