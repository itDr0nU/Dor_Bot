import re

from dump_ui import dump_ui, extract_texts


STATE_IDENTITY_VERIFICATION_REQUIRED = (
    "identity_verification_required"
)

STATE_IDENTITY_VERIFICATION_SUCCESS = (
    "identity_verification_success"
)

STATE_SCHEDULED_DASH_READY = (
    "scheduled_dash_ready"
)

STATE_DASH_AVAILABLE = (
    "dash_available"
)

STATE_DASH_PAUSED = (
    "dash_paused"
)

STATE_DASH_START_BLOCKED = (
    "dash_start_blocked"
)

STATE_OFFLINE_HEAD_TO_ZONE = (
    "offline_head_to_zone"
)

STATE_OFFLINE_ZONE_FULL = (
    "offline_zone_full"
)

STATE_RATINGS = "ratings"
STATE_EARNINGS = "earnings"

STATE_SCHEDULE_AVAILABLE_EMPTY = (
    "schedule_available_empty"
)

STATE_SCHEDULE_AVAILABLE_SLOTS = (
    "schedule_available_slots"
)

STATE_SCHEDULE_SLOT_DETAILS = (
    "schedule_slot_details"
)

STATE_SCHEDULE_SCHEDULED_SLOTS = "schedule_scheduled_slots"

STATE_SCHEDULE_ERROR_MODAL = (
    "schedule_error_modal"
)

STATE_SCHEDULE_RETRY_MODAL = (
    "schedule_retry_modal"
)

STATE_UNKNOWN = "unknown"

SHIFT_TIME_PATTERN = re.compile(
    r"\b\d{1,2}:\d{2}"
    r"(?:\s*(?:AM|PM))?"
    r"\s*-\s*"
    r".*?"
    r"\b\d{1,2}:\d{2}\s*(?:AM|PM)\b",
    re.IGNORECASE,
)


def detect_state(texts):
    """
    Определяет текущее состояние Dasher
    по текстам Android UI hierarchy.
    """

    normalized = {
        text.strip().lower()
        for text in texts
        if text.strip()
    }

    # Блокирующие состояния проверяем первыми.
    if any(
        "verify your identity to continue dashing" in text
        for text in normalized
    ):
        return STATE_IDENTITY_VERIFICATION_REQUIRED

    # Верификация личности успешно завершена.
    if (
        "your identity was successfully verified" in normalized
        and "got it" in normalized
    ):
        return STATE_IDENTITY_VERIFICATION_SUCCESS

    # Нельзя начать Dash из-за старой/пропущенной смены.
    if (
        "can't start this dash right now" in normalized
        and "cannot check in a previous dash" in normalized
        and "got it" in normalized
    ):
        return STATE_DASH_START_BLOCKED

    # Ошибка после попытки сохранить смену.
    # DoorDash показывает модальное окно:
    # "Something went wrong" + кнопка "Got it".
    if (
        "something went wrong" in normalized
        and "got it" in normalized
    ):
        return STATE_SCHEDULE_ERROR_MODAL

    # Серверная/временная ошибка Schedule.
    # В этом варианте DoorDash показывает
    # "Something went wrong" + кнопку "Retry".
    if (
        "something went wrong" in normalized
        and "retry" in normalized
    ):
        return STATE_SCHEDULE_RETRY_MODAL

    # Раздел Ratings.
    # Уровень Gold / Platinum здесь не используем,
    # потому что он может меняться.
    if (
        "your ratings" in normalized
        and "overall" in normalized
    ):
        return STATE_RATINGS

    # Раздел Earnings.
    # Суммы, даты и рекламные блоки не используем,
    # потому что они постоянно меняются.
    if (
        "view payout details" in normalized
        and "earnings history" in normalized
    ):
        return STATE_EARNINGS

    # Schedule → Available → свободных смен нет.
    if any(
        "nothing available to schedule right now" in text
        for text in normalized
    ):
        return STATE_SCHEDULE_AVAILABLE_EMPTY

    # Экран настройки выбранной смены.
    # Здесь можно выбрать Start time / End Time
    # и затем сохранить смену кнопкой Save Dash.
    if (
        "start time" in normalized
        and "end time" in normalized
        and "save dash" in normalized
        and any(
            text.startswith("choose a time to dash in")
            for text in normalized
        )
    ):
        return STATE_SCHEDULE_SLOT_DETAILS


    # Экран Schedule -> Scheduled,
    # на котором уже есть забронированная смена.
    #
    # Слово Scheduled само по себе не используем:
    # оно присутствует и как обычная вкладка.
    if (
        any(
            text.startswith("start around ")
            for text in normalized
        )
        and "start" in normalized
    ):
        return STATE_SCHEDULE_SCHEDULED_SLOTS


    # Schedule → Available → есть хотя бы одна свободная смена.
    if any(
        SHIFT_TIME_PATTERN.search(text)
        for text in normalized
    ):
        return STATE_SCHEDULE_AVAILABLE_SLOTS

    # Dash уже запущен, но поставлен на паузу.
    if (
        "dash paused" in normalized
        and "resume dash" in normalized
        and "end dash" in normalized
    ):
        return STATE_DASH_PAUSED

    if any(
        "start your scheduled dash" in text
        for text in normalized
    ):
        return STATE_DASH_AVAILABLE

    if any(
        "head to zone, offers are waiting" in text
        for text in normalized
    ):
        return STATE_OFFLINE_HEAD_TO_ZONE

    if any(
        "this zone's full right now" in text
        for text in normalized
    ):
        return STATE_OFFLINE_ZONE_FULL

    return STATE_UNKNOWN

def get_state_from_xml(xml_path):
    """
    Определяет состояние Dasher по уже готовому UI XML.

    Новый dump_ui() здесь не выполняется.
    Один и тот же XML можно использовать
    и для определения state, и для поиска смен.
    """
    texts = extract_texts(xml_path)

    return detect_state(texts)


def get_current_state():
    """
    Получает свежий UI с телефона и возвращает
    текущее состояние Dasher.
    """
    xml_path = dump_ui()

    return get_state_from_xml(xml_path)


if __name__ == "__main__":
    state = get_current_state()
    print(f"[STATE] {state}")