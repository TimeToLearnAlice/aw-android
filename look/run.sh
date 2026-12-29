#!/bin/bash
# One emulator job: the project's own test suites, or a tour of the app with pictures.
mkdir -p out; what=$1; status=0
case $what in
  look) CHROME=1 python3 look/look.py out mobile/build/outputs/apk/standard/debug/mobile-standard-debug.apk || status=$?;;
  hold) HOLD=1 python3 look/look.py out mobile/build/outputs/apk/standard/debug/mobile-standard-debug.apk || status=$?;;
  upgrade) UPGRADE=/tmp/new.apk python3 look/look.py out /tmp/old.apk || status=$?;;
  updates) for i in 1 2 3; do adb uninstall net.activitywatch.android.debug >/dev/null 2>&1; echo "=== update $i"; ONLY=1 UPGRADE=/tmp/new.apk timeout 420 python3 look/look.py out/$i /tmp/old.apk || status=$?; done; grep -h 'KEPT\|^LOST\|^changed' out/*/log.txt;;
  smoke) bash scripts/smoke-release-variant.sh mobile/build/outputs/apk/standard/release/mobile-standard-release-unsigned.apk 2>&1 | tee out/smoke.txt; status=${PIPESTATUS[0]}; cp mobile/build/release-smoke-logcat* out/ 2>/dev/null;;
  *) make $what 2>&1 | tee out/log.txt; status=${PIPESTATUS[0]}; find mobile/build/outputs/androidTest-results -name 'TEST-*.xml' -exec cp {} out/ \; ; adb logcat -d > out/logcat.txt;;
esac
exit $status
