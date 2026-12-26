"""tools/run_tests.py on small folders of tests of its own, and the targets that use it. Run: python3 -m unittest discover tests"""

import os, re, shutil, signal, subprocess, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# What every made-up test file starts with. Tests meet through files in marks/, and wait for each
# other with a long limit, so a slow computer makes them slow and does not make them fail.
TOP = '''
import os, subprocess, sys, time, unittest
MARKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'marks')


def mark(name, text=''):
    with open(os.path.join(MARKS, name), 'a') as f:
        f.write(text + '\\n')


def wait(*names):
    end = time.monotonic() + 60
    while not all(os.path.exists(os.path.join(MARKS, n)) for n in names):
        assert time.monotonic() < end, 'the other test did not run'
        time.sleep(0.01)

'''

# Runs the script as if the computer had so many cores. A runner that does not ask for spawn gets
# fork here, and Ctrl-C is handled also when the whole run ignores it, as in a background job.
AS_IF = '''
import multiprocessing, os, runpy, signal, sys
cores, script = int(sys.argv[1]), sys.argv[2]
os.cpu_count = lambda: cores
multiprocessing.set_start_method('fork')
signal.signal(signal.SIGINT, signal.default_int_handler)
os.environ['RUNNER'] = str(os.getpid())
sys.only_in_the_runner = True
sys.argv = [script]
runpy.run_path(script, run_name='__main__')
'''


