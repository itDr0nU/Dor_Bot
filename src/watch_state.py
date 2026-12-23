import time
from datetime import datetime

from detect_state import get_current_state
from diagnostics import save_unknown_state

POLL_INTERVAL = 1.0
CONFIRM_COUNT = 2


def current_time():
    """
    Возвращает текущее время для сообщений в терминале.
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

    # Последнее подтверждённое состояние.
    confirmed_state = None

    # Кандидат на новое состояние.
    candidate_state = None

    # Сколько раз подряд мы увидели этого кандидата.
    candidate_count = 0

    try:
        while True:
            try:
                detected_state = get_current_state()

                # Если подряд видим одно и то же состояние,
                # увеличиваем счётчик подтверждений.
                if detected_state == candidate_state:
                    candidate_count += 1

                else:
                    # Если состояние изменилось,
                    # начинаем считать подтверждения заново.
                    candidate_state = detected_state
                    candidate_count = 1

                # Новое состояние принимаем только после того,
                # как увидели его несколько раз подряд.
                # Это защищает Dor_Bot от случайных скачков UI.
                if (
                    candidate_count >= CONFIRM_COUNT
                    and candidate_state != confirmed_state
                ):
                    previous_state = confirmed_state
                    confirmed_state = candidate_state

                        # Если подтверждено неизвестное состояние,
                        # автоматически сохраняем screenshot и XML,
                        # чтобы позже разобрать этот экран.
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

            # Ждём перед следующим чтением интерфейса.
            time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        print()
        print("[STOPPED] Наблюдение остановлено.")


if __name__ == "__main__":
    main()