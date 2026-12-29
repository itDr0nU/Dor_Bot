# Dor_Bot

**A Python-based automation and monitoring tool for DoorDash scheduling on Android.**

Dor_Bot is a personal software development project that monitors available delivery shifts through Android UI automation, identifies suitable time slots, and can attempt to book them automatically.

The project combines Python, Android Debug Bridge (ADB), scrcpy, XML-based UI inspection, screen analysis, and Telegram notifications.

## Features

- Monitor available DoorDash shifts.
- Filter shifts by a configurable working time window.
- Detect changes using screenshot comparison and Android UI XML.
- Navigate between calendar dates automatically.
- Detect and handle selected application error states.
- Attempt shift booking and verify the result in Scheduled.
- Receive Telegram notifications.
- Run in monitoring-only mode without booking.
- Detect Dash Now availability on the startup screen and send a Telegram notification.
- Navigate automatically from the main Dash screen to Schedule.
- Perform periodic fallback XML checks in both monitoring modes.
- Record timestamped monitoring cycles.
- Save diagnostic PNG screenshots during XML-based monitoring checks.

## Monitoring Modes

**ALL DAY 0**

Monitors shifts available for the current day. Supports continuous operation and periodic XML verification when the screen remains visually unchanged.

**FAST DROP**

Monitors shifts for the date three days ahead (+3), using fast calendar navigation and visual change detection.

A periodic fallback XML check is performed after 10 consecutive skipped XML scans, even when no visual changes are detected.

Monitoring cycles include timestamps for comparison with external screen recordings.

Both modes are selectable through an interactive command-line menu.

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

Dor_Bot can automatically navigate from the main Dash screen to Schedule when the calendar button is available.

If an active Dash button is detected during startup, Dor_Bot sends a Telegram notification without starting a delivery session.

Start Dor_Bot:

```powershell
python .\src\watch_all_day.py
```

The startup menu allows selection of:

- ALL DAY 0 or FAST DROP
- Monitoring-only or booking mode
- Limited test or continuous execution

Booking is disabled by default and requires explicit confirmation.

Use `Ctrl+C` to stop continuous monitoring.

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