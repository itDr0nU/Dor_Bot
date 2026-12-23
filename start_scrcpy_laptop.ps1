Add-Type -AssemblyName System.Windows.Forms

Add-Type @"
using System;
using System.Runtime.InteropServices;

public static class ScrcpyMover {
    [DllImport("user32.dll")]
    public static extern bool MoveWindow(
        IntPtr hwnd, int x, int y,
        int width, int height, bool repaint);
}
"@

$exe = Join-Path $PSScriptRoot "tools\scrcpy-win64-v4.1\scrcpy.exe"

$p = Get-Process scrcpy -ErrorAction SilentlyContinue |
    Where-Object { $_.MainWindowHandle -ne 0 } |
    Select-Object -First 1

if (-not $p) {
    $helper = Join-Path (Split-Path $exe) "scrcpy-noconsole.vbs"

    if (-not (Test-Path $helper)) {
        throw "scrcpy-noconsole.vbs not found"
    }

    Start-Process -FilePath "$env:WINDIR\System32\wscript.exe" `
        -ArgumentList ('"{0}" --window-height=840' -f $helper) `
        -WorkingDirectory (Split-Path $exe) | Out-Null

    for ($i = 0; $i -lt 50; $i++) {
        Start-Sleep -Milliseconds 200
        $p = Get-Process scrcpy -ErrorAction SilentlyContinue |
            Where-Object { $_.MainWindowHandle -ne 0 } |
            Select-Object -First 1
        if ($p) { break }
    }
}

if (-not $p -or $p.MainWindowHandle -eq 0) {
    throw "scrcpy window not found"
}

$screen = [System.Windows.Forms.Screen]::AllScreens |
    Where-Object { $_.DeviceName -eq "\\.\DISPLAY1" }

if (-not $screen) {
    throw "Laptop display not found"
}

$x = $screen.WorkingArea.Left +
    [int](($screen.WorkingArea.Width - 390) / 2)

$y = $screen.WorkingArea.Top + 5

$ok = [ScrcpyMover]::MoveWindow(
    $p.MainWindowHandle, $x, $y, 390, 830, $true
)

if (-not $ok) {
    throw "MoveWindow failed"
}

Write-Host "scrcpy positioned on laptop."
