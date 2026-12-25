"""Finding a JDK 21, and the end of make verify. No Java. Run: python3 -m unittest discover tests"""

import contextlib, io, os, re, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import java_tests

# Runs the script as make does, on a computer where no JDK can be found, wherever it really is: no
# java on the PATH, no folder matches a pattern and no release file opens. Starting anything exits 97.
NO_JDK = '''
import builtins, glob, os, runpy, shutil, subprocess, sys

def opened(file, *a, _open=builtins.open, **k):
    if os.path.basename(str(file)) == 'release':
        raise FileNotFoundError(file)
    return _open(file, *a, **k)

def started(*a, **k):
    raise SystemExit(97)

os.environ.pop('JAVA_HOME', None)
builtins.open, subprocess.Popen = opened, started
glob.glob = lambda *a, **k: []
shutil.which = lambda *a, **k: None
runpy.run_path(sys.argv[1], run_name='__main__')
'''

HELP = [
    'Install a JDK 21, set JAVA_HOME to it and run make verify again.',
    'On a Mac with Homebrew:',
    '  brew install openjdk@21',
    '  export JAVA_HOME="$(brew --prefix openjdk@21)/libexec/openjdk.jdk/Contents/Home"',
    'On Ubuntu:',
    '  sudo apt install openjdk-21-jdk',
]


def write(path, text=''):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


