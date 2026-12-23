import json
import subprocess
import threading
from pathlib import Path


ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def _load_settings():
    settings = {}

    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            settings[key.strip()] = value.strip()

    return settings


def _send_message(message):
    try:
        settings = _load_settings()

        token = settings["TELEGRAM_BOT_TOKEN"]
        chat_id = settings["TELEGRAM_CHAT_ID"]

        result = subprocess.run(
            [
                "curl.exe",
                "-sS",
                "--connect-timeout", "3",
                "--max-time", "7",
                "-X", "POST",
                f"https://api.telegram.org/bot{token}/sendMessage",
                "-d", f"chat_id={chat_id}",
                "--data-urlencode", f"text={message}",
            ],
            capture_output=True,
            text=True,
            timeout=9,
        )

        response = json.loads(result.stdout)

        if result.returncode == 0 and response.get("ok"):
            print("[TELEGRAM SENT] Notification delivered.")
        else:
            print("[TELEGRAM ERROR] Message not delivered.")

    except Exception as exc:
        print(f"[TELEGRAM ERROR] {type(exc).__name__}")


def notify_telegram(message):
    threading.Thread(
        target=_send_message,
        args=(message,),
        daemon=False,
    ).start()
