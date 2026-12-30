import time
from datetime import datetime

from detect_state import get_current_state
from diagnostics import save_unknown_state

POLL_INTERVAL = 1.0
CONFIRM_COUNT = 2


def current_time():
    """
    Returns the current time for terminal messages.
    """
    return datetime.now().strftime("%H:%M:%S")


def main():
    print("[STARTED] Dor_Bot state watcher")
    print(
        f"Проверка каждые {POLL_INTERVAL} сек., "
        f"подтверждение = {CONFIRM_COUNT} чтения подряд."
    )
    print("Для остановки нажми Ctrl+C.")
    print()

    # Last confirmed state.
    confirmed_state = None

    # Candidate for a new state.
    candidate_state = None

    # Number of consecutive matches for this candidate.
    candidate_count = 0

    try:
        while True:
            try:
                detected_state = get_current_state()

                # If the same state is seen repeatedly,
                # increment the confirmation counter.
                if detected_state == candidate_state:
                    candidate_count += 1

                else:
                    # If the state changed,
                    # restart confirmation counting.
                    candidate_state = detected_state
                    candidate_count = 1

                # Accept a new state only after
                # observing it several times consecutively.
                # This protects Dor_Bot from transient UI jumps.
                if (
                    candidate_count >= CONFIRM_COUNT
                    and candidate_state != confirmed_state
                ):
                    previous_state = confirmed_state
                    confirmed_state = candidate_state

                        # If an unknown state is confirmed,
                        # automatically save a screenshot and XML
                        # for later analysis of this screen.
                    if confirmed_state == "unknown":
                        print(
                            f"[{current_time()}] "
                            "Обнаружено неизвестное состояние."
                        )

                        save_unknown_state()

                    print(
                        f"[{current_time()}] "
                        f"{previous_state} -> {confirmed_state}"
                    )

            except Exception as error:
                print(
                    f"[{current_time()}] "
                    f"[ERROR] {error}"
                )

            # Wait before reading the interface again.
            time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        print()
        print("[STOPPED] Наблюдение остановлено.")


if __name__ == "__main__":
    main()