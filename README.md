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

## Monitoring Modes

**ALL DAY 0**

Monitors shifts available for the current day. Supports continuous operation and periodic XML verification when the screen remains visually unchanged.

**FAST DROP**

Monitors shifts for the date three days ahead (+3), using fast calendar navigation and visual change detection.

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

Install ADB and scrcpy separately and ensure they are available in the system PATH, or place the required executables in the expected local tools directory.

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

Open the Dasher application's Schedule screen and select the desired delivery zone manually.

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

## Project Status

Dor_Bot is under development and preparing for its first public release.

Core scheduling navigation, monitoring, and booking functionality have been tested. Additional reliability testing and documentation are in progress.

## Disclaimer

Dor_Bot is an independent personal programming project and is not affiliated with, endorsed by, or supported by DoorDash.

Users are responsible for complying with applicable service terms and protecting their account credentials.

## License

To be determined before the first public release.