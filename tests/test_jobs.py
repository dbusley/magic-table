"""The queue of spec 021, in a temporary home with a local git remote and stand-ins.

Nothing here reaches GitHub, launchd or a model server: PATH holds only the stand-ins, git may
only use local folders, and a signal to a process that no test started fails the test."""

import contextlib, datetime, io, json, os, plistlib, shutil, signal, subprocess, sys, tempfile
import threading, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import jobs, measure

OWNER = 'own'
BENCH = 'benchmark ada=red ben=control_lantern games=100 hours=5 plain-above=12 help-above=46'
FORMAT = 'format-test samples=1 format=all row=own_side below=60'
NIGHT = datetime.datetime(2026, 12, 28, 1, 0)
NOON = datetime.datetime(2026, 12, 28, 12, 0)
REAL = {name: shutil.which(name) for name in ('git', 'ps')}
_KILLPG, _KILL = os.killpg, os.kill

# the measured program, as play.py and as tools/formats.py
PROGRAM = r'''
import json, os, signal, subprocess, sys, time
T = os.environ['STANDIN']
def read(name, other=''):
    try:
        return open(os.path.join(T, name)).read()
    except OSError:
        return other
mode = read('mode', 'ok')
is_format = sys.argv[0].endswith('formats.py')
git = os.environ['REAL_GIT']
head = subprocess.check_output([git, 'rev-parse', 'HEAD'], text=True).strip()
with open(os.path.join(T, 'ran'), 'a') as f:
    f.write(json.dumps(dict(argv=sys.argv, cwd=os.getcwd(), head=head, stdin=sys.stdin.read(),
        group=os.getpgrp() == os.getpid(), state=read('queue/state.json'))) + '\n')
os.makedirs('games/20261228-010000-1-5000')
open('games/20261228-010000-1-5000/summary.json', 'w').write(head)
def save(finished):
    if is_format:
        line = dict(format='all', case='c1', own_side=False, picks=[1])
        open(sys.argv[sys.argv.index('--out') + 1], 'x').write(json.dumps(line) + '\n')
    else:
        os.makedirs('benchmarks', exist_ok=True)
        arm = dict(ada=60, ben=40, draw=0, void=0, bad=0, calls=9)
        arms = [dict(arm, help=False), dict(arm, help=True)]
        json.dump(dict(finished=finished, dirty=False, arms=arms),
            open('benchmarks/20261228-red.json', 'w'))
if mode == 'error':
    print('Trouble in ' + os.getcwd())
    sys.exit(3)
if mode in ('sleep', 'ignore', 'leave'):
    if mode == 'ignore':
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    # as the Java that plays: a child of its own, in the same process group
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)', T],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    open(os.path.join(T, 'child'), 'w').write(str(child.pid))
    if mode != 'leave':
        try:
            print('Game 41 (plain): Ben won on turn 9\n   Ada: 3 decisions', flush=True)
            open(os.path.join(T, 'started'), 'w').close()
            time.sleep(30)
        except KeyboardInterrupt:
            save(False)
            open(os.path.join(T, 'interrupted'), 'w').close()
            sys.exit(1 if is_format else 0)
save(True)
'''

BROKEN = """import os
os.makedirs('benchmarks')
open('benchmarks/b.json', 'w').write('{')
"""

GH = r'''
import json, os, sys
T = os.environ['STANDIN']
args = sys.argv[1:]
with open(os.path.join(T, 'gh.log'), 'a') as f:
    f.write(json.dumps(args) + '\n')
path = os.path.join(T, 'gh.json')
d = json.load(open(path))
if d['down']:
    sys.exit('no network')
if args[:2] == ['repo', 'view']:
    print(json.dumps(dict(owner=dict(login='own'))))
elif args[:2] == ['pr', 'list']:
    print(json.dumps([p for p in d['prs'] if p['state'] == 'OPEN']))
elif args[0] == 'api' and len(args) == 2:
    branch = args[1].split('ref=refs/heads/')[1].split('&')[0]
    print(json.dumps(d['pushes'].get(branch, [])))
else:
    pr = next(p for p in d['prs'] if str(p['number']) == args[2])
    if args[:2] == ['pr', 'view']:
        print(json.dumps(dict(comments=pr['comments'])))
    elif args[:2] == ['pr', 'comment'] and args[3:] == ['--body-file', '-']:
        body = sys.stdin.read()
        if d['post'] != 'fail':
            pr['comments'].append(dict(author=dict(login='own'), body=body))
            json.dump(d, open(path, 'w'))
        if d['post'] != 'ok':
            sys.exit('it failed')
    else:
        sys.exit('not allowed')
'''

PS = r'''
import os, subprocess, sys
T = os.environ['STANDIN']
# only this test's processes, so that a real game on this computer cannot change a test
out = subprocess.run([os.environ['REAL_PS'], *sys.argv[1:]], capture_output=True, text=True)
for line in out.stdout.splitlines():
    if T in line:
        print(line)
try:
    print(open(os.path.join(T, 'ps.more')).read(), end='')
except OSError:
    pass
sys.exit(out.returncode)
'''

LAUNCHCTL = r'''
import os, sys
T = os.environ['STANDIN']
open(os.path.join(T, 'launchctl.log'), 'a').write(' '.join(sys.argv[1:]) + '\n')
mark = os.path.join(T, 'loaded')
if sys.argv[1] == 'bootstrap':
    open(mark, 'w').close()
elif not os.path.exists(mark):
    sys.exit('not loaded')
elif sys.argv[1] == 'bootout':
    os.remove(mark)
'''


def _members():
    out = subprocess.run(
        [REAL['ps'], '-A', '-ww', '-o', 'pid=,ppid=,pgid=,stat=,command='],
        capture_output=True,
        text=True,
    ).stdout
    for line in out.splitlines():
        pid, ppid, pgid, stat, *command = line.split(None, 4)
        yield int(pid), int(ppid), int(pgid), stat, ''.join(command)


def _guard(tmp):
    """Signals reach only what a test started."""

    def killpg(group, number):
        assert group > 1 and group != os.getpgrp(), f'signal to process group {group}'
        if number:
            others = [c for _, _, g, s, c in _members() if g == group and s[0] != 'Z']
            assert all(tmp in c for c in others), f'signal to a stranger: {others}'
        _KILLPG(group, number)

    def kill(pid, number):
        assert pid > 1 and pid != os.getpid(), f'signal to process {pid}'
        if number:
            found = [(p, c) for i, p, _, _, c in _members() if i == pid]
            assert all(p == os.getpid() or tmp in c for p, c in found), f'signal to {found}'
        _KILL(pid, number)

    return [mock.patch('os.killpg', killpg), mock.patch('os.kill', kill)]


