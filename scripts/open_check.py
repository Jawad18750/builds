"""Opens a release APK on the device that is connected and walks it, as a person would.

    CFG_LOOK='["label", "label"]' python3 scripts/open_check.py <apk> <package>

Each label is waited for on the screen, by what a screen reader is told or by its text; all but
the last are tapped. An app whose content does not open never shows them. Labels are never
printed: the log is public. Fails when one does not come, or when the app has gone.
"""
import json
import os
import re
import subprocess
import sys
import time

WAIT = int(os.environ.get("OPEN_CHECK_WAIT", "240"))
apk, package = sys.argv[1:3]
labels = json.loads(os.environ["CFG_LOOK"])


def adb(*args, check=True):
    done = subprocess.run(["adb", *args], capture_output=True, timeout=180)
    if check and done.returncode:
        sys.exit("::error::adb %s failed: %s" % (args[0], done.stderr.decode(errors="replace")[-300:]))
    return done.stdout.decode(errors="replace")


def shell(*args, check=False):
    return adb("shell", *args, check=check)


def screen():
    """(what is said or written, its middle) of everything on the screen; none while it moves."""
    shell("rm", "-f", "/sdcard/look.xml")
    shell("uiautomator", "dump", "/sdcard/look.xml")
    out = []
    for node in re.findall(r"<node [^>]*>", shell("cat", "/sdcard/look.xml")):
        at = re.search(r'bounds="\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]"', node)
        x0, y0, x1, y1 = map(int, at.groups())
        for key in ("content-desc", "text"):
            said = re.search(key + r'="([^"]*)"', node).group(1)
            if said:
                out.append((said, ((x0 + x1) // 2, (y0 + y1) // 2)))
    return out


def crashed():
    return "FATAL EXCEPTION" in shell("logcat", "-d", "-b", "crash") or not shell("pidof", package).strip()


print("chips:", shell("getprop", "ro.product.cpu.abilist").strip())
adb("install", "-r", apk)
shell("logcat", "-c")
activity = shell("cmd", "package", "resolve-activity", "--brief", "-c", "android.intent.category.LAUNCHER", package).split()[-1]
shell("am", "start", "-W", "-n", activity)
for i, label in enumerate(labels, 1):
    began = time.time()
    found = None
    while found is None and time.time() - began < WAIT:
        time.sleep(2)
        if crashed():
            trace = shell("logcat", "-d", "-b", "crash")
            print("\n".join(trace.splitlines()[:60]))
            sys.exit("::error::the app has gone (step %d)" % i)
        found = next((middle for said, middle in screen() if label in said), None)
    if found is None:
        sys.exit("::error::step %d of %d did not come within %d seconds" % (i, len(labels), WAIT))
    print("step %d of %d after %d seconds" % (i, len(labels), time.time() - began), flush=True)
    if i < len(labels):
        shell("input", "tap", str(found[0]), str(found[1]))
time.sleep(5)
if crashed():
    sys.exit("::error::the app has gone after the last step")
print("opened, and still running")
