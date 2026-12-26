#!/usr/bin/env python3
"""Finds a JDK 21 and runs the Java tests with it.   python3 tools/java_tests.py"""

import glob, os, re, shutil, subprocess

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Only this one: the build asks Gradle for exactly 21, and it is the oldest players may have.
WANTED = '21'
_HOMEBREW = 'opt/openjdk@21/libexec/openjdk.jdk/Contents/Home'
_MACOS = '/Library/Java/JavaVirtualMachines/*/Contents/Home'


def version(home: str) -> str:
    """JAVA_VERSION from home/release, such as '18.0.1.1'. '' if there is none."""
    try:
        with open(os.path.join(home, 'release'), encoding='utf-8', errors='replace') as f:
            m = re.search(r'(?m)^JAVA_VERSION="([^"]*)"', f.read())
    except OSError:
        return ''
    return m[1] if m else ''


def places(env: dict) -> list:
    """(where, home) for every place to look, in order. It does not say whether a JDK is there."""

    def matches(pattern):
        return sorted(glob.glob(pattern), key=lambda p: p.split('/'))

    found = []
    if env.get('JAVA_HOME'):
        found.append(('JAVA_HOME', env['JAVA_HOME']))
    java = shutil.which('java', path=env.get('PATH', ''))
    if java:
        found.append(('PATH', os.path.dirname(os.path.dirname(os.path.realpath(java)))))
    # Not /usr/libexec/java_home: asked for 21, it can answer with an older one and exit 0.
    installed = [f'/opt/homebrew/{_HOMEBREW}', f'/usr/local/{_HOMEBREW}'] + matches(_MACOS)
    if env.get('HOME'):
        installed += matches(glob.escape(env['HOME']) + _MACOS)
    installed += matches('/usr/lib/jvm/*')
    return found + [('installed', home) for home in installed]


def _has_javac(home):
    return os.path.isfile(os.path.join(home, 'bin', 'javac'))


def _wanted(home):
    return version(home).split('.')[0] == WANTED


def find(found: list) -> str:
    """The first home in a list from places() that is a JDK 21, or ''."""
    return next((home for _, home in found if _wanted(home) and _has_javac(home)), '')


def missing(found: list) -> str:
    """The message for when there is no JDK 21, for the same list."""
    seen, lines = set(), []
    for where, home in found:
        real, v = os.path.realpath(home), version(home)
        if v and real not in seen:
            seen.add(real)
            if _wanted(home) and not _has_javac(home):
                v += ' without javac'
            lines.append(f'  {v} in {home} ({where})')
    if lines:
        head = ['java: make verify needs a JDK 21. Found only:'] + lines
    else:
        head = ['java: make verify needs a JDK 21, and no Java was found.']
    return '\n'.join(
        head
        + [
            'Install a JDK 21, set JAVA_HOME to it and run make verify again.',
            'On a Mac with Homebrew:',
            '  brew install openjdk@21',
            '  export JAVA_HOME="$(brew --prefix openjdk@21)/libexec/openjdk.jdk/Contents/Home"',
            'On Ubuntu:',
            '  sudo apt install openjdk-21-jdk',
        ]
    )


def main() -> int:
    """Run the Java tests. The exit code."""
    found = places(dict(os.environ))
    home = find(found)
    if not home:
        print(missing(found))
        return 1
    given = os.environ.get('JAVA_HOME')
    if given and os.path.realpath(given) != os.path.realpath(home):
        print(f'java: JAVA_HOME is not a JDK 21, so the tests use {home}', flush=True)
    command = ['./gradlew', '-q', '--console=plain', 'test']
    return 1 if subprocess.call(command, cwd=H, env=dict(os.environ, JAVA_HOME=home)) else 0


if __name__ == '__main__':
    raise SystemExit(main())
