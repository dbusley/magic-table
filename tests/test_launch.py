"""magic-table-java.command, on stand-ins for Java, jar, brew and gradlew (spec 055). No Java runs."""

import os, pty, re, shutil, signal, subprocess, sys, tempfile, time, unittest, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import runtime

NAME = 'magic-table-java.command'
# Not what else is on the PATH of whoever runs the tests.
SYSTEM = '/usr/bin:/bin:/usr/sbin:/sbin'
SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
# Waits for a signal, in short sleeps: one that comes before a sleep has started still ends it.
NAP = 'nap() { n=0; while [ $n -lt 600 ]; do sleep 0.05; n=$((n + 1)); done; }\n'
HOMEBREW = 'opt/openjdk@21/libexec/openjdk.jdk/Contents/Home'
MACOS = 'Java/JavaVirtualMachines/{}/Contents/Home'
FILES = {'app/a.class': 'one', 'lib/x.jar': 'two', 'res/r.txt': 'three'}
UNPACKING = 'Unpacking the card data (first run only, up to a minute)...'
STARTING = 'Starting Magic Table. The first time, this can take a few minutes.'
NO_JAVA = 'Magic Table needs a JDK 21, and none was found.'
ADOPTIUM = 'Install one from https://adoptium.net and open this file again.'
ASK = 'Install it now with "brew install openjdk@21"? [y/N] '
NO_ZIP = 'runtime.zip is missing. Download the whole repository again.'
NOT_UNPACKED = 'The card data could not be unpacked. Is the disk full?'
NOT_BUILT = 'Magic Table could not be built. The lines above say why. The first start needs a network.'


def which(name):
    return shutil.which(name, path=SYSTEM)


def signals():
    """As in a terminal. In the background SIGINT comes ignored, and under nohup SIGHUP."""
    for s in SIGNALS:
        signal.signal(s, signal.SIG_DFL)