class Folder(unittest.TestCase):
    """A copy of the runner with a tests/ of its own. It has no tests."""

    def setUp(self):
        self.fresh()

    def fresh(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.realpath(tmp.name)
        for d in ('tools', 'tests', 'marks'):
            os.mkdir(os.path.join(self.dir, d))
        self.script = os.path.join(self.dir, 'tools', 'run_tests.py')
        shutil.copy(os.path.join(ROOT, 'tools', 'run_tests.py'), self.script)

    def add(self, name, code):
        with open(os.path.join(self.dir, 'tests', name + '.py'), 'w', encoding='utf-8') as f:
            f.write(TOP + code)

    def command(self, cores):
        return [sys.executable, '-c', AS_IF, str(cores), self.script]

    def run_tests(self, cores=2, **env):
        """The exit code and everything it printed."""
        r = subprocess.run(
            self.command(cores),
            cwd=self.dir,
            env={**os.environ, **env},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=120,
        )
        return r.returncode, r.stdout.decode('utf-8', 'replace')

    def marks(self, name):
        """The lines that the tests wrote to one mark."""
        try:
            with open(os.path.join(self.dir, 'marks', name), encoding='utf-8') as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def assert_failed(self, out, names, total, at=2):
        """The blocks in the order of the names, then the names again, and the count last."""
        self.assertEqual(re.findall(r'(?m)^==== (.*)$', out), names, out)
        self.assertTrue(out.startswith('==== '), out)
        lines = out.splitlines()
        end = ['', 'Failed:', *(f'  {n}' for n in names)]
        self.assertEqual(lines[-len(end) - 1 : -1], end, out)
        count = rf'tests: {len(names)} of {total} failed in \d+ s, {at} at a time'
        self.assertRegex(lines[-1], f'^{count}$')

    def blocks(self, out):
        """The text of each block, by the name of its test."""
        found = re.split(r'(?m)^==== (.*)\n', out.split('\nFailed:\n')[0])
        return dict(zip(found[1::2], found[2::2]))


class Runner(Folder):
    def test_all_run_once(self):
        # test_1 ends only after the two others ran, so they are not handed out with it, and they
        # run at the same time as it, in another process.
        self.add(
            'test_a',
            '''
class One(unittest.TestCase):
    def test_1(self):
        mark('one', str(os.getpid()))
        wait('two', 'three')

    def test_2(self):
        wait('one')
        mark('two', str(os.getpid()))

    def test_3(self):
        mark('three', str(os.getpid()))
        # A forked process has what the runner had, one of a fork server has another parent.
        mark('forked', str(hasattr(sys, 'only_in_the_runner')))
        mark('parent', str(str(os.getppid()) == os.environ['RUNNER']))
''',
        )
        code, out = self.run_tests()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'^tests: 3 passed in \d+ s, 2 at a time\n$')
        ran = [self.marks(n) for n in ('one', 'two', 'three')]
        self.assertEqual([len(x) for x in ran], [1, 1, 1])
        self.assertNotEqual(ran[0], ran[1])
        self.assertEqual((self.marks('forked'), self.marks('parent')), (['False'], ['True']))

        # A skipped test is named in the count.
        self.fresh()
        self.add(
            'test_a',
            '''
class One(unittest.TestCase):
    def test_1(self):
        mark('one')

    @unittest.skip('not here')
    def test_2(self):
        mark('two')

    def test_3(self):
        with self.subTest(1):
            self.skipTest('x')
        with self.subTest(2):
            self.skipTest('y')
''',
        )
        code, out = self.run_tests()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'^tests: 1 passed in \d+ s, 2 at a time, 2 skipped\n$')
        self.assertEqual((len(self.marks('one')), self.marks('two')), (1, []))

        # Started as make does it, a test can import from the top folder, as with python3 -m.
        self.fresh()
        with open(os.path.join(self.dir, 'beside.py'), 'w', encoding='utf-8') as f:
            f.write('WORD = 1\n')
        self.add(
            'test_a',
            '''
import beside


class One(unittest.TestCase):
    def test_1(self):
        self.assertEqual(beside.WORD, 1)
''',
        )
        r = subprocess.run(
            [sys.executable, self.script],
            cwd=self.dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=120,
        )
        self.assertEqual(r.returncode, 0, r.stdout)
        at = min(8, os.cpu_count() or 1)
        self.assertRegex(r.stdout, rf'^tests: 1 passed in \d+ s, {at} at a time\n$')

        # One process runs one test after the other, and those of test_finish come first.
        self.fresh()
        one = '''
class One(unittest.TestCase):
    def test_1(self):
        mark('order', f'{__name__} 1 {os.getpid()}')

    def test_2(self):
        mark('order', f'{__name__} 2 {os.getpid()}')
'''
        for name in ('test_a', 'test_finish', 'test_z'):
            self.add(name, one)
        code, out = self.run_tests(cores=1)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'^tests: 6 passed in \d+ s, 1 at a time\n$')
        ran = [line.split() for line in self.marks('order')]
        order = [f'{n} {i}' for n in ('test_finish', 'test_a', 'test_z') for i in (1, 2)]
        self.assertEqual([f'{n} {i}' for n, i, _ in ran], order)
        self.assertEqual(len({pid for _, _, pid in ran}), 1)

        # At most 8, however many cores there are. Eight tests meet, and stay a moment in which
        # a ninth process would start the ninth test.
        self.fresh()
        self.add(
            'test_a',
            '''
def one(self):
    mark('log', '+')
    mark('here-' + self.id())
    end = time.monotonic() + 60
    while sum(n.startswith('here-') for n in os.listdir(MARKS)) < 8:
        assert time.monotonic() < end, 'fewer than 8 at a time'
        time.sleep(0.01)
    time.sleep(1)
    mark('log', '-')


Nine = type('Nine', (unittest.TestCase,), {f'test_{i}': one for i in range(9)})
''',
        )
        code, out = self.run_tests(cores=64)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'^tests: 9 passed in \d+ s, 8 at a time\n$')
        running = most = 0
        for x in self.marks('log'):
            running += 1 if x == '+' else -1
            most = max(most, running)
        self.assertEqual(most, 8)

    def test_one_failure(self):
        self.add(
            'test_play',
            '''
class Menus(unittest.TestCase):
    def test_a(self):
        mark('a')

    def test_empty_hand(self):
        print('said before it failed')
        self.assertEqual(1, 2)

    def test_z(self):
        mark('z')
''',
        )
        code, out = self.run_tests()
        self.assertEqual(code, 1, out)
        self.assert_failed(out, ['test_play.Menus.test_empty_hand'], 3)
        self.assertEqual((len(self.marks('a')), len(self.marks('z'))), (1, 1))
        block = self.blocks(out)['test_play.Menus.test_empty_hand']
        for text in ('said before it failed', 'AssertionError: 1 != 2', 'FAILED (failures=1)'):
            self.assertIn(text, block)

        # In the order of their names, also when they ran in another one.
        self.add(
            'test_finish',
            '''
class Late(unittest.TestCase):
    def test_it(self):
        self.fail('no')
''',
        )
        code, out = self.run_tests(cores=1)
        self.assertEqual(code, 1, out)
        names = ['test_finish.Late.test_it', 'test_play.Menus.test_empty_hand']
        self.assert_failed(out, names, 4, at=1)

    def test_other_failures(self):
        self.add(
            'test_a',
            '''
class Errs(unittest.TestCase):
    def test_error(self):
        raise RuntimeError('boom')

    @unittest.expectedFailure
    def test_surprise(self):
        pass

    @unittest.expectedFailure
    def test_known(self):
        self.fail('as expected')


class Before(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise RuntimeError('no class for you')

    def test_1(self):
        mark('never')

    def test_2(self):
        mark('never')


class After(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        raise RuntimeError('left a mess')

    def test_1(self):
        pass
''',
        )
        self.add('test_bad', 'import no_such_module\n')
        self.add(
            'test_m',
            '''
def setUpModule():
    raise RuntimeError('no module for you')


class One(unittest.TestCase):
    def test_1(self):
        mark('never')
''',
        )
        code, out = self.run_tests()
        self.assertEqual(code, 1, out)
        names = [
            'test_a.After.test_1',
            'test_a.Before.test_1',
            'test_a.Before.test_2',
            'test_a.Errs.test_error',
            'test_a.Errs.test_surprise',
            'test_m.One.test_1',
            'unittest.loader._FailedTest.test_bad',
        ]
        self.assert_failed(out, names, 8)
        blocks = self.blocks(out)
        for name, text in zip(
            names,
            (
                'left a mess',
                'no class for you',
                'no class for you',
                'RuntimeError: boom',
                'unexpected successes=1',
                'no module for you',
                "No module named 'no_such_module'",
            ),
        ):
            self.assertIn(text, blocks[name])
        self.assertEqual(self.marks('never'), [])

        # A class that skips itself as a whole is skipped, not missing.
        self.fresh()
        self.add(
            'test_a',
            '''
class Skips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise unittest.SkipTest('not here')

    def test_1(self):
        pass

    def test_2(self):
        pass


class Runs(unittest.TestCase):
    def test_1(self):
        pass
''',
        )
        code, out = self.run_tests()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'^tests: 1 passed in \d+ s, 2 at a time, 2 skipped\n$')

        # unittest lets these through from a class or a module. They must not end the run, with
        # an exit code of 0 least of all, and the other tests are still reported.
        other = '''
class Other(unittest.TestCase):
    def test_1(self):
        self.fail('also failed')
'''
        one = '''

class One(unittest.TestCase):
    def test_1(self):
        print('said by the test')
'''
        for where, code_of_b, raised in (
            (
                'setUpClass',
                one + '''
    @classmethod
    def setUpClass(cls):
        sys.exit(0)
''',
                'SystemExit: 0',
            ),
            (
                'tearDownClass',
                one + '''
    @classmethod
    def tearDownClass(cls):
        sys.exit(0)
''',
                'SystemExit: 0',
            ),
            (
                'addClassCleanup',
                one + '''
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(sys.exit, 0)
''',
                'SystemExit: 0',
            ),
            ('setUpModule', one + '\n\ndef setUpModule():\n    sys.exit()\n', 'SystemExit'),
            ('tearDownModule', one + '\n\ndef tearDownModule():\n    sys.exit(0)\n', 'SystemExit: 0'),
            (
                'not an Exception',
                one + '''

class Stop(BaseException):
    pass


def tearDownModule():
    raise Stop('on purpose')
''',
                'Stop: on purpose',
            ),
        ):
            with self.subTest(where):
                self.fresh()
                self.add('test_a', other)
                self.add('test_b', code_of_b)
                code, out = self.run_tests()
                self.assertEqual(code, 1, out)
                names = ['test_a.Other.test_1', 'test_b.One.test_1']
                self.assert_failed(out, names, 2)
                blocks = self.blocks(out)
                self.assertIn('also failed', blocks[names[0]])
                self.assertIn(raised, blocks[names[1]])
                self.assertNotIn('It ran', out)

        # Ctrl-C from the same places still stops the run.
        self.fresh()
        self.add('test_a', one + '\n\ndef setUpModule():\n    raise KeyboardInterrupt\n')
        self.assertEqual(self.run_tests(), (130, 'tests: stopped\n'))

        # A failure beside a skip, in one test, is a failure.
        self.fresh()
        self.add(
            'test_a',
            '''
class Both(unittest.TestCase):
    def test_1(self):
        with self.subTest(1):
            self.skipTest('x')
        with self.subTest(2):
            self.fail('the other part')
''',
        )
        code, out = self.run_tests()
        self.assertEqual(code, 1, out)
        self.assert_failed(out, ['test_a.Both.test_1'], 1)

        # Two tests of one name would run one of them twice and the other never.
        self.fresh()
        self.add(
            'test_a',
            '''
def make(fails):
    class Made(unittest.TestCase):
        def test_1(self):
            mark('ran')
            self.assertFalse(fails)

    return Made


A = make(True)
B = make(False)
''',
        )
        self.add(
            'test_b',
            '''
class Listed(unittest.TestCase):
    def __init__(self, name, word=''):
        super().__init__(name)
        self.word = word

    def test_1(self):
        mark('ran')


class Fine(unittest.TestCase):
    def test_1(self):
        mark('ran')


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([Listed('test_1', 'a'), Listed('test_1', 'b'), Fine('test_1')])
''',
        )
        names = 'test_a.make.<locals>.Made.test_1, test_b.Listed.test_1'
        self.assertEqual(
            self.run_tests(), (1, f'tests: two tests have the same name: {names}\n')
        )
        self.assertEqual(self.marks('ran'), [])

        # No test.
        self.fresh()
        self.add('test_a', '')
        self.assertEqual(self.run_tests(), (1, 'tests: no test was found\n'))

        # Fewer tests ran than were found, and more.
        self.fresh()
        self.add(
            'test_a',
            '''
class Fine(unittest.TestCase):
    def test_1(self):
        pass


class Silent(unittest.TestCase):
    def run(self, result=None):
        return result

    def test_1(self):
        pass


class Twice(unittest.TestCase):
    def run(self, result=None):
        super().run(result)
        return super().run(result)

    def test_1(self):
        pass
''',
        )
        code, out = self.run_tests()
        self.assertEqual(code, 1, out)
        names = ['test_a.Silent.test_1', 'test_a.Twice.test_1']
        self.assert_failed(out, names, 3)
        blocks = self.blocks(out)
        self.assertIn('It ran 0 times, not once.', blocks[names[0]])
        self.assertIn('It ran 2 times, not once.', blocks[names[1]])

        # A process dies. One at a time, so it is known which tests had a result.
        self.fresh()
        self.add(
            'test_a',
            '''
class One(unittest.TestCase):
    def test_1(self):
        self.fail('seen before the end')

    def test_2(self):
        os._exit(3)

    def test_3(self):
        mark('never')
''',
        )
        code, out = self.run_tests(cores=1)
        self.assertEqual(code, 1, out)
        lines = out.splitlines()
        self.assertEqual(lines[-1], 'tests: a test process died', out)
        end = ['No result:', '  test_a.One.test_2', '  test_a.One.test_3']
        self.assertEqual(lines[-4:-1], end, out)
        self.assertIn('seen before the end', self.blocks(out.split('\nNo result:')[0])['test_a.One.test_1'])
        self.assertNotIn('Traceback (most recent call last):\n  File "' + self.script, out)

    def test_output_is_not_mixed(self):
        # Each one prints, waits until the other one has, and prints again, in every way there is.
        self.add(
            'test_a',
            '''
def say(me, other):
    def lines(step):
        print(f'{me} print {step}')
        print(f'{me} error {step}', file=sys.stderr)
        sys.__stdout__.write(f'{me} original {step}\\n')
        sys.__stdout__.flush()
        os.write(1, f'{me} write {step}\\n'.encode())
        program = f'import sys; print("{me} program {step}"); print("{me} err-program {step}", file=sys.stderr)'
        subprocess.run([sys.executable, '-c', program], check=True)

    mark(me + '-here')
    wait(other + '-here')
    lines(1)
    mark(me + '-said')
    wait(other + '-said')
    lines(2)
    sys.__stdout__.write(f'{me} not flushed\\n')
    os.write(2, b'\\xff bytes and \\xc3\\xa9\\n')
    assert not os.environ.get('FAIL'), 'now fail'


class One(unittest.TestCase):
    def test_1(self):
        say('first', 'second')

    def test_2(self):
        say('second', 'first')
''',
        )
        code, out = self.run_tests()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'^tests: 2 passed in \d+ s, 2 at a time\n$')

        shutil.rmtree(os.path.join(self.dir, 'marks'))
        os.mkdir(os.path.join(self.dir, 'marks'))
        # A terminal that cannot show every letter must not break the report.
        code, out = self.run_tests(FAIL='1', PYTHONIOENCODING='ascii')
        self.assertEqual(code, 1, out)
        names = ['test_a.One.test_1', 'test_a.One.test_2']
        self.assert_failed(out, names, 2)
        blocks = self.blocks(out)
        ways = ('print', 'error', 'original', 'write', 'program', 'err-program')
        for name, me, other in zip(names, ('first', 'second'), ('second', 'first')):
            for step in (1, 2):
                for way in ways:
                    self.assertEqual(blocks[name].count(f'{me} {way} {step}\n'), 1, out)
            self.assertIn(f'{me} not flushed', blocks[name])
            self.assertIn('AssertionError: now fail', blocks[name])
            self.assertIn(' bytes and ', blocks[name])
            # The other test's name is in the traceback, but none of its lines.
            self.assertNotRegex(blocks[name], f'{other} (print|error|original|write|program|err-|not)')

    def test_interrupt(self):
        self.add(
            'test_a',
            '''
class One(unittest.TestCase):
    def test_1(self):
        mark('first', str(os.getpid()))
        time.sleep(300)

    def test_2(self):
        mark('second', str(os.getpid()))
        time.sleep(300)

    def test_3(self):
        mark('later')

    def test_4(self):
        mark('later')
''',
        )
        # As from a terminal, to the whole group, and to the runner alone.
        for how in (os.killpg, os.kill):
            with self.subTest(how.__name__):
                shutil.rmtree(os.path.join(self.dir, 'marks'))
                os.mkdir(os.path.join(self.dir, 'marks'))
                p = subprocess.Popen(
                    self.command(2),
                    cwd=self.dir,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                self.addCleanup(self.stop, p)
                end = time.monotonic() + 60
                while not (self.marks('first') and self.marks('second')):
                    self.assertLess(time.monotonic(), end)
                    time.sleep(0.01)
                how(p.pid, signal.SIGINT)
                out = p.communicate(timeout=60)[0]
                self.assertNotEqual(p.returncode, 0, out)
                self.assertNotIn(b'passed', out)
                self.assertEqual(self.marks('later'), [])
                for pid in self.marks('first') + self.marks('second'):
                    self.assert_gone(int(pid))

    def assert_gone(self, pid):
        end = time.monotonic() + 60
        while True:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            self.assertLess(time.monotonic(), end, f'process {pid} is still there')
            time.sleep(0.01)

    def stop(self, p):
        """Whatever a broken runner left of the group that the test started."""
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        p.wait()
        p.stdout.close()


# In place of Python: says what it was asked to run, and fails when that starts with FAIL_ON.
STAND_IN = '''echo "$*" >> log
case "$*" in "${FAIL_ON:-nothing fails}"*) exit 1 ;; esac
'''


class Make(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.realpath(tmp.name)
        with open(os.path.join(self.dir, 'python'), 'w', encoding='utf-8') as f:
            f.write(STAND_IN)
        # Something for the shell check to read.
        os.mkdir(os.path.join(self.dir, 'tools'))
        for name in ('good.command', 'tools/good.sh'):
            open(os.path.join(self.dir, name), 'w').close()

    def make(self, target, fail_on=''):
        """This repository's Makefile in an empty folder. The exit code and what was run."""
        outer = ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL')
        env = {k: v for k, v in os.environ.items() if k not in outer}
        log = os.path.join(self.dir, 'log')
        if os.path.exists(log):
            os.remove(log)
        r = subprocess.run(
            ['make', '-f', os.path.join(ROOT, 'Makefile'), target, 'PY=sh python'],
            cwd=self.dir,
            env={**env, 'FAIL_ON': fail_on},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if not os.path.exists(log):
            return r.returncode, []
        with open(log, encoding='utf-8') as f:
            # The first step is a program given with -c, which takes more than one line.
            ran = re.findall(r'(?m)^(-c |tools/.*|-m .*)', f.read())
        return r.returncode, ran

    def test_targets(self):
        verify = ['-c ', 'tools/speccheck.py', 'tools/run_tests.py', 'tools/java_tests.py']
        text = ['tools/speccheck.py', '-m unittest tests/test_reviews.py tests/test_speccheck.py']
        # A file with the name of a target must not count as done.
        for name in ('verify', 'test', 'verify-text'):
            open(os.path.join(self.dir, name), 'w').close()
        self.assertEqual(self.make('verify'), (0, verify))
        self.assertEqual(self.make('test'), (0, ['tools/run_tests.py']))
        self.assertEqual(self.make('verify-text'), (0, text))

        for target, steps in (('verify', verify), ('verify-text', text)):
            for i, step in enumerate(steps):
                with self.subTest(target=target, step=step):
                    code, ran = self.make(target, fail_on=step)
                    self.assertNotEqual(code, 0)
                    self.assertEqual(ran, steps[: i + 1])
        self.assertNotEqual(self.make('test', fail_on='tools/run_tests.py')[0], 0)

        # The shell check has no Python. It comes after compile and before the specs.
        with open(os.path.join(self.dir, 'broken.command'), 'w', encoding='utf-8') as f:
            f.write('if\n')
        code, ran = self.make('verify')
        self.assertNotEqual(code, 0)
        self.assertEqual(ran, verify[:1])

        with open(os.path.join(ROOT, 'Makefile'), encoding='utf-8') as f:
            lines = f.read().split('\n')
        for start, word in (('.PHONY:', 'verify-text'), ('SOURCES =', 'tools/run_tests.py')):
            self.assertIn(word, next(l for l in lines if l.startswith(start)).split())


if __name__ == '__main__':
    unittest.main()