def _patches(tmp):
    """What keeps a queue inside tmp, in this process or in one started for a test."""

    def now():
        offset = float(_read(tmp, 'offset', '0'))
        if os.path.exists(os.path.join(tmp, 'started')):
            offset = float(_read(tmp, 'later', str(offset)))
        return datetime.datetime.fromtimestamp(time.time() + offset)

    return _guard(tmp) + [
        mock.patch.object(jobs, 'H', os.path.join(tmp, 'main')),
        mock.patch.object(jobs, 'HOME', os.path.join(tmp, 'queue')),
        mock.patch.object(jobs, '_POLL', 0.05),
        mock.patch.object(jobs, '_GRACE', 1.5),
        mock.patch.object(jobs, '_now', now),
        mock.patch.object(measure, 'ready', lambda: _read(tmp, 'wrong', '')),
        mock.patch.object(measure, 'SERVER', 'http://127.0.0.1:9'),
    ]


def _read(tmp, name, other=''):
    try:
        with open(os.path.join(tmp, name), encoding='utf-8') as f:
            return f.read()
    except OSError:
        return other


def _write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    os.chmod(path, mode)


def _spec(name, lines, status='approved'):
    jobs_list = ''.join(f'  - "{x}"\n' for x in lines)
    return f'---\nid: "{name}"\nstatus: {status}\njobs:\n{jobs_list}---\n\n# A spec\n'


