import ast
from pathlib import Path

from detect_state import (
    STATE_SCHEDULE_AVAILABLE_EMPTY,
    STATE_SCHEDULE_AVAILABLE_SLOTS,
    STATE_SCHEDULE_RETRY_MODAL,
)


SOURCE = Path(__file__).with_name("watch_all_day.py")


class TestTransformer(ast.NodeTransformer):
    def visit_Continue(self, node):
        # In the test, exit from the main loop
        # is replaced with an explicit result.
        return ast.copy_location(
            ast.Return(
                value=ast.Constant("CONTINUE")
            ),
            node,
        )


def load_handler():
    tree = ast.parse(
        SOURCE.read_text(encoding="utf-8")
    )

    matches = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue

        test = node.test

        if (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "visual_state"
            and len(test.comparators) == 1
            and isinstance(
                test.comparators[0], ast.Constant
            )
            and test.comparators[0].value == "abnormal"
        ):
            matches.append(node)

    if len(matches) != 1:
        raise RuntimeError(
            f"Expected one Retry handler, found {len(matches)}"
        )

    handler = TestTransformer().visit(matches[0])

    function = ast.FunctionDef(
        name="run_handler",
        args=ast.arguments(
            posonlyargs=[],
            args=[],
            vararg=None,
            kwonlyargs=[],
            kw_defaults=[],
            kwarg=None,
            defaults=[],
        ),
        body=[
            handler,
            ast.Return(value=ast.Constant("FALLTHROUGH")),
        ],
        decorator_list=[],
    )

    module = ast.fix_missing_locations(
        ast.Module(body=[function], type_ignores=[])
    )

    return compile(module, str(SOURCE), "exec")


class FakeTime:
    def __init__(self, events):
        self.events = events

    def sleep(self, seconds):
        self.events.append(("sleep", seconds))


def run_case(name, states, expected, button=True):
    events = []
    queue = list(states)
    references = {"2026-11-19": object()}

    def fake_dump_ui():
        if not queue:
            raise AssertionError("Unexpected XML request")

        state = queue.pop(0)
        xml = {"state": state, "id": len(events)}
        events.append(("dump", state))
        return xml

    def fake_state(xml):
        return xml["state"]

    def fake_find(text, xml_path):
        events.append(("find_button", xml_path["state"]))

        if not button:
            return None

        return {"center_x": 540, "center_y": 1000}

    def fake_adb(*args):
        events.append(("adb", args))

    def fake_select(date):
        events.append(("select_date", date))
        return True

    env = {
        "visual_state": "abnormal",
        "dump_ui": fake_dump_ui,
        "get_state_from_xml": fake_state,
        "find_clickable_by_text": fake_find,
        "run_adb": fake_adb,
        "select_schedule_date": fake_select,
        "time": FakeTime(events),
        "RETRY_COOLDOWN_SECONDS": 120.0,
        "STATE_SCHEDULE_RETRY_MODAL":
            STATE_SCHEDULE_RETRY_MODAL,
        "STATE_SCHEDULE_AVAILABLE_EMPTY":
            STATE_SCHEDULE_AVAILABLE_EMPTY,
        "STATE_SCHEDULE_AVAILABLE_SLOTS":
            STATE_SCHEDULE_AVAILABLE_SLOTS,
        "target_date": "2026-11-19",
        "fast_reference_frames": references,
    }

    exec(load_handler(), env)
    result = env["run_handler"]()

    taps = [
        event for event in events
        if event[0] == "adb"
    ]

    valid = result == expected

    if expected == "CONTINUE":
        valid = (
            valid
            and len(taps) == 1
            and len(references) == 0
        )
    else:
        if expected == "NO_CLICK":
            valid = valid and len(taps) == 0
        elif expected == "RETRY_FAILED":
            valid = valid and len(taps) == 1

    # Verify that all expected XML files
    # were actually used.
    valid = valid and len(queue) == 0

    # Verify event order:
    # first the repeated XML, then pressing Retry.
    if taps:
        event_names = [
            event[0] for event in events
        ]

        tap_index = event_names.index("adb")

        dumps_before_tap = sum(
            1
            for event in events[:tap_index]
            if event[0] == "dump"
        )

        valid = (
            valid
            and dumps_before_tap == 2
        )

    print(
        f"[{'PASS' if valid else 'FAIL'}] "
        f"{name}: result={result}, taps={len(taps)}"
    )

    return valid


def main():
    retry = STATE_SCHEDULE_RETRY_MODAL
    empty = STATE_SCHEDULE_AVAILABLE_EMPTY
    slots = STATE_SCHEDULE_AVAILABLE_SLOTS

    cases = [
        (
            "Retry disappeared before cooldown",
            [empty],
            "NO_CLICK",
            True,
        ),
        (
            "Retry disappeared after cooldown",
            [retry, empty],
            "NO_CLICK",
            True,
        ),
        (
            "Retry restored Available",
            [retry, retry, slots, slots],
            "CONTINUE",
            True,
        ),
        (
            "Retry did not help",
            [retry, retry, retry],
            "RETRY_FAILED",
            True,
        ),
        (
            "Retry button is missing",
            [retry, retry],
            "NO_CLICK",
            False,
        ),
    ]

    passed = 0

    for name, states, expected, button in cases:
        # All stop conditions in the original
        # handler return None.
        actual_expected = (
            expected
            if expected == "CONTINUE"
            else None
        )

        ok = run_case(
            name,
            states,
            actual_expected,
            button,
        )

        if ok:
            passed += 1

    print()
    print(f"[TEST SUMMARY] {passed}/{len(cases)}")


if __name__ == "__main__":
    main()
