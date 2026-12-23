from pathlib import Path
import subprocess
import shutil


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRCPY_DIR = PROJECT_ROOT / "tools" / "scrcpy-win64-v4.1"
SCRCPY_VBS = SCRCPY_DIR / "scrcpy-noconsole.vbs"


def start_scrcpy():
    if SCRCPY_VBS.is_file():
        subprocess.Popen(
            ["wscript.exe", str(SCRCPY_VBS)],
            cwd=SCRCPY_DIR,
        )
    else:
        scrcpy_exe = shutil.which("scrcpy")

        if scrcpy_exe is None:
            raise FileNotFoundError(
                "scrcpy не найден. Установите scrcpy "
                "и добавьте его в PATH."
            )

        subprocess.Popen(
            [scrcpy_exe],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    print("[STARTED] scrcpy")


if __name__ == "__main__":
    start_scrcpy()