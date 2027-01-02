"""Disposable offline Android emulator only. No screenshots or app data are saved."""
import io
import os
import re
import subprocess
import time
from dataclasses import dataclass

from PIL import Image

PKG = "com.vbfun.android.next.debug"
COMPONENT = PKG + "/com.aritxonly.bdfun.TapFixtureActivity"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def adb(*args):
    return subprocess.run(["adb", *map(str, args)], check=True, stdout=subprocess.PIPE, timeout=30).stdout


def shell(*args):
    return adb("shell", *args).decode("utf-8", "replace").strip()


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    @property
    def bottom(self):
        return self.y + self.h


def parse_dump(text):
    density = re.search(r"QA31 density ([0-9.]+)", text)
    regions = {}
    for key, x, y, w, h in re.findall(r"QA31 region (\w+) (\d+) (\d+) (\d+) (\d+)", text):
        regions[key] = Rect(*map(int, (x, y, w, h)))
    line = re.search(r"QA31 events[^\S\n]*([a-z0-9,-]*)", text)
    if density and line and all(k in regions for k in ("home", "comment", "thread")):
        return float(density[1]), regions, line[1].split(",") if line[1] else []


def snapshot():
    for target in (COMPONENT, "top"):
        result = parse_dump(shell("dumpsys", "activity", target))
        if result:
            return result


def launch(large):
    shell("am", "force-stop", PKG)
    out = shell("am", "start", "-W", "-n", COMPONENT, "--ez", "disposable", "true",
                "--ez", "large", str(large).lower())
    require("Status: ok" in out, "Fixture launch failed: " + out[:512])
    for _ in range(30):
        state = snapshot()
        if state:
            time.sleep(0.8)
            if snapshot() == state:
                return state
        time.sleep(0.5)
    logs = shell("logcat", "-d", "-b", "crash", "-t", "100", "-s", "AndroidRuntime:E")
    details = [s.partition("AndroidRuntime: ")[-1] for s in logs.splitlines()
               if any(tag in s for tag in ("Caused by:", "Exception:", "at com.aritxonly."))]
    print("CRASH031", *details[:10], sep="\n", flush=True)
    raise RuntimeError("Fixture did not return a stable dump")


def text_bands(image, x, width, top, bottom, dp):
    # Look for actual ink at the first two Chinese characters, ignoring the blank
    # background. This also works if Android chooses a different typeface or theme.
    foreground = []
    pixels = image.load()
    for y in range(top, bottom):
        base = pixels[x - dp(3), y]
        count = sum(abs(pixels[i, y] - base) > 38 for i in range(x, x + width))
        if count >= 2:
            if foreground and y - foreground[-1][1] <= dp(2):
                foreground[-1][1] = y
            else:
                foreground.append([y, y])
    return [(a, b) for a, b in foreground if b - a >= dp(4)]


@dataclass(frozen=True)
class Tap:
    name: str
    x: int
    y: int
    expected: str
    hold: bool = False


