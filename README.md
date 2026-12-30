# Dor_Bot

**A Python-based automation and monitoring tool for DoorDash scheduling on Android.**

Dor_Bot is a personal software development project that monitors available delivery shifts through Android UI automation, identifies suitable time slots, and can attempt to book them automatically.

The project combines Python, Android Debug Bridge (ADB), scrcpy, XML-based UI inspection, screen analysis, and Telegram notifications.

## 🎬 Live Demonstration

![Dor_Bot Live Demo](assets/Dor_Bot_Demo.gif)

Real-time shift detection, automated booking, and booking confirmation.

## Features

- Monitor available DoorDash shifts.
- Filter shifts by a selectable working time window.
- Detect changes using screenshot comparison and Android UI XML.
- Navigate between calendar dates automatically.
- Detect and handle selected application error states.
- Attempt shift booking and verify the result in Scheduled.
- Receive Telegram notifications.
- Run in monitoring-only mode without booking.
- Detect Dash Now availability on the startup screen and send a Telegram notification.
- Navigate automatically from the main Dash screen to Schedule.
- Perform periodic fallback XML checks during monitoring.
- Record timestamped monitoring cycles.
- Use English-language startup menus, diagnostic logs, and Telegram notifications.
- Save diagnostic PNG screenshots during XML-based monitoring checks.

## Monitoring Modes

Dor_Bot provides three monitoring modes, selectable through an interactive command-line menu.

### TODAY

Monitors available shifts for the current day.

### FAST DROP

Monitors the date three days ahead (+3), using fast calendar navigation and visual change detection.

### MULTI DAY

Monitors three consecutive dates: today, tomorrow, and the day after tomorrow (0–2). Each date is checked during every monitoring round.

### Monitoring Features

- Continuous monitoring or a limited 15-round test mode.
- Fast calendar navigation and visual change detection.
- Periodic Android UI XML fallback after 10 skipped XML scans.
- Timestamped monitoring cycles.
- Local diagnostic screenshots for troubleshooting.

## Work Schedule Preferences

Dor_Bot provides three selectable work periods:

| Mode | Allowed time window |
|---|---|
| **DAY** (default) | 12:00 PM – 12:00 AM (next day) |
| **NIGHT** | 12:00 AM – 12:00 PM |
| **ANY TIME** | 12:00 AM – 12:00 AM (next day) |

Available shifts must fit entirely within the selected time window. Dor_Bot does not shorten or split shifts to fit the window.

Shifts overlapping already scheduled bookings are excluded. Eligible shifts are prioritized by duration (longest first), then by earliest start time.

The selected work period is used for both monitoring and booking. Automatic booking is optional and requires explicit confirmation in the command-line menu.

**Note:** Work periods are currently predefined in the application; they are selectable at startup but are not custom time ranges.

## Requirements

- Windows 11 (development environment)
- Python 3.14.7 (tested environment)
- Android device with USB debugging enabled
- Android Debug Bridge (ADB)
- scrcpy
- DoorDash Dasher application
- Telegram bot credentials for notifications

## Installation

Clone the repository and open its directory.

Create and activate a Python virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Install Android Platform Tools (ADB) and scrcpy.

Dor_Bot supports a local scrcpy installation in
`tools/scrcpy-win64-v4.1/`.

If `scrcpy-noconsole.vbs` exists in that directory,
`start_scrcpy.py` launches scrcpy through Windows Script Host.

Otherwise, scrcpy must be available in the system PATH.

ADB is automatically located in `tools/scrcpy-win64-v4.1/`.
If it is not found there, Dor_Bot searches for `adb` in the system PATH.

Adding ADB to PATH is not required when using the local installation.

Telegram notifications use Windows `curl.exe` and read
credentials directly from the project's `.env` file.
No additional dotenv package is required.

## Configuration

Copy `.env.example` to `.env` and provide your own Telegram credentials:

```env
TELEGRAM_BOT_TOKEN=your_bot_token_here
TELEGRAM_CHAT_ID=your_chat_id_here
```

Never commit the real `.env` file.


## Usage

Connect an Android device with USB debugging enabled.

Start scrcpy:

```powershell
python .\src\start_scrcpy.py
```

Open the DoorDash Dasher application and manually select the desired delivery zone.

Dor_Bot automatically detects the main Dasher screen and can open Schedule using the appropriate navigation button.

If a Dash button is available at startup, Dor_Bot sends a Telegram notification without starting a delivery session.

Start Dor_Bot:

```powershell
python .\src\watch_all_day.py
```

### Startup Menu

The interactive menu provides four settings:

**1. Monitoring Mode**

- `1 — TODAY`: Monitor the current day.
- `2 — FAST DROP`: Monitor the date three days ahead.
- `3 — MULTI DAY`: Monitor today, tomorrow, and the day after tomorrow.

**2. Action**

- `1 — Monitor (no booking)`: Detect shifts without booking.
- `2 — Book suitable shifts`: Attempt to book eligible shifts.

**3. Work Schedule**

- `1 — DAY`: 12:00 PM to 12:00 AM.
- `2 — NIGHT`: 12:00 AM to 12:00 PM.
- `3 — ANY TIME`: All hours of the selected day.

**4. Duration**

- `1 — Test`: Run up to 15 monitoring rounds.
- `2 — Continuous`: Run until manually stopped.

### Example

To monitor three consecutive days, including overnight shifts, without booking:

```text
Mode [1]: 3
Action [1]: 1
Working hours [1]: 3
Duration [1]: 1
```

Booking is disabled by default and requires explicit confirmation by entering `BOOK` when enabled.

Use `Ctrl+C` to stop monitoring.


## Language Support

The command-line interface, user-facing diagnostic messages, and Telegram
notifications are in English. Russian month abbreviations are retained
in date-parsing dictionaries for compatibility with the original Android UI.
English output does not imply support for every Android interface language.

## Current Limitations

- Designed and tested primarily on one Windows/Android setup.
- Screen coordinates and window positioning may require adaptation.
- UI detection depends on the current DoorDash application layout.
- Android application or server changes may affect reliability.
- Not all recovery scenarios have been validated.
- The Windows-specific scrcpy positioning scripts require additional configuration on other machines.
- Dash Now detection and notifications are currently performed during startup, not continuously while monitoring Schedule.
- Automatic starting of a Dash Now delivery session is not implemented.
- Diagnostic PNG screenshots are stored locally in `data/diagnostics/` and excluded from Git.

## Project Status

**Version:** 1.0.0

Dor_Bot is a completed personal programming portfolio project.

Core functionality includes Android UI navigation, shift monitoring,
visual and XML-based state detection, automated booking attempts,
Telegram notifications, and error recovery.

The project has been tested in its original development environment.
Compatibility with other devices and configurations is not guaranteed.

## Disclaimer

Dor_Bot is an independent personal programming project and is not affiliated with, endorsed by, or supported by DoorDash.

Users are responsible for complying with applicable service terms and protecting their account credentials.

## License

Copyright (c) 2026 itDr0nU. All rights reserved.

This repository is published for portfolio and code review purposes.

No permission is granted to use, modify, or redistribute
the source code without prior authorization.