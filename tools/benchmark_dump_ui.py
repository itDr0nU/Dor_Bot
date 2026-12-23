import statistics
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

ADB_PATH = (
    PROJECT_ROOT
    / "tools"
    / "scrcpy-win64-v4.1"
    / "adb.exe"
)

REMOTE_XML = "/sdcard/dor_bot_benchmark_ui.xml"
LOCAL_XML = PROJECT_ROOT / "data" / "ui_dumps" / "benchmark_ui.xml"

RUNS = 5


def run_command(args):
    return subprocess.run(
        args,
        capture_output=True,
        check=True,
    )


def validate_xml(data):
    """
    Проверяет, что из stdout действительно
    удалось получить полноценный UI XML.
    """
    start = data.find(b"<?xml")
    end_marker = b"</hierarchy>"
    end = data.find(end_marker)

    if start == -1 or end == -1:
        return False

    end += len(end_marker)

    xml_data = data[start:end]

    ET.fromstring(xml_data)

    return True


def test_current():
    """
    Текущий метод Dor_Bot:
    dump на телефон -> adb pull.
    """
    started = time.perf_counter()

    run_command(
        [
            str(ADB_PATH),
            "shell",
            "uiautomator",
            "dump",
            REMOTE_XML,
        ]
    )

    run_command(
        [
            str(ADB_PATH),
            "pull",
            REMOTE_XML,
            str(LOCAL_XML),
        ]
    )

    return time.perf_counter() - started


def test_stdout():
    """
    UI XML сразу передаётся через stdout.
    Без временного XML на /sdcard и без adb pull.
    """
    started = time.perf_counter()

    result = run_command(
        [
            str(ADB_PATH),
            "exec-out",
            "uiautomator",
            "dump",
            "/dev/tty",
        ]
    )

    elapsed = time.perf_counter() - started

    if not validate_xml(result.stdout):
        raise RuntimeError(
            "Метод stdout не вернул корректный XML."
        )

    return elapsed


def test_compressed():
    """
    То же самое, но uiautomator строит
    compressed hierarchy.
    """
    started = time.perf_counter()

    result = run_command(
        [
            str(ADB_PATH),
            "exec-out",
            "uiautomator",
            "dump",
            "--compressed",
            "/dev/tty",
        ]
    )

    elapsed = time.perf_counter() - started

    if not validate_xml(result.stdout):
        raise RuntimeError(
            "Compressed-метод не вернул корректный XML."
        )

    return elapsed


def benchmark(name, function):
    print()
    print("=" * 60)
    print(name)
    print("=" * 60)

    results = []

    for index in range(1, RUNS + 1):
        try:
            elapsed = function()
        except Exception as error:
            print(
                f"[{index}/{RUNS}] ERROR: {error}"
            )
            return None

        results.append(elapsed)

        print(
            f"[{index}/{RUNS}] "
            f"{elapsed:.3f} sec"
        )

    print()
    print(
        f"Среднее:  "
        f"{statistics.mean(results):.3f} sec"
    )
    print(
        f"Медиана:  "
        f"{statistics.median(results):.3f} sec"
    )
    print(
        f"Минимум:  "
        f"{min(results):.3f} sec"
    )
    print(
        f"Максимум: "
        f"{max(results):.3f} sec"
    )

    return results


def main():
    LOCAL_XML.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("=== DOR_BOT UI DUMP BENCHMARK ===")

    current = benchmark(
        "A. CURRENT: dump -> sdcard -> pull",
        test_current,
    )

    stdout = benchmark(
        "B. STDOUT: exec-out -> /dev/tty",
        test_stdout,
    )

    compressed = benchmark(
        "C. COMPRESSED: exec-out --compressed",
        test_compressed,
    )

    print()
    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)

    candidates = []

    if current:
        candidates.append(
            (
                statistics.mean(current),
                "CURRENT",
            )
        )

    if stdout:
        candidates.append(
            (
                statistics.mean(stdout),
                "STDOUT",
            )
        )

    if compressed:
        candidates.append(
            (
                statistics.mean(compressed),
                "COMPRESSED",
            )
        )

    if candidates:
        candidates.sort()

        best_time, best_name = candidates[0]

        print(
            f"[FASTEST] {best_name}: "
            f"{best_time:.3f} sec average"
        )


if __name__ == "__main__":
    main()