def write(path, text, run=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    if run:
        os.chmod(path, 0o755)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


class Launch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = os.path.realpath(tmp.name)
        self.folder = self.at('my \'magic\' $HOME "table" `x`')
        self.runtime = os.path.join(self.folder, 'runtime')
        self.out, self.java_ran, self.brewed = self.at('gradlew.log'), self.at('java'), self.at('brew')
        self.tools, self.fixed = self.at('tools'), self.at('fixed')
        # Only these are on the PATH, so no Java and no brew of this computer is found.
        for tool in 'dirname readlink sed head shasum mv rm cat mkdir rmdir sleep ln'.split():
            self.tool(tool, f'exec "{which(tool)}" "$@"')
        self.env = dict(
            PATH=self.tools,
            HOME=self.at('home'),
            OUT=self.out,
            PY=sys.executable,
            JAR='',
            MARK=self.at('mark'),
        )
        with open(os.path.join(ROOT, NAME), encoding='utf-8') as f:
            text = f.read()
        for was, now in (
            (f' /opt/homebrew/{HOMEBREW}', f' {self.fixed}/homebrew/{HOMEBREW}'),
            (f' /usr/local/{HOMEBREW}', f' {self.fixed}/local/{HOMEBREW}'),
            (' /Library/Java/', f' {self.fixed}/Library/Java/'),
            (' /usr/lib/jvm/', f' {self.fixed}/jvm/'),
        ):
            self.assertEqual(text.count(was), 1, was)
            text = text.replace(was, now)
        self.script = os.path.join(self.folder, NAME)
        write(self.script, text, run=True)
        write(
            os.path.join(self.folder, 'gradlew'),
            '#!/bin/sh\n' + NAP + 'printf \'%s\\n\' "$PWD" "$JAVA_HOME" "$JAVA" "$@" >"$OUT"\n'
            '[ "$GRADLE" != hang ] || { trap \'exit 130\' INT TERM HUP; echo >"$MARK"; nap; }\n'
            'exit ${GRADLE:-0}\n',
            run=True,
        )
        self.zip = os.path.join(self.folder, 'runtime.zip')
        with zipfile.ZipFile(self.zip, 'w') as z:
            for name, content in FILES.items():
                z.writestr(name, content)

    def at(self, *parts):
        return os.path.join(self.base, *parts)

    def tool(self, name, script):
        write(os.path.join(self.tools, name), f'#!/bin/sh\n{script}\n', run=True)

    def jdk(self, home, version='21.0.2', javac=True):
        shutil.rmtree(home, ignore_errors=True)
        write(os.path.join(home, 'release'), f'OS_NAME="x"\nJAVA_VERSION="{version}"\n')
        write(os.path.join(home, 'bin', 'java'), f'#!/bin/sh\necho >"{self.java_ran}"\n', run=True)
        if javac:
            write(os.path.join(home, 'bin', 'javac'), '#!/bin/sh\n', run=True)
        # What jar xf ARCHIVE does, or one of the ways it can end.
        jar = NAP + """unzip() { "$PY" -I -m zipfile -e "$1" .; }
case $JAR in
fail) echo part >part; exit 1 ;;
full) unzip "$2"; ln -s /dev/null .stamp ;;
hang) echo part >part; here=$PWD
    # Like a JVM, it takes a moment to end, and its folder has to be there until then.
    trap 'sleep 0.2; [ -d "$here" ] || echo >"$MARK.early"; exit 130' INT TERM HUP
    echo >"$MARK"; nap ;;
both) echo >"$MARK.$$"; while [ "$(echo "$MARK".* | wc -w)" -lt 2 ]; do sleep 0.05; done; unzip "$2" ;;
other) unzip "$2"; mkdir -p ../../runtime; cp -R . ../../runtime; echo theirs >../../runtime/theirs
    "$PY" -I -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$2" >../../runtime/.stamp ;;
*) unzip "$2" ;;
esac"""
        write(os.path.join(home, 'bin', 'jar'), f'#!/bin/sh\n{jar}\n', run=True)
        return home

    def installed(self):
        return self.jdk(f'{self.fixed}/homebrew/{HOMEBREW}')

    def start(self, *args, **more):
        """The file started, as the leader of its own group, which a signal of a test reaches."""
        given = dict(
            cwd=self.base,
            env=self.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding='utf-8',
            start_new_session=True,
            preexec_fn=signals,
        )
        given.update(more)
        p = subprocess.Popen(['/bin/bash', self.script, *args], **given)
        self.addCleanup(self.end, p)
        return p

    def end(self, p):
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
        p.communicate()

    def run_it(self, *args, answer='', **env):
        if os.path.exists(self.out):
            os.remove(self.out)
        p = self.start(*args, env=dict(self.env, **env), stdin=subprocess.PIPE)
        said = p.communicate(answer, timeout=60)[0]
        return p.returncode, said.splitlines()

    def started(self):
        """What gradlew was given: its folder, JAVA_HOME, JAVA and the arguments. None if not run."""
        return read(self.out).splitlines() if os.path.exists(self.out) else None

    def old_runtime(self, folder=None):
        folder = folder or self.runtime
        write(os.path.join(folder, '.stamp'), 'old\n')
        write(os.path.join(folder, 'app', 'mine'), 'mine')

    def tree(self, folder):
        found = {}
        for at, _, files in os.walk(folder):
            for f in files:
                found[os.path.relpath(os.path.join(at, f), folder)] = read(os.path.join(at, f))
        return found

    def assert_unpacked(self):
        tree = self.tree(self.runtime)
        stamp = tree.pop('.stamp')
        self.assertEqual(tree, {os.path.normpath(f): x for f, x in FILES.items()})
        # runtime.py accepts it as it is: it would replace a folder it does not accept.
        write(os.path.join(self.runtime, 'kept'), '')
        runtime.unpack(self.zip, self.runtime)
        self.assertTrue(os.path.exists(os.path.join(self.runtime, 'kept')))
        self.assertRegex(stamp, r'^[0-9a-f]{64}\n$')
        os.remove(os.path.join(self.runtime, 'kept'))

    def leftovers(self):
        return [x for x in os.listdir(self.folder) if x.startswith('runtime.tmp-')]

    def assert_no_leftovers(self):
        self.assertEqual(self.leftovers(), [])

    def assert_no_leftovers_but_the_lock(self):
        self.assertEqual(self.leftovers(), ['runtime.tmp-lock'])

    def wait_for(self, path):
        end = time.monotonic() + 20
        while not os.path.exists(path):
            self.assertLess(time.monotonic(), end, path)
            time.sleep(0.01)

    def interrupted(self, sig=signal.SIGINT, **env):
        """Send a signal to every program of the terminal, once MARK says it is time."""
        if os.path.exists(self.at('mark')):
            os.remove(self.at('mark'))
        p = self.start(env=dict(self.env, **env))
        self.wait_for(self.at('mark'))
        os.killpg(p.pid, sig)
        said = p.communicate(timeout=20)[0].splitlines()
        # bash itself names a signal that ended a program of its own.
        return p.returncode, [x for x in said if not re.search('Terminated|Hangup', x)]

    def test_finds_java(self):
        self.old_runtime()
        os.remove(self.zip)
        given = self.at('given')
        linked = self.at('linked')
        # The java on the PATH, behind a relative and an absolute link.
        path = self.at('path')
        os.makedirs(os.path.join(path, 'bin'))
        os.symlink(os.path.join(linked, 'bin', 'java'), self.at('middle'))
        os.symlink('../../middle', os.path.join(path, 'bin', 'java'))
        self.env['PATH'] = os.path.join(path, 'bin') + os.pathsep + self.tools
        places = [
            given,
            linked,
            f'{self.fixed}/homebrew/{HOMEBREW}',
            f'{self.fixed}/local/{HOMEBREW}',
            f'{self.fixed}/Library/' + MACOS.format('a.jdk'),
            f'{self.fixed}/Library/' + MACOS.format('b.jdk'),
            self.at('home', 'Library', MACOS.format('c.jdk')),
            f'{self.fixed}/jvm/d',
        ]
        for home in places:
            self.jdk(home)
        for i, home in enumerate(places):
            code, said = self.run_it(JAVA_HOME=given, JAVA='/old/java')
            self.assertEqual((code, said), (0, [STARTING]), home)
            self.assertEqual(self.started()[1:3], [home, home + '/bin/java'], i)
            # The next one is found when this one will not do.
            if i % 3 == 0:
                self.jdk(home, version='17.0.2')
            elif i % 3 == 1:
                self.jdk(home, javac=False)
            else:
                self.jdk(home, version='22')
        code, said = self.run_it(JAVA_HOME=given)
        self.assertEqual((code, said[0]), (1, NO_JAVA))
        # The folder with the java on the PATH may be a link of its own.
        home = self.jdk(linked)
        os.symlink(os.path.join(home, 'bin'), self.at('bin'))
        self.env['PATH'] = self.at('bin') + os.pathsep + self.tools
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(self.started()[1], home)
        # A JAVA_HOME from where this file is, which jar is started from another folder than.
        relative = os.path.relpath(home, self.folder)
        shutil.rmtree(self.runtime)
        with zipfile.ZipFile(self.zip, 'w') as z:
            z.writestr('app/a.class', 'one')
        self.assertEqual(self.run_it(JAVA_HOME=relative)[0], 0)
        self.assertEqual(self.started()[1], os.path.join(self.folder, relative))
        self.assertFalse(os.path.exists(self.java_ran), 'a java was started')

    def test_unpacks(self):
        self.installed()
        self.assertEqual(self.run_it(), (0, [UNPACKING, STARTING]))
        self.assert_unpacked()
        write(os.path.join(self.runtime, 'kept'), '')
        self.assertEqual(self.run_it(), (0, [STARTING]), 'the stamp fits')
        self.assertIn('kept', os.listdir(self.runtime))
        self.old_runtime()
        self.assertEqual(self.run_it(), (0, [UNPACKING, STARTING]), 'another stamp')
        self.assert_unpacked()
        self.assert_no_leftovers()

        # Without shasum, the sum comes from sha256sum.
        shutil.rmtree(self.runtime)
        sha = f'exec "{which("shasum")}" -a 256'
        os.remove(os.path.join(self.tools, 'shasum'))
        self.tool('sha256sum', sha)
        self.assertEqual(self.run_it()[0], 0)
        self.assert_unpacked()
        os.remove(os.path.join(self.tools, 'sha256sum'))
        # With neither there is no sum, and no stamp must not pass for one.
        shutil.rmtree(self.runtime)
        write(os.path.join(self.runtime, 'app', 'mine'), 'mine')
        code, said = self.run_it()
        self.assertEqual((code, said[-1], self.started()), (1, NOT_UNPACKED, None))
        self.tool('shasum', f'exec "{which("shasum")}" "$@"')

        # A runtime that is a link is replaced, as by runtime.py. What it points at stays.
        elsewhere = self.at('elsewhere')
        for target in (elsewhere, self.at('nowhere')):
            shutil.rmtree(self.runtime)
            if target == elsewhere:
                self.old_runtime(elsewhere)
            os.symlink(target, self.runtime)
            self.assertEqual(self.run_it()[0], 0)
            self.assertFalse(os.path.islink(self.runtime))
            self.assert_unpacked()
        self.assertEqual(self.tree(elsewhere), {'.stamp': 'old\n', os.path.join('app', 'mine'): 'mine'})
        self.assert_no_leftovers()

        # When it fails, the old one is as it was.
        shutil.rmtree(self.runtime)
        self.old_runtime()
        was = self.tree(self.runtime)
        code, said = self.run_it(JAR='fail')
        self.assertEqual((code, said, self.started()), (1, [UNPACKING, NOT_UNPACKED], None))
        self.assertEqual(self.tree(self.runtime), was)
        self.assert_no_leftovers()

        # The same when the stamp cannot be written, as on a full disk.
        self.assertEqual(self.run_it(JAR='full'), (1, [UNPACKING, NOT_UNPACKED]))
        self.assertEqual(self.tree(self.runtime), was)
        self.assert_no_leftovers()

        # The same for Ctrl+C, SIGTERM and a closed window.
        for sig in SIGNALS:
            self.assertEqual(self.interrupted(sig, JAR='hang'), (130, [UNPACKING]), sig)
            self.assertIsNone(self.started())
            self.assertFalse(os.path.exists(self.at('mark.early')), 'it did not wait for jar')
        self.assertEqual(self.tree(self.runtime), was)
        self.assert_no_leftovers()

        # The new one cannot be moved into place: the old one goes back.
        mv = f'exec "{which("mv")}" "$@"'
        self.tool('mv', f'case $1 in *-new) exit 1 ;; esac\n{mv}')
        self.assertEqual(self.run_it(), (1, [UNPACKING, NOT_UNPACKED]))
        self.assertEqual(self.tree(self.runtime), was)
        self.assert_no_leftovers()
        # A signal between the two moves is dropped, so both are done.
        kills = 'kill -INT $PPID; kill -TERM $PPID; kill -HUP $PPID'
        self.tool('mv', f'case $2 in */old) "{which("mv")}" "$@"; {kills}; exit 0 ;; esac\n{mv}')
        self.assertEqual(self.run_it()[0], 0)
        self.assert_unpacked()
        # Another program puts its folder there at the last moment: theirs stays, ours goes.
        self.old_runtime()
        theirs = f'case $1 in *-new) mkdir runtime; cp -R "$1"/. runtime; echo >runtime/theirs ;; esac'
        self.tool('cp', f'exec "{which("cp")}" "$@"')
        self.tool('mv', f'{theirs}\n{mv}')
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual([x for x in os.listdir(self.runtime) if x.startswith('runtime.tmp-')], [])
        self.assertIn('theirs', os.listdir(self.runtime))
        # A link that leads nowhere goes back too.
        shutil.rmtree(self.runtime)
        os.symlink('nowhere', self.runtime)
        self.tool('mv', f'case $1 in *-new) exit 1 ;; esac\n{mv}')
        self.assertEqual(self.run_it()[0], 1)
        self.assertEqual(os.readlink(self.runtime), 'nowhere')
        os.remove(self.runtime)
        self.assert_no_leftovers()
        self.tool('mv', mv)

        # Another program finished the same unpacking meanwhile: that one stays.
        self.old_runtime()
        self.tool('wc', f'exec "{which("wc")}" "$@"')
        self.assertEqual(self.run_it(JAR='other')[0], 0)
        self.assertEqual(read(os.path.join(self.runtime, 'theirs')), 'theirs\n')
        self.assert_no_leftovers()

        # Two starts at the same moment, each with its own unpacking.
        shutil.rmtree(self.runtime)
        self.old_runtime()
        os.remove(self.at('mark'))
        quiet = dict(env=dict(self.env, JAR='both'), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        both = [self.start(**quiet) for _ in range(2)]
        self.assertEqual([p.wait(timeout=30) for p in both], [0, 0])
        self.assert_unpacked()
        self.assert_no_leftovers()

        # It ends the app without another message, also right after the unpacking.
        for sig in SIGNALS:
            self.old_runtime()
            self.assertEqual(self.interrupted(sig, GRADLE='hang'), (130, [UNPACKING, STARTING]), sig)
            self.assertEqual(self.interrupted(sig, GRADLE='hang'), (130, [STARTING]), sig)

        # It ends the wait for a lock too.
        lock = os.path.join(self.folder, 'runtime.tmp-lock')
        os.mkdir(lock)
        nap = which('sleep')
        self.tool('sleep', f'echo >"$MARK"; exec "{nap}" 30')
        self.old_runtime()
        for sig in SIGNALS:
            self.assertEqual(self.interrupted(sig), (130, [UNPACKING]), sig)
            self.assert_no_leftovers_but_the_lock()
        os.rmdir(lock)
        self.tool('sleep', f'exec "{nap}" "$@"')

        # A lock that was left behind holds nothing up for good.
        os.mkdir(os.path.join(self.folder, 'runtime.tmp-lock'))
        self.old_runtime()
        self.tool('sleep', 'exit 0')
        self.assertEqual(self.run_it()[0], 0)
        self.assert_unpacked()
        self.assert_no_leftovers()

    def test_one_start_changes_runtime_at_a_time(self):
        self.installed()
        self.old_runtime()
        held, waits, moved, broke = (self.at(x) for x in ('held', 'waits', 'moved', 'broke'))
        mv, nap = which('mv'), which('sleep')
        # The first start has moved the old runtime/ away. It goes on when the second one has
        # either come to wait for the lock or, wrongly, moved something itself.
        self.tool(
            'mv',
            f'''if [ "$ROLE" = second ]; then echo >"{moved}"; fi
"{mv}" "$@" || exit 1
if [ "$ROLE $1" = "first runtime" ]; then
    echo >"{held}"
    while [ ! -e "{waits}" ] && [ ! -e "{moved}" ]; do "{nap}" 0.01; done
    [ ! -e "{moved}" ] || echo >"{broke}"
fi''',
        )
        # The second one waits here until the lock is given back.
        self.tool('sleep', f'echo >"{waits}"; while [ -d runtime.tmp-lock ]; do "{nap}" 0.01; done')
        first = self.start(env=dict(self.env, ROLE='first'))
        self.wait_for(held)
        second = self.start(env=dict(self.env, ROLE='second'))
        said = [p.communicate(timeout=30)[0].splitlines() for p in (first, second)]
        self.assertFalse(os.path.exists(broke), 'the second start did not wait')
        self.assertEqual(said, [[UNPACKING, STARTING]] * 2)
        self.assertEqual([first.returncode, second.returncode], [0, 0])
        self.assertFalse(os.path.exists(moved), 'the first one\'s runtime/ was not left to stay')
        self.assert_unpacked()
        self.assert_no_leftovers()

    def test_a_signal_at_any_moment(self):
        self.installed()
        self.old_runtime()
        was = self.tree(self.runtime)
        mkdir, rm = which('mkdir'), which('rm')
        for sig in SIGNALS:
            kill = f'trap "" INT TERM HUP; kill -{sig.name[3:]} 0'
            # Right after the temporary folder is made, before this file hears of it.
            made = f'case "$*" in *-new|*lock) ;; *runtime.tmp-*) {kill} ;; esac'
            self.tool('mkdir', f'"{mkdir}" "$@" || exit 1\n{made}')
            self.tool('mktemp', f'"{which("mktemp")}" "$@" || exit 1\n{kill}')
            code, said = self.run_it()
            self.assertEqual((code, said), (130, [UNPACKING]), sig)
            self.assertEqual(self.tree(self.runtime), was)
            self.assert_no_leftovers()
            self.tool('mkdir', f'exec "{mkdir}" "$@"')
            # A second one while it cleans up.
            self.tool('rm', f'case "$*" in *runtime.tmp-*) {kill} ;; esac\nexec "{rm}" "$@"')
            code, said = self.run_it(JAR='fail')
            self.assertEqual((code, said), (1, [UNPACKING, NOT_UNPACKED]), sig)
            self.assert_no_leftovers()
            self.tool('rm', f'exec "{rm}" "$@"')
        for sig in SIGNALS:
            # Right after the lock is taken: it is not left behind.
            self.old_runtime()
            self.tool('mkdir', f'"{mkdir}" "$@" || exit 1\ncase "$*" in *lock) trap "" INT TERM HUP; kill -{sig.name[3:]} 0 ;; esac')
            self.assertEqual(self.run_it()[0], 0, sig)
            self.assert_unpacked()
            self.assert_no_leftovers()

    def test_the_environment_has_no_say(self):
        home = self.jdk(f'{self.fixed}/jvm/d')
        precious = self.at('precious')
        self.old_runtime(precious)
        names = 'found mark tmp seen s n new home v real p l yes'.split()
        hostile = dict.fromkeys(names, precious)
        hostile.update(yes='y', n='99', GLOBIGNORE=f'{self.fixed}/jvm/*', CDPATH=self.base)
        self.assertEqual(self.run_it(**hostile), (0, [UNPACKING, STARTING]))
        self.assertEqual(self.started()[1], home)
        self.assert_unpacked()
        self.assertEqual(sorted(self.tree(precious)), ['.stamp', os.path.join('app', 'mine')])
        # With the input closed, a yes from outside installs nothing.
        shutil.rmtree(home)
        self.tool('brew', f'echo "$@" >>"{self.brewed}"')
        p = self.start(env=dict(self.env, **hostile), stdin=None, preexec_fn=lambda: (signals(), os.close(0)))
        said = p.communicate(timeout=30)[0]
        self.assertEqual(p.returncode, 1, said)
        self.assertIn('Nothing was installed.', said)
        self.assertFalse(os.path.exists(self.brewed))

    def test_says_what_is_missing(self):
        def stops(*lines, answer='', **env):
            code, said = self.run_it(answer=answer, **env)
            self.assertEqual((code, said, self.started()), (1, list(lines), None))

        # A folder that does not say its version is not listed.
        write(f'{self.fixed}/jvm/nothing/release', 'OS_NAME="x"\n')
        stops(NO_JAVA, ADOPTIUM)
        old = self.jdk(self.at('old'), version='17.0.2')
        bare = self.jdk(f'{self.fixed}/jvm/bare', javac=False)
        os.symlink('bare', f'{self.fixed}/jvm/same')
        found = (f'Found 17.0.2 in {old}', f'Found 21.0.2 without a compiler in {bare}')
        stops(NO_JAVA, *found, ADOPTIUM, JAVA_HOME=old)

        self.tool(
            'brew',
            f'echo "$@" >>"{self.brewed}"\n[ -z "$MAKES" ] || cp -R "$MAKES" "{self.fixed}/homebrew"\n'
            'exit ${BREW:-0}',
        )
        self.tool('cp', f'exec "{which("cp")}" "$@"')
        for answer in ('', '\n', 'n\n', 'nay\n', 'x y\n'):
            stops(NO_JAVA, *found, ASK + 'Nothing was installed.', answer=answer, JAVA_HOME=old)
        self.assertFalse(os.path.exists(self.brewed))
        stops(NO_JAVA, *found, ASK + 'Java still was not found.', answer='y\n', JAVA_HOME=old)
        self.assertEqual(read(self.brewed), 'install openjdk@21\n')
        stops(NO_JAVA, *found, ASK, answer='y\n', JAVA_HOME=old, BREW='1')

        # In a terminal it waits for Return.
        main, terminal = pty.openpty()
        p = self.start(stdin=terminal, encoding=None)
        try:
            os.write(main, b'n\n')
            said = b''
            while not said.endswith(b'Press Return to close. '):
                more = os.read(p.stdout.fileno(), 1000)
                self.assertTrue(more, said)
                said += more
            self.assertIsNone(p.poll(), 'it did not wait')
            os.write(main, b'\n')
            # On macOS the file cannot end while what the terminal echoed is unread.
            os.read(main, 1000)
            self.assertEqual(p.wait(timeout=20), 1)
        finally:
            os.close(main)
            os.close(terminal)

        # After a yes that helps, it goes on.
        fresh = self.at('fresh')
        self.jdk(os.path.join(fresh, HOMEBREW))
        code, said = self.run_it(answer='y\n', MAKES=fresh)
        self.assertEqual((code, said[-1]), (0, STARTING), said)
        self.assertEqual(self.started()[1], f'{self.fixed}/homebrew/{HOMEBREW}')

        code, said = self.run_it(GRADLE='1')
        self.assertEqual((code, said), (1, [STARTING, NOT_BUILT]))
        shutil.rmtree(self.runtime)
        stops(UNPACKING, NOT_UNPACKED, JAR='fail')
        os.remove(self.zip)
        stops(NO_ZIP)
        os.makedirs(os.path.join(self.runtime, 'lib'))
        stops(NO_ZIP)
        os.makedirs(os.path.join(self.runtime, 'app'))
        self.assertEqual(self.run_it(), (0, [STARTING]), 'runtime/ alone will do')

    def test_options(self):
        home = self.installed()
        run = [self.folder, home, home + '/bin/java', '-q', '--console=plain', ':app:run']
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(self.started(), run)
        self.assertEqual(self.run_it('--no-browser', '--deck-a=red', '--deck-b=$x*')[0], 0)
        self.assertEqual(self.started(), run + ['--args=--no-browser --deck-a=red --deck-b=$x*'])
        # Started by a name without "./", with a CDPATH that has a folder of the same name.
        other = self.at('other', os.path.basename(self.folder))
        os.makedirs(other)
        done = subprocess.run(
            ['/bin/bash', os.path.join(os.path.basename(self.folder), NAME)],
            cwd=self.base,
            env=dict(self.env, CDPATH=self.at('other')),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=60,
        )
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.started()[0], self.folder)

    def test_file(self):
        if os.path.exists(os.path.join(ROOT, '.git')):
            listed = subprocess.run(
                ['git', 'ls-files', '-s', NAME], cwd=ROOT, stdout=subprocess.PIPE, encoding='utf-8'
            ).stdout
            self.assertTrue(listed.startswith('100755 '), listed)
        self.assertTrue(os.access(os.path.join(ROOT, NAME), os.X_OK))
        text = read(os.path.join(ROOT, NAME))
        for form in (r'declare\s+-\w*A', 'mapfile', 'readarray', r'\$\{\w+(,|\^)', r'\|&', '&>>'):
            self.assertIsNone(re.search(form, text), form)
        self.assertNotRegex(text, r'readlink\s+-\w*f')
        self.assertNotRegex(text, '(?i)python|runtime\\.py')
        self.assertEqual(
            read(os.path.join(ROOT, 'magic-table.command')),
            '#!/bin/bash\n'
            '# Opens Magic Table in your browser, with a menu to set up games.\n'
            'cd "$(dirname "$0")" || exit 1\n'
            '. tools/mac-launch.sh\n'
            "command -v python3 >/dev/null 2>&1 || { echo 'This needs Python 3. Install it with: "
            "xcode-select --install'; pause; exit 1; }\n"
            'need_java\n'
            'if find_lms; then "$LMS" server start || true; fi\n'
            'python3 app.py || { pause; exit 1; }\n',
        )


if __name__ == '__main__':
    unittest.main()