class Queue(unittest.TestCase):
    """A main folder, a remote, a home and stand-ins."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        bin = self.path('bin')
        env = {
            'PATH': bin,
            'HOME': self.path('home'),
            'STANDIN': self.tmp,
            'REAL_PS': REAL['ps'],
            'REAL_GIT': REAL['git'],
            'JAVA': self.path('no-java'),
            'GIT_CONFIG_GLOBAL': os.devnull,
            'GIT_CONFIG_NOSYSTEM': '1',
            'GIT_ALLOW_PROTOCOL': 'file',
            'GIT_AUTHOR_NAME': 't',
            'GIT_AUTHOR_EMAIL': 't@example.invalid',
            'GIT_COMMITTER_NAME': 't',
            'GIT_COMMITTER_EMAIL': 't@example.invalid',
        }
        python = f'#!{sys.executable}\n'
        for name, code in (('gh', GH), ('ps', PS), ('launchctl', LAUNCHCTL)):
            _write(os.path.join(bin, name), python + code, 0o755)
        for name in ('osascript', 'caffeinate', 'git'):
            after = f'exec {REAL["git"]} "$@"\n' if name == 'git' else ''
            script = f'#!/bin/sh\necho "$*" >> "$STANDIN/{name}.log"\n{after}'
            _write(os.path.join(bin, name), script, 0o755)
        for patch in [mock.patch.dict(os.environ, env)] + _patches(self.tmp):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(signal.signal, signal.SIGINT, signal.getsignal(signal.SIGINT))
        self.addCleanup(self.end_all)
        self.clock(NIGHT)
        self.github = dict(down=False, post='ok', prs=[], pushes={})
        self.save_github()
        self.main = self.path('main')
        self.git('init', '-q', '--bare', '-b', 'main', self.path('origin.git'), at=self.tmp)
        self.git('init', '-q', '-b', 'main', self.main, at=self.tmp)
        self.git('remote', 'add', 'origin', self.path('origin.git'))
        _write(os.path.join(self.main, 'play.py'), PROGRAM)
        _write(os.path.join(self.main, 'tools', 'formats.py'), PROGRAM)
        _write(os.path.join(self.main, '.gitignore'), 'games/\nruntime/\n__pycache__/\n')
        self.commit('start')

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)

    def git(self, *args, at=None):
        return subprocess.run(
            [REAL['git'], *args], cwd=at or self.main, check=True, capture_output=True, text=True
        ).stdout.strip()

    def commit(self, message):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message)
        self.git('push', '-q', 'origin', 'HEAD')
        return self.git('rev-parse', 'HEAD')

    def save_github(self):
        _write(self.path('gh.json'), json.dumps(self.github))

    def load_github(self):
        self.github = json.loads(_read(self.tmp, 'gh.json'))
        return self.github

    def pr(self, number, name, lines, branch_spec=None):
        """A spec on main and a pull request that is ready to be measured. Its commit."""
        _write(os.path.join(self.main, 'specs', f'{name}.md'), _spec(name, lines))
        self.commit(f'spec {name}')
        self.load_github()
        self.git('checkout', '-q', '-b', f'spec/{name}')
        _write(os.path.join(self.main, f'{name}.txt'), 'built')
        if branch_spec:
            _write(os.path.join(self.main, 'specs', f'{name}.md'), branch_spec)
        head = self.commit('build')
        self.git('checkout', '-q', 'main')
        self.github['prs'].append(ready_pr(number, name, head))
        self.github['pushes'][f'spec/{name}'] = [push(head)]
        self.save_github()
        return head

    def clock(self, when):
        _write(self.path('offset'), str(when.timestamp() - time.time()))

    def mode(self, mode):
        _write(self.path('mode'), mode)

    def wake(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(jobs._main(['wake']), 0)
        return out.getvalue()

    def run_cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = jobs._main(list(args))
        return code, out.getvalue()

    def state(self):
        return jobs._load()

    def ran(self):
        return [json.loads(x) for x in _read(self.tmp, 'ran').splitlines()]

    def posted(self, number):
        pr = next(p for p in self.load_github()['prs'] if p['number'] == number)
        return [c['body'] for c in pr['comments'] if c['body'].startswith('<!--')]

    def calls(self, name):
        return _read(self.tmp, name + '.log').splitlines()

    def background(self, *args):
        """The queue in a process of its own, so that a test can act while it runs."""
        with open(self.path('background.log'), 'a') as log:
            proc = subprocess.Popen(
                [sys.executable, os.path.abspath(__file__), '--queue', self.tmp, *args],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        self.addCleanup(proc.wait)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        return proc

    def until(self, found, seconds=20):
        end = time.monotonic() + seconds
        while not found():
            if time.monotonic() > end:
                self.fail('waited too long. ' + _read(self.tmp, 'background.log'))
            time.sleep(0.02)

    def started(self, *args):
        proc = self.background(*(args or ('wake',)))
        self.until(lambda: os.path.exists(self.path('started')))
        return proc

    def alive(self):
        """The processes of jobs that are still there."""
        work = self.path('queue', 'work')
        return [
            i
            for i, _, _, s, c in _members()
            if s[0] != 'Z' and (work in c or ('time.sleep(30)' in c and self.tmp in c))
        ]

    def end_all(self):
        for pid, _, _, stat, command in list(_members()):
            if self.tmp in command and pid != os.getpid() and stat[0] != 'Z':
                with contextlib.suppress(OSError):
                    _KILL(pid, signal.SIGKILL)


def push(head, who=OWNER):
    return dict(actor=dict(login=who), after=head, activity_type='push')


def ready_pr(number, name, head):
    return dict(
        number=number,
        state='OPEN',
        title='Build it',
        body='It is built.',
        author=dict(login=OWNER),
        baseRefName='main',
        headRefName=f'spec/{name}',
        headRefOid=head,
        isCrossRepository=False,
        statusCheckRollup=[dict(status='COMPLETED', conclusion='SUCCESS')],
        comments=[dict(author=dict(login=OWNER), body=f'Reviewed: {head}')],
    )


class Blocked(unittest.TestCase):
    head = 'ea8d519adcf1b5d14953303139c620fab3f1bcdd'

    def why(self, change={}, pushes=None, spec={}, **more):
        pr = dict(ready_pr(5, '013-x', self.head), **change, **more)
        found = dict(id='013-x', status='approved', jobs=[BENCH])
        spec = None if spec is None else dict(found, **spec)
        return jobs.blocked(pr, [push(self.head)] if pushes is None else pushes, spec, OWNER)

    def test_good(self):
        self.assertEqual(self.why(), '')
        self.assertEqual(self.why(isDraft=True), '')
        for kind in ('branch_creation', 'force_push'):
            found = dict(push(self.head), activity_type=kind)
            self.assertEqual(self.why(pushes=[found, push('0' * 40, 'other')]), '')
        status = dict(__typename='StatusContext', state='SUCCESS')
        self.assertEqual(self.why(statusCheckRollup=[status]), '')

    def test_each_reason(self):
        head, other = self.head, dict(login='other')
        good = dict(status='COMPLETED', conclusion='SUCCESS')
        cases = {
            'closed': dict(change=dict(state='CLOSED')),
            'merged': dict(change=dict(state='MERGED')),
            'another base': dict(change=dict(baseRefName='dev')),
            'another author': dict(change=dict(author=other)),
            'no author': dict(change=dict(author=None)),
            'BLOCKED title': dict(change=dict(title='BLOCKED: spec 013')),
            'BLOCKED text': dict(change=dict(body='\nBLOCKED. See the note.')),
            'a fork': dict(change=dict(isCrossRepository=True)),
            'fork unknown': dict(change=dict(isCrossRepository=None)),
            'no spec branch': dict(change=dict(headRefName='docs/013-x')),
            'a longer name': dict(change=dict(headRefName='spec/013-x/../y')),
            'pushed by another': dict(pushes=[push(head, 'other'), push(head)]),
            'left elsewhere': dict(pushes=[push('0' * 40), push(head)]),
            'no push': dict(pushes=[]),
            'no spec': dict(spec=None),
            'another spec': dict(spec=dict(id='014-y')),
            'a draft': dict(spec=dict(status='draft')),
            'implemented': dict(spec=dict(status='implemented')),
            'without jobs': dict(spec=dict(jobs=[])),
            'no checks': dict(change=dict(statusCheckRollup=[])),
            'checks missing': dict(change=dict(statusCheckRollup=None)),
            'no mark': dict(change=dict(comments=[])),
        }
        for name, bad in (
            ('failed', dict(status='COMPLETED', conclusion='FAILURE')),
            ('skipped', dict(status='COMPLETED', conclusion='SKIPPED')),
            ('running', dict(status='IN_PROGRESS', conclusion='')),
            ('pending', dict(state='PENDING')),
            ('errored', dict(state='ERROR')),
        ):
            cases[name] = dict(change=dict(statusCheckRollup=[good, bad]))
        for name, case in cases.items():
            with self.subTest(name):
                self.assertNotEqual(self.why(**case), '')

    def test_review_mark(self):
        def why(body, who=OWNER):
            return self.why(comments=[dict(author=dict(login=who), body=body)])

        mark = f'Reviewed: {self.head}'
        self.assertEqual(why(mark), '')
        self.assertEqual(why(mark + '\n'), '')
        for body, who in (
            (mark, 'other'),
            (f'Reviewed: {self.head[:7]}', OWNER),
            (f'Reviewed: {"0" * 40}', OWNER),
            (mark + '\nbut see below', OWNER),
            ('I think: ' + mark, OWNER),
            (mark + ' not', OWNER),
        ):
            with self.subTest(body=body, who=who):
                self.assertNotEqual(why(body, who), '')


class Night(unittest.TestCase):
    def test_edges(self):
        at = lambda h, m=0, hours=4: jobs.tonight(datetime.datetime(2026, 12, 28, h, m), hours)
        self.assertEqual(jobs.NIGHT, (23, 7))
        self.assertFalse(at(22, 59))
        self.assertTrue(at(23, 0))
        self.assertTrue(at(0, 0))
        self.assertTrue(at(3, 0))
        self.assertFalse(at(3, 1))
        self.assertFalse(at(12, 0))
        self.assertFalse(at(7, 0, 0))
        self.assertFalse(at(22, 0, 1))
        self.assertTrue(at(6, 0, 1))
        self.assertTrue(at(23, 30, 7))
        self.assertFalse(at(0, 30, 7))
        # the night on which the clocks go forward is an hour shorter
        try:
            with mock.patch.dict(os.environ, TZ='CET-1CEST,M3.5.0,M10.5.0/3'):
                time.tzset()
                spring = datetime.datetime(2026, 3, 29, 1, 0)
                self.assertTrue(jobs.tonight(spring, 5))
                self.assertFalse(jobs.tonight(spring, 6))
        finally:
            time.tzset()


class Games(unittest.TestCase):
    def test_processes(self):
        brew = (
            '/opt/homebrew/Cellar/python@3.14/3.14.0/Frameworks/Python.framework/Versions/3.14/'
            'Resources/Python.app/Contents/MacOS/Python'
        )
        duel = 'com.dnabusleyllc.magictable.Duel'
        java = '/opt/homebrew/opt/openjdk@21/bin/java -Xmx3g -Ddir=/a b/games/1 -cp a.jar:b.jar'
        for command in (
            f'{brew} play.py decks/red.txt decks/auras.txt --ada ai',
            f'{brew} /a/work/play.py decks/red.txt',
            '/usr/bin/python3.9 -u /Users/A Name/q/work/play.py',
            'python3 tools/formats.py --model x',
            f'{java} {duel}',
            f'java -cp x {duel}',
            f'{java} com.dnabusleyllc.magictable.app.Engine$Guard {duel} -Dx',
        ):
            with self.subTest(command):
                self.assertTrue(jobs.games(f'  10    20 {command}\n', None))
                self.assertTrue(jobs.games(f'10 20 {command}', 21))
                self.assertFalse(jobs.games(f'10 20 {command}', 20))
        for command in (
            '/bin/zsh -c python3 play.py decks/red.txt',
            f'/bin/sh -c {brew} play.py',
            f'zsh -c java {duel}',
            f'/bin/bash -lc java -cp x {duel}',
            'vim play.py',
            '/usr/bin/vim tools/formats.py',
            "python3 -c print(open('play.py').read())",
            'python3 tools/jobs.py status',
            'python3 other.py --like play.py',
            'python3 bench.py /a/play.py',
            'python3 replay.py',
            f'grep -r {duel} src',
            f'java -cp x {duel}Test',
            'pgrep -f play.py',
        ):
            with self.subTest(command):
                self.assertFalse(jobs.games(f'10 20 {command}\n', None))
        self.assertFalse(jobs.games('', None))


class Round(Queue):
    def test_mark_from_main(self):
        theirs = _spec('001-a', [FORMAT.replace('below=60', 'below=99')])
        head = self.pr(5, '001-a', [FORMAT], branch_spec=theirs)
        self.wake()
        self.assertEqual(self.ran()[0]['head'], head)
        self.assertIn(f'Job: `{FORMAT}`', self.posted(5)[0])
        self.assertIn('below 60%', self.posted(5)[0])
        # the branch cannot add a job that main does not name
        self.pr(6, '002-b', [], branch_spec=_spec('002-b', [FORMAT]))
        self.wake()
        self.assertEqual(len(self.ran()), 1)

    def test_order(self):
        self.pr(3, '001-a', [BENCH])
        self.pr(9, '002-b', [FORMAT])
        self.pr(7, '003-c', [FORMAT])
        self.wake()
        first = self.ran()[0]
        self.assertIn('003-c.txt', self.git('ls-tree', '--name-only', first['head']))
        # what the others wait for was written down before it started
        state = json.loads(first['state'])
        self.assertEqual(
            state['waiting'],
            [
                'format test for spec 002 (pull request 9): one job at a time',
                'benchmark for spec 001 (pull request 3): one job at a time',
            ],
        )
        self.assertEqual(state['running']['pr'], 7)
        self.assertEqual(len(self.ran()), 1)
        self.wake()
        self.assertIn('002-b.txt', self.git('ls-tree', '--name-only', self.ran()[1]['head']))
        # a benchmark that waits for the night does not hold up a later one that can start
        self.clock(NOON)
        self.pr(11, '004-d', [FORMAT])
        self.wake()
        self.assertEqual(self.state()['running'], None)
        self.assertIn('004-d.txt', self.git('ls-tree', '--name-only', self.ran()[2]['head']))
        self.assertIn('pull request 3): it runs at night', self.state()['waiting'][0])

    def test_nothing_to_do(self):
        for down in (False, True):
            self.github['down'] = down
            self.save_github()
            self.wake()
        self.load_github()
        self.github['down'] = False
        self.save_github()
        # with no job nothing is asked of the model server, nor listed as waiting
        _write(self.path('wrong'), 'LM Studio does not answer at 127.0.0.1:1234.')
        self.wake()
        self.assertEqual(self.ran(), [])
        self.assertFalse([x for x in self.calls('gh') if '"comment"' in x])
        self.assertEqual(self.calls('osascript'), [])
        self.assertEqual(self.state()['waiting'], [])
        self.assertTrue(self.state()['looked'])

    def test_not_ready(self):
        self.pr(5, '001-a', [FORMAT])
        note = lambda: [x for x in self.calls('osascript') if 'display notification' in x]
        first = 'google/gemma-3-4b is not loaded in LM Studio.'
        _write(self.path('wrong'), first)
        self.wake()
        self.wake()
        self.assertEqual(len(note()), 1)
        self.assertIn(first, ' '.join(self.calls('osascript')))
        self.assertEqual(self.state()['waiting'][0].split(': ')[1], first)
        _write(self.path('wrong'), 'Java 21 or newer was not found.')
        self.wake()
        self.assertEqual(len(note()), 2)
        self.assertEqual(self.ran(), [])
        self.assertEqual(self.posted(5), [])
        _write(self.path('wrong'), '')
        self.mode('ok')
        self.wake()
        self.assertEqual(len(self.ran()), 1)
        # it was fine in between, so the same trouble is news again
        self.pr(6, '002-b', [FORMAT])
        _write(self.path('wrong'), 'Java 21 or newer was not found.')
        self.wake()
        self.assertEqual(len(note()), 3)

    def test_benchmark_waits(self):
        self.pr(5, '001-a', [BENCH])
        self.clock(NOON)
        self.wake()
        self.assertEqual(self.ran(), [])
        self.assertIn('needs 5 hours before 07:00', self.state()['waiting'][0])
        self.assertIsNone(self.state()['next'])
        self.clock(NIGHT.replace(hour=2, minute=1))
        self.wake()
        self.assertEqual(self.ran(), [])
        self.clock(NIGHT)
        self.run_cli('turn', 'build', '029')
        self.wake()
        self.assertEqual(self.ran(), [])
        self.assertIn('spec 029 has the turn to build', self.state()['waiting'][0])
        # a format test neither waits for the night nor for a build
        self.clock(NOON)
        self.run_cli('turn', 'build', '029')
        self.pr(6, '002-b', [FORMAT])
        self.wake()
        self.assertEqual(len(self.ran()), 1)
        self.assertIn('tools/formats.py', self.ran()[0]['argv'][0])
        # nor does anything start next to a game that was started by hand
        self.clock(NIGHT)
        self.run_cli('turn', 'done', '029')
        _write(self.path('ps.more'), '50 60 python3 play.py decks/red.txt\n')
        self.wake()
        self.assertEqual(len(self.ran()), 1)
        self.assertIn('did not start', self.state()['waiting'][0])
        os.remove(self.path('ps.more'))
        self.wake()
        self.assertEqual(len(self.ran()), 2)

    def test_only_comments(self):
        self.pr(5, '001-a', [FORMAT, BENCH])
        before = self.git('ls-remote', 'origin')
        self.wake()
        self.wake()
        self.assertEqual(len(self.posted(5)), 2)
        for line in self.calls('gh'):
            args = json.loads(line)
            if args[0] == 'api':
                self.assertEqual(len(args), 2)  # no field and no method, so it only reads
            else:
                self.assertIn(
                    args[:2],
                    [['repo', 'view'], ['pr', 'list'], ['pr', 'view'], ['pr', 'comment']],
                )
        used = set()
        for line in self.calls('git'):
            words = line.split()
            words = words[2:] if words[0] == '-C' else words
            used.add(' '.join(words[:2]) if words[0] == 'worktree' else words[0])
        self.assertEqual(used, {'fetch', 'show', 'worktree add', 'ls-files', 'worktree remove'})
        self.assertEqual(self.git('ls-remote', 'origin'), before)


class Run(Queue):
    def test_worktree(self):
        head = self.pr(5, '001-a', [BENCH])
        # the branch has moved on since GitHub was asked: the commit it named is measured
        self.git('checkout', '-q', 'spec/001-a')
        _write(os.path.join(self.main, 'later.txt'), 'later')
        self.commit('later')
        self.git('checkout', '-q', 'main')
        self.git('checkout', '-q', '-b', 'mine')
        _write(os.path.join(self.main, 'scratch.txt'), 'unsaved')
        _write(os.path.join(self.main, 'play.py'), 'changed')
        before = self.git('status', '--porcelain'), self.git('rev-parse', 'HEAD')
        self.wake()
        ran = self.ran()[0]
        self.assertEqual(ran['head'], head)
        self.assertEqual(ran['cwd'], self.path('queue', 'work'))
        self.assertEqual(ran['stdin'], '')
        self.assertTrue(ran['group'])
        self.assertEqual(ran['argv'][0], self.path('queue', 'work', 'play.py'))
        self.assertEqual(ran['argv'][1:3], ['decks/red.txt', 'decks/control_lantern.txt'])
        self.assertIn('--save', ran['argv'])
        self.assertEqual(self.git('rev-parse', '--abbrev-ref', 'HEAD'), 'mine')
        self.assertEqual((self.git('status', '--porcelain'), self.git('rev-parse', 'HEAD')), before)
        self.assertTrue(self.calls('caffeinate')[0].startswith('-i -w '))

    def test_cleans_up(self):
        for number, name, mode in (
            (5, '001-a', 'ok'),
            (6, '002-b', 'error'),
            (7, '003-c', 'leave'),
        ):
            head = self.pr(number, name, [BENCH])
            self.mode(mode)
            # a game of the same name is there already, and stays as it is
            self.wake()
            self.assertFalse(os.path.exists(self.path('queue', 'work')), mode)
            self.assertEqual(self.git('worktree', 'list').count('\n'), 0)
            games = os.path.join(self.main, 'games')
            found = [_read(games, f'{g}/summary.json') for g in sorted(os.listdir(games))]
            self.assertIn(head, found)
        self.assertEqual(len(os.listdir(os.path.join(self.main, 'games'))), 3)
        # the failed run saved no record. The other two are both there
        results = self.path('queue', 'results')
        self.assertEqual(sorted(os.listdir(results)), ['20261228-red-2.json', '20261228-red.json'])
        # a Java that the program left behind is ended
        self.assertEqual(self.alive(), [])
        self.assertIn('pass', self.state()['done']['7-benchmark'])
        # when the games cannot be moved, the folder is put aside with them in it
        shutil.rmtree(os.path.join(self.main, 'games'))
        self.mode('ok')
        self.pr(8, '004-d', [BENCH])
        _write(os.path.join(self.main, 'games'), 'in the way')
        self.wake()
        self.assertEqual(
            os.listdir(self.path('queue', 'kept', 'games')), ['20261228-010000-1-5000']
        )
        self.assertEqual(len(self.posted(8)), 1)
        # which does not stop the next job
        os.remove(os.path.join(self.main, 'games'))
        self.pr(9, '005-e', [BENCH])
        self.wake()
        self.assertEqual(len(self.ran()), 5)
        self.assertEqual(os.listdir(os.path.join(self.main, 'games')), ['20261228-010000-1-5000'])

    def test_once(self):
        self.pr(5, '001-a', [BENCH])
        for hour, mode in ((0, 'ok'), (1, 'error')):
            self.clock(NIGHT.replace(hour=hour))
            self.mode(mode)
            self.assertEqual(self.run_cli('again', '5', 'benchmark')[0], 1 if mode == 'ok' else 0)
            self.wake()
            self.wake()
            self.assertEqual(len(self.ran()), 1 if mode == 'ok' else 2)
            # a new commit with a new mark does not start it again
            self.git('checkout', '-q', 'spec/001-a')
            _write(os.path.join(self.main, 'more.txt'), mode)
            head = self.commit('more')
            self.git('checkout', '-q', 'main')
            self.load_github()
            pr = self.github['prs'][0]
            pr['headRefOid'] = head
            pr['comments'].append(dict(author=dict(login=OWNER), body=f'Reviewed: {head}'))
            self.github['pushes']['spec/001-a'] = [push(head)]
            self.save_github()
            self.wake()
            self.assertEqual(len(self.ran()), 1 if mode == 'ok' else 2)
        self.assertEqual(self.run_cli('again', '5', 'format-test')[0], 1)
        self.assertEqual(self.run_cli('again', '5', 'benchmark')[0], 0)
        self.clock(NIGHT.replace(minute=30))
        self.wake()
        self.assertEqual(self.ran()[2]['head'], head)
        self.assertEqual(len(self.posted(5)), 3)

    def test_cut_short(self):
        self.pr(5, '001-a', [BENCH])
        self.mode('sleep')
        wake = self.started()
        self.assertEqual(self.run_cli('again', '5', 'benchmark')[0], 1)
        # a second round while the first goes on does nothing
        asked = len(self.calls('gh'))
        self.wake()
        self.assertEqual(len(self.calls('gh')), asked)
        self.assertEqual(len(self.alive()), 2)
        wake.kill()
        wake.wait()
        self.assertEqual(len(self.alive()), 2)
        self.wake()
        self.assertEqual(self.alive(), [])
        self.assertTrue(os.path.exists(self.path('interrupted')))
        self.wake()
        self.assertEqual(len(self.ran()), 1)
        [text] = self.posted(5)
        self.assertIn(': no result**', text)
        self.assertIn('The computer or the queue stopped while it ran.', text)
        self.assertEqual(os.listdir(os.path.join(self.main, 'games')), ['20261228-010000-1-5000'])
        self.assertEqual(os.listdir(self.path('queue', 'results')), ['20261228-red.json'])
        self.assertFalse(os.path.exists(self.path('queue', 'work')))


class Report(Queue):
    def reason(self, number, name, line=BENCH):
        self.pr(number, name, [line])
        self.clock(NIGHT)
        self.wake()
        self.wake()
        [text] = self.posted(number)
        kind = 'Benchmark' if line == BENCH else 'Format test'
        self.assertIn(f'**{kind} for spec {name[:3]}: no result**', text)
        self.assertIn(' It will not be run again by itself.', text)
        self.assertNotIn(self.tmp, text)
        self.assertEqual(self.alive(), [])
        return text.split('\n\n')[1].split(' It will not')[0]

    def test_no_result(self):
        self.mode('error')
        self.assertEqual(self.reason(5, '001-a'), 'The program ended with an error.')
        # the queue ends it: the stand-in exits 0 as play.py and 1 as tools/formats.py
        _write(self.path('later'), str(NIGHT.replace(hour=7).timestamp() - time.time()))
        self.mode('sleep')
        self.assertEqual(self.reason(6, '002-b'), 'It was still running at 07:00.')
        os.remove(self.path('started'))
        later = NIGHT + datetime.timedelta(hours=jobs.FORMAT_HOURS)
        _write(self.path('later'), str(later.timestamp() - time.time()))
        self.assertEqual(self.reason(7, '003-c', FORMAT), 'It ran longer than 3 hours.')
        os.remove(self.path('started'))
        os.remove(self.path('later'))
        for number, name, line in ((8, '004-d', BENCH), (9, '005-e', FORMAT)):
            self.pr(number, name, [line])
            self.clock(NIGHT)
            wake = self.started()
            self.assertEqual(self.run_cli('stop')[0], 0)
            self.assertEqual(wake.wait(20), 0)
            self.run_cli('resume')
            [text] = self.posted(number)
            self.assertIn('The owner stopped it. It will not be run again by itself.', text)
            os.remove(self.path('started'))
        # a commit that is not there
        self.mode('ok')
        head = self.pr(10, '006-f', [BENCH])
        self.load_github()
        self.github['prs'][-1].update(headRefName='spec/006-f', headRefOid='1' * 40)
        self.github['prs'][-1]['comments'] = [
            dict(author=dict(login=OWNER), body=f'Reviewed: {"1" * 40}')
        ]
        self.github['pushes']['spec/006-f'] = [push('1' * 40)]
        self.save_github()
        self.clock(NIGHT)
        self.wake()
        self.assertNotEqual(head, '1' * 40)
        self.assertIn('The code could not be checked out.', self.posted(10)[0])
        # what judge and saved say is the reason too
        for number, name, program, said in (
            (11, '007-g', '', 'The run saved no result.'),
            (12, '008-h', BROKEN, 'The result could not be read.'),
        ):
            _write(os.path.join(self.main, 'play.py'), program)
            self.commit('a program that goes wrong')
            self.assertEqual(self.reason(number, name), said)

    def test_limits(self):
        """Both sides of 07:00 and of 3 hours."""
        for kind, since, ends in (
            ('benchmark', NIGHT, NIGHT.replace(hour=7)),
            ('benchmark', NIGHT.replace(day=27, hour=23, minute=30), NIGHT.replace(hour=7)),
            ('format-test', NOON, NOON.replace(hour=15)),
        ):
            job = dict(kind=kind, since=since.timestamp())
            proc = mock.Mock(poll=mock.Mock(side_effect=[None, None, 0]))
            times = [ends.timestamp() - 1, ends.timestamp()]
            with mock.patch.object(jobs, '_time', side_effect=times):
                with mock.patch.object(jobs, '_load', return_value=dict(running=dict(stop=False))):
                    why = jobs._wait(job, proc)
            self.assertIn('07:00' if kind == 'benchmark' else '3 hours', why)
            self.assertEqual(proc.poll.call_count, 2)

    def test_post_again(self):
        self.pr(5, '001-a', [FORMAT])
        self.github = self.load_github()
        self.github['post'] = 'fail'
        self.save_github()
        self.wake()
        self.assertEqual(self.posted(5), [])
        self.assertEqual(len(self.state()['unposted']), 1)
        # also when paused, and for a pull request that was closed meanwhile
        self.run_cli('pause')
        self.load_github()
        self.github.update(post='arrive')
        self.github['prs'][0]['state'] = 'CLOSED'
        self.save_github()
        self.wake()
        self.assertEqual(len(self.posted(5)), 1)
        self.assertEqual(len(self.state()['unposted']), 1)
        self.load_github()
        self.github['post'] = 'ok'
        self.save_github()
        self.wake()
        self.wake()
        self.assertEqual(len(self.posted(5)), 1)
        self.assertEqual(self.state()['unposted'], [])
        self.assertEqual(len(self.ran()), 1)
        self.assertEqual(len([x for x in self.calls('gh') if '"comment"' in x]), 2)

    def test_text(self):
        commit = 'ea8d519adcf1b5d14953303139c620fab3f1bcdd'
        line = (
            'benchmark ada=red ben=control_lantern games=100 hours=5 plain-above=12 help-above=46'
        )
        run = '5-benchmark 20261226-230512'
        text = jobs.comment('013', 'benchmark', commit, line, run, 'too close to call', '| t |')
        self.assertEqual(
            text,
            '<!-- magic-table-job 5-benchmark 20261226-230512 -->\n'
            '**Benchmark for spec 013: too close to call**\n\n'
            '| t |\n\n'
            f'Commit {commit}. Job: `{line}`\n'
            'Run by tools/jobs.py. It does not merge or approve. The owner decides.',
        )
        text = jobs.comment(
            '022', 'format-test', commit, FORMAT, run, 'no result', 'The owner stopped it.'
        )
        self.assertIn('**Format test for spec 022: no result**\n\n', text)
        self.assertIn('\n\nThe owner stopped it. It will not be run again by itself.\n\n', text)
        for text in [text]:
            self.assertNotIn(os.path.expanduser('~'), text)
            self.assertNotIn(ROOT, text)
        # a real round, where the program printed a path
        self.mode('error')
        self.pr(5, '001-a', [BENCH])
        self.wake()
        self.assertNotIn(self.tmp, self.posted(5)[0])
        self.assertIn('Trouble in ' + self.tmp, ''.join(self.logs()))

    def logs(self):
        folder = self.path('queue', 'logs')
        return [_read(folder, name) for name in os.listdir(folder)]


class Control(Queue):
    def test_pause_and_stop(self):
        self.assertEqual(jobs._GRACE, 1.5)
        self.pr(5, '001-a', [BENCH])
        self.run_cli('pause')
        self.wake()
        self.assertEqual(self.ran(), [])
        self.run_cli('resume')
        self.mode('sleep')
        wake = self.started()
        self.run_cli('pause')
        time.sleep(0.3)
        self.assertIsNone(wake.poll())
        self.assertEqual(len(self.alive()), 2)
        self.assertEqual(self.run_cli('stop')[0], 0)
        self.assertEqual(wake.wait(20), 0)
        self.assertTrue(os.path.exists(self.path('interrupted')))
        self.assertTrue(self.state()['paused'])
        self.assertEqual(self.alive(), [])
        # one that ignores the interrupt is killed after the grace, with what it started
        os.remove(self.path('started'))
        self.run_cli('resume')
        self.mode('ignore')
        self.pr(6, '002-b', [BENCH])
        wake = self.started()
        before = time.monotonic()
        self.run_cli('stop')
        self.assertEqual(wake.wait(20), 0)
        self.assertGreaterEqual(time.monotonic() - before, 1.4)
        self.assertEqual(self.alive(), [])
        self.assertIn('The owner stopped it.', self.posted(6)[0])
        # with no round to do it, stop ends what is left itself
        os.remove(self.path('started'))
        self.run_cli('resume')
        self.mode('sleep')
        self.pr(7, '003-c', [BENCH])
        wake = self.started()
        wake.kill()
        wake.wait()
        self.run_cli('stop')
        self.assertEqual(self.alive(), [])
        self.assertIn('The owner stopped it.', self.posted(7)[0])

    def test_only_its_own(self):
        """A game from the owner and an editor in work/ are left alone."""
        work = self.path('queue', 'work')
        ps = f'10 30 python3 {work}/play.py\n10 31 python3 play.py x\n10 32 vim {work}/play.py\n'
        ps += f'10 33 java -Ddir={work}/games/1 com.dnabusleyllc.magictable.Duel\n'
        ps += f'10 1 python3 {work}/play.py\n10 0 python3 {work}/play.py\n'
        ps += f'10 {os.getpgrp()} python3 {work}/play.py\n'
        self.assertEqual(jobs._ours(ps), [30, 33])

    def test_broken_state(self):
        self.pr(5, '001-a', [FORMAT])
        for text in ('', '{"paused": fal', '[]'):
            _write(self.path('queue', 'state.json'), text)
            for command in ('wake', 'status'):
                with self.assertRaises(SystemExit) as e:
                    self.run_cli(command)
                self.assertNotIn(self.tmp, str(e.exception))
        self.assertEqual(self.ran(), [])
        self.assertEqual(self.calls('gh'), [])

    def test_status(self):
        def status():
            code, out = self.run_cli('status')
            self.assertEqual(code, 0)
            return out.splitlines()

        self.assertEqual(status(), ['Not installed.', 'Last looked at GitHub: never'])
        _write(self.path('home', 'Library', 'LaunchAgents', jobs._LABEL + '.plist'), '')
        at = lambda h, m: NIGHT.replace(hour=h, minute=m).timestamp()
        state = dict(
            paused=True,
            waiting=['format test for spec 022 (pull request 8): one job at a time'],
            last=['format test for spec 013 (pull request 5): pass'],
            looked=at(23, 5),
            woke=at(0, 45),
            running=dict(
                kind='benchmark', number='013', pr=5, commit='ea8d519adcf1', since=at(23, 5),
                run='5-benchmark 20261226-230512',
            ),
        )  # fmt: skip
        _write(
            self.path('queue', 'logs', '5-benchmark-20261226-230512.log'),
            'Game 40 (plain): x\nGame 41 (plain): Ben won on turn 9\x1b\n   Ada: 3 decisions\n\n',
        )
        with jobs._state() as s:
            s.update(state)
        running = [
            'Paused.',
            'Running: benchmark for spec 013 (pull request 5, ea8d519) since 23:05. '
            'Game 41 (plain): Ben won on turn 9',
            'Waiting: format test for spec 022 (pull request 8): one job at a time',
            'Last: format test for spec 013 (pull request 5): pass',
            'Last looked at GitHub: 23:05',
        ]
        self.assertEqual(status(), running)
        with jobs._state() as s:
            s.update(running=None, paused=False)
        idle = running[2:]
        for minutes, late in ((15, False), (16, True)):
            self.clock(NIGHT.replace(hour=1, minute=minutes - 15))
            with jobs._state() as s:
                s['woke'] = jobs._time() - minutes * 60 + (0.5 if not late else -0.5)
            more = [f'The queue has not woken since 00:45.'] if late else []
            self.assertEqual(status()[: len(idle)], idle)
            self.assertEqual(len(status()), len(idle) + len(more), minutes)
        self.assertEqual(self.calls('gh'), [])
        self.assertEqual(self.calls('git'), [])

    def test_agent(self):
        with mock.patch.dict(os.environ, PATH='/a/bin:/usr/bin', JAVA='/a/java'):
            found = plistlib.loads(plistlib.dumps(jobs.agent()))
        self.assertEqual(found['Label'], 'com.dnabusleyllc.magic-table-jobs')
        self.assertEqual(found['StartInterval'], 300)
        self.assertEqual(found['ProcessType'], 'Interactive')
        self.assertEqual(
            found['EnvironmentVariables'], dict(PATH='/a/bin:/usr/bin', JAVA='/a/java')
        )
        self.assertEqual(
            found['ProgramArguments'], [sys.executable, os.path.abspath(jobs.__file__), 'wake']
        )
        with mock.patch.dict(os.environ, PATH='/b'):
            del os.environ['JAVA']
            self.assertEqual(jobs.agent()['EnvironmentVariables'], dict(PATH='/b'))

    def test_install(self):
        plist = self.path('home', 'Library', 'LaunchAgents', jobs._LABEL + '.plist')
        uid = f'gui/{os.getuid()}'
        self.run_cli('pause')
        self.assertEqual(self.run_cli('install')[0], 0)
        self.assertFalse(self.state()['paused'])
        with open(plist, 'rb') as f:
            self.assertEqual(plistlib.load(f), jobs.agent())
        self.assertIn(f'bootstrap {uid} {plist}', self.calls('launchctl'))
        # installed already: nothing is unloaded, which would end a running round
        os.remove(self.path('launchctl.log'))
        self.run_cli('install')
        self.assertEqual(self.calls('launchctl'), [f'print {uid}/{jobs._LABEL}'])
        with mock.patch.dict(os.environ, PATH=self.path('bin') + ':/more'):
            with jobs._lock():
                with self.assertRaises(SystemExit):
                    self.run_cli('install')
        self.assertNotIn('bootout', ' '.join(self.calls('launchctl')))
        # uninstall waits for the round, then removes
        done = threading.Event()
        with jobs._lock():
            proc = self.background('uninstall')
            time.sleep(0.5)
            self.assertIsNone(proc.poll())
            self.assertTrue(os.path.exists(plist))
        self.assertEqual(proc.wait(20), 0)
        self.assertFalse(os.path.exists(plist))
        self.assertIn(f'bootout {uid}/{jobs._LABEL}', self.calls('launchctl'))
        self.assertTrue(self.state()['paused'])
        # from a linked worktree it refuses: make finish would delete it
        _write(self.path('linked', '.git'), 'gitdir: x')
        with mock.patch.object(jobs, 'H', self.path('linked')):
            with self.assertRaises(SystemExit):
                self.run_cli('install')
        self.assertFalse(os.path.exists(plist))


class Turns(Queue):
    def turn(self, number='030'):
        code, out = self.run_cli('turn', 'build', number)
        self.assertEqual(code, 0 if out == 'yes\n' else 1)
        return out.strip()

    def test_answers(self):
        self.assertEqual(jobs.BUILD_HOURS, 2)
        self.assertEqual(self.turn('029'), 'yes')
        self.assertEqual(self.turn('030'), 'yes')
        game = self.path('ps.more')
        _write(game, '50 60 python3 play.py decks/red.txt\n')
        self.assertEqual(self.turn('031'), 'wait: a game is running that the queue did not start')
        # a turn that has not run out is renewed whatever goes on
        self.clock(NIGHT + datetime.timedelta(minutes=119))
        self.assertEqual(self.turn('029'), 'yes')
        self.clock(NIGHT + datetime.timedelta(minutes=121))
        self.assertIn('wait', self.turn('030'))  # it ran out, and 029 was renewed
        self.assertEqual(self.turn('029'), 'yes')
        os.remove(game)
        self.assertEqual(self.run_cli('turn', 'done', '029'), (0, ''))
        self.assertEqual(self.state()['turns'], {})
        # the queue's own format test is no game by hand
        work = self.path('queue', 'work')
        _write(game, f'50 60 python3 {work}/tools/formats.py\n')
        with jobs._state() as s:
            s['running'] = dict(kind='format-test')
        self.assertEqual(self.turn('031'), 'yes')
        with jobs._state() as s:
            s['running'], s['turns'] = dict(kind='benchmark'), {}
        self.assertEqual(self.turn('031'), 'wait: a benchmark is running')
        os.remove(game)
        with jobs._state() as s:
            s['running'] = None
        # a benchmark that only a turn stops is next, for 15 minutes after the round
        self.pr(5, '001-a', [BENCH])
        self.clock(NIGHT)
        self.assertEqual(self.turn('029'), 'yes')
        self.wake()
        self.assertEqual(self.turn('031'), 'wait: a benchmark is next')
        self.assertEqual(self.turn('029'), 'yes')
        self.run_cli('turn', 'done', '029')
        ended = self.state()['next']['ended']
        for seconds, said in ((899, 'wait: a benchmark is next'), (901, 'yes')):
            with mock.patch.object(jobs, '_time', return_value=ended + seconds):
                self.assertEqual(self.turn('032'), said)
                self.run_cli('turn', 'done', '032')
        self.run_cli('pause')
        self.assertEqual(self.turn('031'), 'yes')
        self.run_cli('resume')
        # it stays next for as long as the round with a format test goes on
        self.pr(6, '002-b', [FORMAT])
        self.mode('sleep')
        self.clock(NIGHT)
        wake = self.started()
        self.assertEqual(self.turn('031'), 'yes')  # it has the turn still
        with jobs._state() as s:
            s['woke'] = 0
        with mock.patch.object(jobs, '_time', return_value=time.time() + 10**6):
            self.assertEqual(self.turn('032'), 'wait: a benchmark is next')
        wake.kill()
        wake.wait()

    def test_same_moment(self):
        self.pr(5, '001-a', [BENCH])
        job = jobs._look()
        outcomes = set()
        for first in ('turn', 'start') * 2 + ('race',) * 6:
            with jobs._state() as s:
                s.update(running=None, turns={}, next=None, done={})
            barrier, said = threading.Barrier(2), {}

            def turn():
                barrier.wait()
                if first == 'start':
                    time.sleep(0.05)
                said['turn'] = jobs._turn('build', '030') == 0

            def start():
                barrier.wait()
                if first == 'turn':
                    time.sleep(0.05)
                said['start'] = jobs._choose(job, '', '') is not None

            # the lock must hold them apart also when reading and writing take long
            load = jobs._load
            slow = lambda: (load(), time.sleep(0.01))[0]
            with mock.patch.object(jobs, '_load', slow), contextlib.redirect_stdout(io.StringIO()):
                threads = [threading.Thread(target=f) for f in (turn, start)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
            self.assertNotEqual(said['turn'], said['start'], first)
            outcomes.add(said['turn'])
        self.assertEqual(outcomes, {True, False})


if __name__ == '__main__':
    if sys.argv[1:2] == ['--queue']:
        for patch in _patches(sys.argv[2]):
            patch.start()
        sys.exit(jobs._main(sys.argv[3:]))
    unittest.main()
