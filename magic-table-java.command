#!/bin/bash
# Starts the Java app of Magic Table with a double click. Options go to the app unchanged.
# Works with the bash 3.2 that macOS ships.
# Neither may send cd elsewhere or hide a folder from a search.
unset CDPATH GLOBIGNORE
cd "$(dirname "$0")" || exit 1

# Also a JVM that exits by itself on Ctrl+C must end this file, without a message. A second signal
# is ignored, so that it cannot end the cleaning up after the first one.
on_signals() { trap "trap '' INT TERM HUP; exit 130" INT TERM HUP; }
on_signals

pause() { if [ -t 0 ]; then printf 'Press Return to close. '; read -r _; fi; }
stop() { echo "$1"; pause; exit 1; }

# The folder of the java on the PATH, behind all its links. It does not start it.
path_home() {
  local p l
  p=$(command -v java) || return 0
  while [ -L "$p" ]; do
    l=$(readlink "$p")
    case $l in /*) p=$l ;; *) p=$(dirname "$p")/$l ;; esac
  done
  p=$(cd -P "$(dirname "$p")" && pwd) && dirname "$p"
}

# Sets JAVA_HOME to the first JDK 21 in the places of tools/java_tests.py, and in their order.
# Without one, `found` has a line for each other Java. Only the files are read.
find_java() {
  local home v real seen='' LC_COLLATE=C
  found=''
  for home in "${JAVA_HOME:-}" "$(path_home)" \
    /opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home \
    /usr/local/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home \
    /Library/Java/JavaVirtualMachines/*/Contents/Home \
    "${HOME:-/dev/null}"/Library/Java/JavaVirtualMachines/*/Contents/Home \
    /usr/lib/jvm/*; do
    [ -n "$home" ] && [ -f "$home/release" ] || continue
    v=$(LC_ALL=C sed -n 's/^JAVA_VERSION="\([^"]*\)".*/\1/p' "$home/release" | head -n 1)
    [ -n "$v" ] || continue
    if [ "${v%%.*}" = 21 ]; then
      if [ -f "$home/bin/javac" ]; then
        case $home in /*) JAVA_HOME=$home ;; *) JAVA_HOME=$PWD/$home ;; esac
        return 0
      fi
      v="$v without a compiler"
    fi
    real=$(cd -P "$home" && pwd)
    case $seen in *"|$real|"*) continue ;; esac
    seen="$seen|$real|"
    found="${found}Found $v in $home
"
  done
  return 1
}

if ! find_java; then
  echo 'Magic Table needs a JDK 21, and none was found.'
  printf '%s' "$found"
  command -v brew >/dev/null 2>&1 || stop 'Install one from https://adoptium.net and open this file again.'
  printf 'Install it now with "brew install openjdk@21"? [y/N] '
  yes='' # read leaves it as it was when the input is closed
  read -r yes || true
  case $yes in
    y|Y|yes|YES|Yes) brew install openjdk@21 || { pause; exit 1; } ;;
    *) stop 'Nothing was installed.' ;;
  esac
  find_java || stop 'Java still was not found.'
fi

# The same rule as Engine.ready: the stamp is the SHA-256 of runtime.zip.
current() {
  local s=''
  read -r s 2>/dev/null <runtime/.stamp
  [ "$s" = "$mark" ]
}

failed() { stop 'The card data could not be unpacked. Is the disk full?'; }

# Also after Ctrl+C: an old runtime/ that was moved aside goes back, and the rest goes away.
clean_up() {
  if [ ! -e runtime ] && [ ! -L runtime ] && { [ -e "$tmp/old" ] || [ -L "$tmp/old" ]; }; then
    mv "$tmp/old" runtime
  fi
  rm -rf "$tmp"
}

unpack() {
  local new n=0
  echo 'Unpacking the card data (first run only, up to a minute)...'
  # The folder gets its name and its trap before it is there. No signal can come between them.
  tmp=$PWD/runtime.tmp-$$-$RANDOM
  # No second signal stops the cleaning up.
  trap "trap '' INT TERM HUP; clean_up" EXIT
  mkdir "$tmp" || failed
  # A name of its own, so that it can be told apart if mv puts it inside another runtime/.
  new=${tmp##*/}-new
  # exec, so that after a signal this file waits for jar itself before it removes the folder.
  mkdir "$tmp/$new" && (cd "$tmp/$new" && exec "$JAVA_HOME/bin/jar" xf ../../runtime.zip) &&
    echo "$mark" >"$tmp/$new/.stamp" && [ "$(cat "$tmp/$new/.stamp")" = "$mark" ] || failed
  # One start at a time changes runtime/. A lock that was left behind is taken after 10 seconds.
  # From taking it until it is given back, no signal ends this file, so none leaves it behind.
  until trap '' INT TERM HUP; mkdir runtime.tmp-lock 2>/dev/null || [ $n -ge 10 ]; do
    on_signals
    n=$((n + 1)); sleep 1
  done
  # Another program may have finished the same unpacking meanwhile. Then that one stays.
  if ! current; then
    if [ -e runtime ] || [ -L runtime ]; then mv runtime "$tmp/old"; fi
    if [ ! -e runtime ] && [ ! -L runtime ]; then mv "$tmp/$new" runtime; fi
    rm -rf "runtime/$new"
  fi
  rmdir runtime.tmp-lock 2>/dev/null
  on_signals
  current || failed
  clean_up
  trap - EXIT
}

if [ -f runtime.zip ]; then
  if command -v shasum >/dev/null 2>&1; then mark=$(shasum -a 256 <runtime.zip)
  else mark=$(sha256sum <runtime.zip); fi
  mark=${mark%% *}
  [ -n "$mark" ] || failed
  current || unpack
elif [ ! -d runtime/app ]; then
  stop 'runtime.zip is missing. Download the whole repository again.'
fi

echo 'Starting Magic Table. The first time, this can take a few minutes.'
export JAVA_HOME
export JAVA="$JAVA_HOME/bin/java"
[ $# -eq 0 ] || set -- --args="$*"
./gradlew -q --console=plain :app:run "$@" ||
  stop 'Magic Table could not be built. The lines above say why. The first start needs a network.'
