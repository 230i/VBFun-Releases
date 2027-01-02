#!/usr/bin/env bash
# Run on a fresh AVD, with no previous installation. Never clears application data.
set -eu -o pipefail
: "${API:?expected API level}"
[[ "$API" =~ ^(35|36|37)$ && "${VBFUN_DISPOSABLE_TEST:-}" == yes ]]
[[ "$(adb shell getprop ro.build.version.sdk | tr -d '\r')" == "$API" ]]
[[ "$(adb shell getprop ro.boot.qemu | tr -d '\r')" == 1 || "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" == 1 ]]
apk=${1:-app/build/outputs/apk/debug/app-debug.apk}
test -s "$apk"
pkg=com.vbfun.android.next.debug
if adb shell pm path "$pkg" | grep -q 'package:'; then
    echo "A fresh AVD is required"
    exit 1
fi
adb shell cmd connectivity airplane-mode enable
adb shell svc wifi disable
adb shell svc data disable
adb shell settings put system font_scale 1.0
adb shell input keyevent KEYCODE_WAKEUP
adb shell input keyevent 82
adb install --no-incremental -t "$apk"
sleep 3
script="$(dirname "$0")/tap_test.py"
timeout 360 /usr/bin/python3 -u "$script"

services=$(adb shell cmd package query-services --brief -a com.vivo.musicwidgetmix.support.service -p "$pkg" | tr -d '\r')
if [[ "$services" != *"No services found"* ]]; then echo "$services"; exit 1; fi
echo "OEM031 api=$API origin_disabled=ok"
