import statistics
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path


# Корень проекта (определяется относительно расположения файла)
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Добавляем src, чтобы можно было импортировать функции Dor_Bot.
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dump_ui import ADB_PATH, dump_ui
from detect_state import (
    STATE_SCHEDULE_AVAILABLE_EMPTY,
    STATE_SCHEDULE_AVAILABLE_SLOTS,
    STATE_SCHEDULE_SCHEDULED_SLOTS,
    get_current_state,
)


CYCLES = 10
TIMEOUT_SECONDS = 4.0

THURSDAY_DESC = "Thursday 2026-08-20"
FRIDAY_DESC = "Friday 2026-08-21"


def parse_bounds(bounds):
    """Преобразует [x1,y1][x2,y2] в координаты центра."""
    values = (
        bounds.replace("][", ",")
        .replace("[", "")
        .replace("]", "")
        .split(",")
    )

    x1, y1, x2, y2 = map(int, values)

    return (
        (x1 + x2) // 2,
        (y1 + y2) // 2,
    )


def load_root():
    """Получает свежий UI XML DoorDash."""
    xml_path = dump_ui()
    return ET.parse(xml_path).getroot()


def find_clickable_center(target):
    """
    Ищет элемент по text/content-desc и поднимается
    к ближайшему кликабельному родителю.
    """
    root = load_root()

    parent_map = {
        child: parent
        for parent in root.iter()
        for child in parent
    }

    for node in root.iter():
        text = node.attrib.get("text", "")
        desc = node.attrib.get("content-desc", "")

        if target not in (text, desc):
            continue

        current = node

        while current is not None:
            if current.attrib.get("clickable") == "true":
                bounds = current.attrib.get("bounds")

                if bounds:
                    return parse_bounds(bounds)

            current = parent_map.get(current)

    return None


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
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def wait_for_state(valid_states):
    """Ждёт одного из ожидаемых состояний экрана."""
    deadline = time.perf_counter() + TIMEOUT_SECONDS

    while time.perf_counter() < deadline:
        state = get_current_state()

        if state in valid_states:
            return state

    return None


def is_day_checked(day_desc):
    """Проверяет Android-атрибут checked у выбранного дня."""
    root = load_root()

    parent_map = {
        child: parent
        for parent in root.iter()
        for child in parent
    }

    for node in root.iter():
        if node.attrib.get("content-desc") != day_desc:
            continue

        current = node

        while current is not None:
            if (
                current.attrib.get("checkable") == "true"
                and current.attrib.get("checked") == "true"
            ):
                return True

            current = parent_map.get(current)

    return False


def wait_for_day(day_desc):
    """Ждёт, пока нужный день действительно станет checked=true."""
    deadline = time.perf_counter() + TIMEOUT_SECONDS

    while time.perf_counter() < deadline:
        if is_day_checked(day_desc):
            return True

    return False


def print_statistics(name, results):
    """Печатает статистику серии измерений."""
    print()
    print("=" * 60)
    print(name)
    print("=" * 60)

    print(f"Циклов:      {len(results)}")
    print(f"Среднее:     {statistics.mean(results):.3f} сек")
    print(f"Медиана:     {statistics.median(results):.3f} сек")
    print(f"Минимум:     {min(results):.3f} сек")
    print(f"Максимум:    {max(results):.3f} сек")


def benchmark_tabs(available_point, scheduled_point):
    """
    Тест:
    Available -> Scheduled -> Available
    """
    results = []

    print()
    print("[TEST A] Scheduled -> Available")

    for cycle in range(1, CYCLES + 1):

        start = time.perf_counter()

        tap(scheduled_point)

        state = wait_for_state(
            {STATE_SCHEDULE_SCHEDULED_SLOTS}
        )

        if state is None:
            print(f"[A {cycle}] ERROR: Scheduled не открылся")
            continue

        tap(available_point)

        state = wait_for_state(
            {
                STATE_SCHEDULE_AVAILABLE_SLOTS,
                STATE_SCHEDULE_AVAILABLE_EMPTY,
            }
        )

        if state is None:
            print(f"[A {cycle}] ERROR: Available не открылся")
            continue

        elapsed = time.perf_counter() - start
        results.append(elapsed)

        print(
            f"[A {cycle:02d}/{CYCLES}] "
            f"{elapsed:.3f} сек"
        )

        time.sleep(0.2)

    return results


def benchmark_days(thursday_point, friday_point):
    """
    Тест:
    Friday -> Thursday -> Friday
    """
    results = []

    print()
    print("[TEST B] Thursday -> Friday")

    for cycle in range(1, CYCLES + 1):

        start = time.perf_counter()

        tap(thursday_point)

        if not wait_for_day(THURSDAY_DESC):
            print(f"[B {cycle}] ERROR: Thursday не выбрался")
            continue

        tap(friday_point)

        if not wait_for_day(FRIDAY_DESC):
            print(f"[B {cycle}] ERROR: Friday не выбрался")
            continue

        elapsed = time.perf_counter() - start
        results.append(elapsed)

        print(
            f"[B {cycle:02d}/{CYCLES}] "
            f"{elapsed:.3f} сек"
        )

        time.sleep(0.2)

    return results


def main():

    print("[BENCHMARK] Ищем элементы UI...")

    available_point = find_clickable_center("Available")
    scheduled_point = find_clickable_center("Scheduled")
    thursday_point = find_clickable_center(THURSDAY_DESC)
    friday_point = find_clickable_center(FRIDAY_DESC)

    print("Available:", available_point)
    print("Scheduled:", scheduled_point)
    print("Thursday:", thursday_point)
    print("Friday:", friday_point)

    if None in (
        available_point,
        scheduled_point,
        thursday_point,
        friday_point,
    ):
        print("[ERROR] Не удалось найти все элементы UI.")
        return

    print()
    print("[BENCHMARK] Начинаем тест...")

    tabs_results = benchmark_tabs(
        available_point,
        scheduled_point,
    )

    # После теста вкладок гарантированно должны находиться в Available.
    if not wait_for_day(FRIDAY_DESC):
        print("[ERROR] Перед тестом дней Friday не выбран.")
        return

    days_results = benchmark_days(
        thursday_point,
        friday_point,
    )

    if tabs_results:
        print_statistics(
            "TEST A: Scheduled -> Available",
            tabs_results,
        )

    if days_results:
        print_statistics(
            "TEST B: Thursday -> Friday",
            days_results,
        )

    if tabs_results and days_results:

        tabs_mean = statistics.mean(tabs_results)
        days_mean = statistics.mean(days_results)

        print()
        print("=" * 60)

        if tabs_mean < days_mean:
            difference = days_mean - tabs_mean

            print(
                "[WINNER] Scheduled -> Available "
                f"быстрее примерно на {difference:.3f} сек"
            )

        elif days_mean < tabs_mean:
            difference = tabs_mean - days_mean

            print(
                "[WINNER] Thursday -> Friday "
                f"быстрее примерно на {difference:.3f} сек"
            )

        else:
            print("[RESULT] Практически одинаковая скорость.")

        print("=" * 60)


if __name__ == "__main__":
    main()