class Jdk(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = os.path.realpath(d.name)

    def java(self, name, version, javac=True):
        home = os.path.join(self.dir, name)
        write(os.path.join(home, 'release'), f'IMPLEMENTOR="x"\nJAVA_VERSION="{version}"\n')
        if javac:
            write(os.path.join(home, 'bin', 'javac'))
        return home

    def run_main(self, found, java_home=None, gradle=0):
        """The exit code, the printed lines and how Gradle was started. No real JDK is searched."""
        env = {k: v for k, v in os.environ.items() if k != 'JAVA_HOME'}
        if java_home:
            env['JAVA_HOME'] = java_home
        out = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(out):
            with mock.patch.object(java_tests, 'places', return_value=found):
                with mock.patch.object(java_tests.subprocess, 'call', return_value=gradle) as call:
                    code = java_tests.main()
        return code, out.getvalue().splitlines(), call.call_args_list

    def test_finds_21(self):
        old, new = self.java('j18', '18.0.1.1'), self.java('j25', '25')
        jre = self.java('jre21', '21.0.5', javac=False)
        first, second = self.java('a', '21'), self.java('b', '21.0.9')
        found = [('JAVA_HOME', old), ('PATH', new), ('installed', jre)]
        found += [('installed', first), ('installed', second)]
        self.assertEqual(java_tests.version(old), '18.0.1.1')
        self.assertEqual(java_tests.version(os.path.join(self.dir, 'none')), '')
        self.assertEqual(java_tests.find(found), first)
        self.assertEqual(java_tests.find([('installed', second), ('installed', first)]), second)
        self.assertEqual(java_tests.find(found[:3] + [('installed', self.java('j210', '210'))]), '')

        line = f'java: JAVA_HOME is not a JDK 21, so the tests use {first}'
        self.assertEqual(self.run_main(found, java_home=old)[:2], (0, [line]))
        self.assertEqual(self.run_main([('JAVA_HOME', first)], java_home=first)[1], [])
        self.assertEqual(self.run_main(found)[1], [])

    def test_places(self):
        jdk = os.path.join(self.dir, 'jdk')
        write(os.path.join(jdk, 'bin', 'java'))
        os.chmod(os.path.join(jdk, 'bin', 'java'), 0o755)
        links = os.path.join(self.dir, 'links')
        os.mkdir(links)
        os.symlink(os.path.join(jdk, 'bin', 'java'), os.path.join(links, 'java'))
        brew = 'opt/openjdk@21/libexec/openjdk.jdk/Contents/Home'
        mac = '/Library/Java/JavaVirtualMachines/*/Contents/Home'
        matches = {
            mac: [mac.replace('*', 'b'), mac.replace('*', 'a')],
            '/made/up/me' + mac: ['/made/up/me' + mac.replace('*', 'c')],
            '/usr/lib/jvm/*': ['/usr/lib/jvm/z', '/usr/lib/jvm/y'],
        }
        installed = [
            f'/opt/homebrew/{brew}',
            f'/usr/local/{brew}',
            mac.replace('*', 'a'),
            mac.replace('*', 'b'),
            '/made/up/me' + mac.replace('*', 'c'),
            '/usr/lib/jvm/y',
            '/usr/lib/jvm/z',
        ]
        installed = [('installed', x) for x in installed]
        env = {'JAVA_HOME': '/made/up/home', 'PATH': links, 'HOME': '/made/up/me'}
        with mock.patch.object(java_tests.glob, 'glob', lambda p: list(matches.get(p, []))):
            self.assertEqual(
                java_tests.places(env),
                [('JAVA_HOME', '/made/up/home'), ('PATH', jdk)] + installed,
            )
            self.assertEqual(java_tests.places({'HOME': '/made/up/me'}), installed)

    def test_only_older(self):
        old = self.java('j18', '18.0.1.1')
        again = os.path.join(self.dir, 'again')
        os.symlink(old, again)
        found = [('JAVA_HOME', old), ('PATH', again), ('installed', self.dir + '/none')]
        code, lines, gradle = self.run_main(found, java_home=old)
        self.assertEqual((code, gradle), (1, []))
        self.assertEqual(
            lines,
            ['java: make verify needs a JDK 21. Found only:', f'  18.0.1.1 in {old} (JAVA_HOME)']
            + HELP,
        )

        jre = self.java('jre', '21.0.5', javac=False)
        line = f'  21.0.5 without javac in {jre} (installed)'
        self.assertEqual(self.run_main([('installed', jre)])[1][1], line)

        code, lines, gradle = self.run_main([('installed', self.dir + '/none')])
        self.assertEqual((code, gradle), (1, []))
        self.assertEqual(
            lines, ['java: make verify needs a JDK 21, and no Java was found.'] + HELP
        )

    def test_script_exits_with_the_code(self):
        script = os.path.join(ROOT, 'tools', 'java_tests.py')
        r = subprocess.run(
            [sys.executable, '-c', NO_JDK, script], stdout=subprocess.PIPE, text=True
        )
        self.assertEqual(r.stdout.splitlines()[0:1], [java_tests.missing([]).splitlines()[0]])
        self.assertEqual(r.returncode, 1)

    def test_runs_gradle(self):
        jdk = self.java('j21', '21.0.2')
        for gradle, code in ((0, 0), (1, 1), (-9, 1)):
            with self.subTest(gradle=gradle):
                got, _, calls = self.run_main([('installed', jdk)], gradle=gradle)
                self.assertEqual(got, code)
                self.assertEqual(len(calls), 1)
                args, kw = calls[0]
                self.assertEqual(args, (['./gradlew', '-q', '--console=plain', 'test'],))
                self.assertEqual(kw['cwd'], ROOT)
                self.assertEqual(kw['env']['JAVA_HOME'], jdk)


class Gate(unittest.TestCase):
    def make_verify(self, *args):
        """make verify with something in place of Python, so no step does its real work."""
        outer = ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL')
        env = {k: v for k, v in os.environ.items() if k not in outer}
        return subprocess.run(
            ['make', 'verify', *args],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def verify(self, *args):
        """The lines it prints when each step only says what it would run."""
        r = self.make_verify('PY=echo', *args)
        self.assertEqual(r.returncode, 0)
        return r.stdout.splitlines()

    def test_last_line(self):
        lines = self.verify()
        self.assertEqual(lines[-2], 'tools/java_tests.py')
        self.assertRegex(lines[-1], r'^verify: all good, \d+ s$')
        self.assertRegex(
            self.verify('START=0')[-1],
            r'^verify: all good, but it took \d+ s\. The limit is 30 s, '
            r'except for the first run in a folder\.$',
        )

        # The clock has to be read when make starts, so one slow step shows in the last line. Two
        # seconds, because a clock read twice at the end can already differ by one.
        with tempfile.TemporaryDirectory() as d:
            slow = os.path.join(d, 'python')
            write(slow, '[ "$1" != tools/java_tests.py ] || sleep 2\n')
            r = self.make_verify(f'PY=sh {slow}', 'LIMIT=1')
        self.assertEqual(r.returncode, 0)
        said = re.fullmatch(
            r'verify: all good, but it took (\d+) s\. The limit is 1 s, '
            r'except for the first run in a folder\.',
            r.stdout.splitlines()[-1],
        )
        self.assertIsNotNone(said, r.stdout)
        self.assertGreaterEqual(int(said[1]), 2)

    def test_java_failure_fails_the_gate(self):
        with tempfile.TemporaryDirectory() as d:
            stand_in = os.path.join(d, 'python')
            write(stand_in, 'echo "$1"\n[ "$1" != tools/java_tests.py ]\n')
            r = self.make_verify(f'PY=sh {stand_in}')
        self.assertIn('tools/java_tests.py', r.stdout.splitlines())
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn('all good', r.stdout)


if __name__ == '__main__':
    unittest.main()
