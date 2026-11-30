"""Exercise first launch, address validation, browser handoff and relaunch in a disposable AVD."""

import os
import socket
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from build import OUTPUT, ROOT, RUNTIME, SDK

PACKAGE = "app.autoapply.mobile"
ACTIVITY = PACKAGE + "/.WorkspaceActivity"
IMAGE = "system-images/android-35/default/x86_64"


def check(work):
    adb = SDK / "platform-tools/adb.exe"
    emulator = SDK / "emulator/emulator.exe"
    if not (SDK / IMAGE / "system.img").is_file():
        raise SystemExit("Install the Android 35 default x86_64 emulator image.")
    home = work / "home"
    avds = home / "avd"
    avd = avds / "AutoApplyTest.avd"
    avd.mkdir(parents=True)
    (avds / "AutoApplyTest.ini").write_text(f"path={avd}\ntarget=android-35\n")
    (avd / "config.ini").write_text(
        f"AvdId=AutoApplyTest\navd.ini.displayname=AutoApplyTest\nimage.sysdir.1={IMAGE}/\n"
        "abi.type=x86_64\nhw.cpu.arch=x86_64\nhw.cpu.ncore=2\nhw.ramSize=2048\n"
        "hw.lcd.width=720\nhw.lcd.height=1440\nhw.lcd.density=320\n"
        "hw.keyboard=yes\ntarget=android-35\ntag.id=default\ndisk.dataPartition.size=2G\n"
    )
    # Dedicated server and emulator ports keep the test independent of attached phones.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        server_port = str(probe.getsockname()[1])
    console = 5584
    for port in (console, console + 1):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    env = dict(
        os.environ,
        ANDROID_HOME=str(SDK),
        ANDROID_SDK_ROOT=str(SDK),
        ANDROID_USER_HOME=str(home),
        ANDROID_EMULATOR_HOME=str(home),
        ANDROID_AVD_HOME=str(avds),
        ANDROID_SDK_HOME=str(work),
        ANDROID_ADB_SERVER_PORT=server_port,
        ADB_SERVER_SOCKET="tcp:127.0.0.1:" + server_port,
        ANDROID_EMULATOR_USE_SYSTEM_LIBS="0",
    )
    prefix = [str(adb), "-P", server_port]
    serial = "emulator-" + str(console)

    def device(*args, check=True):
        return subprocess.run(
            [*prefix, "-s", serial, *args],
            capture_output=True,
            timeout=30,
            check=check,
            env=env,
        ).stdout

    def shell(*args):
        return device("shell", *args).decode().strip()

    def ui():
        shell("uiautomator", "dump", "/data/local/tmp/autoapply-ui.xml")
        return ET.fromstring(shell("cat", "/data/local/tmp/autoapply-ui.xml"))

    def tap(node):
        import re

        x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds")))
        shell("input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))

    subprocess.run([*prefix, "start-server"], check=True, env=env)
    logfile = RUNTIME / "android-emulator.log"
    with logfile.open("wb") as log:
        process = subprocess.Popen(
            [
                str(emulator),
                "-avd",
                "AutoApplyTest",
                "-port",
                str(console),
                "-no-window",
                "-no-snapshot",
                "-no-audio",
                "-no-boot-anim",
                "-gpu",
                "swiftshader_indirect",
                "-camera-back",
                "none",
                "-camera-front",
                "none",
                "-no-metrics",
            ],
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"Emulator exited early. See {logfile}")
                if (
                    device(
                        "shell", "getprop", "sys.boot_completed", check=False
                    ).strip()
                    == b"1"
                ):
                    break
                time.sleep(2)
            else:
                raise RuntimeError(f"Emulator boot timed out. See {logfile}")
            shell("input", "keyevent", "KEYCODE_WAKEUP")
            shell("wm", "dismiss-keyguard")
            device("install", "-r", str(OUTPUT))
            shell("am", "start", "-W", "-n", ACTIVITY)
            screen = ui()
            assert screen.find(".//node[@text='Connect to your workspace']") is not None
            (ROOT / "evidence/android-connect.png").write_bytes(
                device("exec-out", "screencap", "-p")
            )
            button = screen.find(".//node[@text='Open dashboard']")
            if button is None:
                button = screen.find(".//node[@text='OPEN DASHBOARD']")
            tap(button)
            assert "Enter the full HTTPS" in ET.tostring(ui(), encoding="unicode")
            shell("input", "text", "https://phone.example.invalid")
            tap(ui().find(f".//node[@text='{button.get('text')}']"))
            # Browser/chooser handling is external to the APK. Verify the exact outgoing intent.
            time.sleep(1)
            activities = shell("dumpsys", "activity", "activities")
            assert "https://phone.example.invalid" in activities, activities[-1500:]
            browser = (
                shell(
                    "cmd",
                    "package",
                    "resolve-activity",
                    "--brief",
                    "-a",
                    "android.intent.action.VIEW",
                    "-d",
                    "https://phone.example.invalid",
                )
                .splitlines()[-1]
                .split("/")[0]
            )
            assert browser and browser != PACKAGE
            shell("am", "force-stop", browser)
            shell("am", "force-stop", PACKAGE)
            shell("am", "start", "-W", "-n", ACTIVITY)
            time.sleep(1)
            activities = shell("dumpsys", "activity", "activities")
            assert "https://phone.example.invalid" in activities
            assert any(
                "resumedactivity" in line.lower() and browser in line
                for line in activities.splitlines()
            )
            print(
                "PASS Android package install, native setup, invalid address, HTTPS handoff and saved-address relaunch."
            )
        finally:
            device("emu", "kill", check=False)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            subprocess.run([*prefix, "kill-server"], check=False, env=env)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=RUNTIME, ignore_cleanup_errors=True) as folder:
        check(Path(folder))
