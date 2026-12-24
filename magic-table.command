#!/bin/bash
# Opens Magic Table in your browser, with a menu to set up games.
cd "$(dirname "$0")" || exit 1
. tools/mac-launch.sh
command -v python3 >/dev/null 2>&1 || { echo 'This needs Python 3. Install it with: xcode-select --install'; pause; exit 1; }
need_java
if find_lms; then "$LMS" server start || true; fi
python3 app.py || { pause; exit 1; }