def plan(large, density, regions, image):
    dp = lambda n: int(n * density + 0.5)
    mode = "large" if large else "grid"
    h = regions["home"]
    require(abs(h.w - dp(360 if large else 180)) <= 1, "Unexpected width " + str(h))
    top = h.bottom - dp(4 if large else 2) - dp(22 if large else 18)
    bottom = h.bottom - dp(4 if large else 2)
    cy = (top + bottom) // 2
    x = h.x + dp(2) + dp(6)
    title_last = top - dp(4) - 1
    # The card has an intentional 2dp inset on the left of the owner.
    home = [
        ("cover", h.x + h.w // 2, h.y + dp(40), "open"),
        ("title", x, title_last - dp(8), "open"),
        ("title-last-pixel", x, title_last, "open"),
        ("title-gap", x, title_last + dp(2), "open"),
        ("owner-left-inset", h.x + 1, cy, "open"),
        ("owner", x, cy, "space-404"),
        ("owner-top", x, cy - dp(6) if large else top + 1, "space-404"),
        ("owner-bottom", x, cy + dp(6) if large else bottom - 2, "space-404"),
        ("owner-right-gap", h.x + dp(17), cy, "open"),
        ("owner-right-blank", h.x + h.w // 2, cy, "open"),
        ("more", h.x + h.w - dp(11 if large else 10), cy, "more"),
        ("blank-hold", h.x + h.w // 2, cy, "long", True),
    ]
    taps = [Tap(mode + "." + key, *args) for key, *args in home]
    if large:
        return taps
    for row, mid in (("comment", 101), ("thread", 202)):
        r = regions[row]
        x0 = r.x + dp(12) + dp(32) + dp(9)
        lines = text_bands(image, x0, dp(24), r.y + dp(5), r.y + dp(68), dp)
        require(len(lines) >= 2, f"{row}: missing name/body text, bands={lines}")
        author = sum(lines[0]) // 2
        body = sum(lines[1]) // 2
        require(dp(13) <= body - author <= dp(35), f"{row}: bad line spacing {lines}")
        print("BANDS031", row, lines, flush=True)
        reply = row + "-reply"
        space = f"space-{mid}"
        footer = r.y + regions["thread"].h - dp(22)
        points = [
            ("avatar", r.x + dp(28), r.y + dp(26), space),
            ("left-blank", r.x + dp(1), author, reply),
            ("before-name", x0 - 1, author, reply),
            ("name", x0 + dp(6), author, space),
            ("name-upper", x0 + dp(6), lines[0][0] - dp(1), space),
            ("name-lower", x0 + dp(6), lines[0][1] + dp(1), space),
            ("after-name", x0 + dp(26), author, reply),
            ("level", x0 + dp(39), author, reply),
            ("right-blank", r.x + r.w * 3 // 4, author, reply),
            ("body-first-edge", x0 + dp(6), lines[1][0] + 1, reply),
            ("body", x0 + dp(7), body, reply),
            ("more", r.x + r.w - dp(24), footer, row + "-more"),
            ("body-hold", x0 + dp(7), body, row + "-long", True),
        ]
        if row == "comment":
            # The first four full-width characters precede a space and @丙丁.
            points.append(("mention", x0 + dp(85), body, "space-303"))
        taps += [Tap(row + "." + key, *args) for key, *args in points]
    row = regions["comment"]
    x0 = row.x + dp(12) + dp(32) + dp(9) + dp(10)
    lines = text_bands(image, x0, dp(28), row.bottom - dp(49), row.bottom - dp(18), dp)
    require(len(lines) == 1, "Cannot locate preview " + str(lines))
    y = sum(lines[0]) // 2
    # "子乙：回复正文": 13.85sp full-width characters. The colon is outside the link.
    taps += [
        Tap("preview.name", x0 + dp(7), y, "space-202"),
        Tap("preview.colon", x0 + dp(34), y, "preview-2"),
        Tap("preview.first-char", x0 + dp(46), y, "preview-2"),
        Tap("preview.body", x0 + dp(65), y, "preview-2"),
        Tap("preview.blank", row.x + row.w * 3 // 4, y, "preview-2"),
        Tap("preview.hold", x0 + dp(65), y, "preview-long", True),
    ]
    return taps


def check_inputs(taps, state):
    density, regions, events = state
    require(not events, "Unexpected input before first tap")
    errors = []
    for tap in taps:
        x, y = tap.x, tap.y
        if tap.hold:
            shell("input", "touchscreen", "swipe", x, y, x, y, 850)
        else:
            shell("input", "touchscreen", "tap", x, y)
        # Always require exactly one callback. A lost event or a second callback
        # must not be counted as a successful negative test.
        for attempt in range(7):
            time.sleep(0.2)
            after = snapshot()
            if after and len(after[2]) >= len(events) + 2:
                break
        require(after and after[:2] == (density, regions), "Layout changed at " + tap.name)
        require(after[2][:len(events)] == events, "Event history changed at " + tap.name)
        delta = after[2][len(events):]
        events = after[2]
        ok = delta == ["down", tap.expected]
        print("TAP031", "PASS" if ok else "FAIL", tap.name, (x, y), "expected=" + tap.expected,
              "got=" + ",".join(delta), flush=True)
        if not ok:
            errors.append(tap.name)
    return errors


def run():
    require(os.getenv("VBFUN_DISPOSABLE_TEST") == "yes", "Disposable emulator opt-in is required")
    require(any(shell("getprop", prop) == "1" for prop in ("ro.boot.qemu", "ro.kernel.qemu")), "Not an emulator")
    api = shell("getprop", "ro.build.version.sdk")
    require(api in ("35", "36", "37") and api == os.getenv("API", api), "Unexpected API")
    require(shell("getprop", "ro.hardware") in ("ranchu", "goldfish"), "Unexpected hardware")
    require(shell("pm", "path", PKG).startswith("package:"), "Debug APK is missing")
    require("versionName=0.38-debug" in shell("dumpsys", "package", PKG).split(), "Expected 0.38 debug build")
    require(shell("settings", "get", "global", "airplane_mode_on") == "1", "Airplane mode is required")
    require(shell("settings", "get", "global", "wifi_on") in ("0", "3"), "Wi-Fi is enabled")
    connectivity = shell("dumpsys", "connectivity")
    active = re.search(r"Active default network:\s*(\S+)", connectivity, re.IGNORECASE)
    if active:
        require(active[1].lower() in ("none", "null", "0"), "Active default network detected")
    else:
        require(not re.search(r"^default\s", shell("ip", "route", "show", "table", "all"), re.M),
                "Active network route detected")
    total, errors = 0, []
    try:
        for large in (False, True):
            state = launch(large)
            print("FIXTURE031", "API", api, "large", large, state[:2], flush=True)
            image = Image.open(io.BytesIO(adb("exec-out", "screencap", "-p"))).convert("L")
            taps = plan(large, state[0], state[1], image)
            errors.extend(check_inputs(taps, state))
            total += len(taps)
    finally:
        shell("am", "force-stop", PKG)
    print("SUMMARY031", "API", api, "attempted", total, "failed", len(errors), errors, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            print(f"- Android API {api} · 触控回归 {total - len(errors)}/{total} · "
                  f"失败 {', '.join(errors) or '无'}", file=out)
    require(not errors, "Unexpected tap targets: " + ", ".join(errors))


if __name__ == "__main__":
    run()
