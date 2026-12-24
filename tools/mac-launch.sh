# Shared by practice-run.command and mirror-test.command. Works with the bash 3.2 that macOS ships.
# Sets JAVA and MODEL, and tries to have the model loaded in LM Studio.

pause() { if [ -t 0 ]; then printf 'Press Return to close. '; read -r _; fi; }

java_ok() {
  [ -n "$1" ] || return 1
  "$1" -version >/dev/null 2>&1 || return 1
  local v
  v=$("$1" -version 2>&1 | sed -n 's/.*version "\([0-9][0-9]*\).*/\1/p' | head -n 1)
  [ -n "$v" ] && [ "$v" -ge 21 ]
}

find_java() {
  local c home
  if java_ok "${JAVA:-}"; then return 0; fi
  home=$(/usr/libexec/java_home -v 21+ 2>/dev/null || true)
  for c in "${home:+$home/bin/java}" "${JAVA_HOME:+$JAVA_HOME/bin/java}" \
           /opt/homebrew/opt/openjdk*/bin/java /usr/local/opt/openjdk*/bin/java \
           "$(command -v java 2>/dev/null || true)"; do
    if java_ok "$c"; then JAVA=$c; return 0; fi
  done
  return 1
}

need_java() {
  local yes=''
  if ! find_java; then
    echo 'This needs Java 21 or newer, and none was found.'
    if ! command -v brew >/dev/null 2>&1; then
      echo 'Install it from https://adoptium.net and run this again.'; pause; exit 1
    fi
    printf 'Install it now with "brew install openjdk@21"? [y/N] '
    read -r yes || true
    case "$yes" in
      y|Y|yes|YES|Yes) brew install openjdk@21 || { pause; exit 1; } ;;
      *) echo 'Nothing was installed.'; pause; exit 1 ;;
    esac
    find_java || { echo 'Java still was not found.'; pause; exit 1; }
  fi
  export JAVA
}

find_lms() {
  local c
  for c in "$(command -v lms 2>/dev/null || true)" "$HOME/.lmstudio/bin/lms" "$HOME/.cache/lm-studio/bin/lms"; do
    if [ -n "$c" ] && [ -x "$c" ]; then LMS=$c; return 0; fi
  done
  return 1
}

# If any of this fails, play.py still looks for a running server and explains what is missing.
start_model() {
  if find_lms; then
    "$LMS" server start || true
    if "$LMS" ps 2>/dev/null | grep -qiF -- "$MODEL"; then
      echo "$MODEL is already loaded."
    else
      "$LMS" load "$MODEL" --context-length 16384 -y || echo "LM Studio could not load $MODEL. Trying whatever is running."
    fi
  else
    echo 'The LM Studio command line tool was not found. Trying whatever model server is running.'
  fi
}

prepare() {
  MODEL=${1:-gemma-3-4b}
  command -v python3 >/dev/null 2>&1 || { echo 'This needs Python 3. Install it with: xcode-select --install'; pause; exit 1; }
  need_java
  start_model
}
