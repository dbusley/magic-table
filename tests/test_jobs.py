"""The queue of spec 021, in a temporary home with a local git remote and stand-ins.

Nothing here reaches GitHub or a model server: PATH holds only the stand-ins, git may only use
local folders, and measure.ready and the clock are replaced."""

import contextlib, datetime, fcntl, io, json, os, shutil, subprocess, sys, tempfile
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

# every stand-in first writes down how it was called
LOG = r"""
import json, os, sys
T = os.environ['STANDIN']
args = sys.argv[1:]
with open(os.path.join(T, os.path.basename(sys.argv[0]) + '.log'), 'a') as f:
    f.write(json.dumps(args) + '\n')
"""

GIT = r"""
os.execv(os.environ['REAL_GIT'], ['git', *args])
"""

GH = r"""
d = json.load(open(os.path.join(T, 'gh.json')))
if d['down']:
    sys.exit('no\x1b[31m network\ntry again')
if args[:2] == ['repo', 'view']:
    print(json.dumps(dict(owner=dict(id='MDQ6', login='own'))))
elif args[:2] == ['pr', 'list']:
    print(json.dumps([p for p in d['prs'] if p['state'] == 'OPEN']))
elif args[0] == 'api' and len(args) == 2:
    branch = args[1].split('ref=refs/heads/')[1].split('&')[0]
    print(json.dumps(d['pushes'].get(branch, [])))
else:
    sys.exit('not allowed')
"""

PS = r"""
if os.path.exists(os.path.join(T, 'ps.fails')):
    sys.exit('no ps')
with contextlib.suppress(OSError):
    sys.stdout.buffer.write(open(os.path.join(T, 'ps.more'), 'rb').read())
"""


def _write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    os.chmod(path, mode)


def _read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return ''


def _spec(name, lines, status='approved'):
    listed = ''.join(f'  - "{x}"\n' for x in lines)
    return f'---\nid: "{name}"\nstatus: {status}\njobs:\n{listed}---\n\n# A spec\n'


def push(head, who=OWNER):
    return dict(actor=dict(login=who), after=head, activity_type='push')


def ready_pr(number, name, head):
    """As `gh pr list --json` answers."""
    return dict(
        number=number,
        state='OPEN',
        title='Build it',
        body='It is built.',
        author=dict(id='MDQ6', is_bot=False, login=OWNER, name='An Owner'),
        baseRefName='main',
        headRefName=f'spec/{name}',
        headRefOid=head,
        isCrossRepository=False,
        statusCheckRollup=[
            dict(__typename='CheckRun', name='verify', status='COMPLETED', conclusion='SUCCESS')
        ],
        comments=[dict(author=dict(login=OWNER), body=f'Reviewed: {head}')],
    )


class Home(unittest.TestCase):
    """A home, stand-ins on PATH, a clock and measure.ready."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = {
            'PATH': self.path('bin'),
            'HOME': self.path('home'),
            'STANDIN': self.tmp,
            'REAL_GIT': REAL['git'],
            'GIT_CONFIG_GLOBAL': os.devnull,
            'GIT_CONFIG_NOSYSTEM': '1',
            'GIT_ALLOW_PROTOCOL': 'file',
            'GIT_AUTHOR_NAME': 't',
            'GIT_AUTHOR_EMAIL': 't@example.invalid',
            'GIT_COMMITTER_NAME': 't',
            'GIT_COMMITTER_EMAIL': 't@example.invalid',
        }
        for name, code in (('git', GIT), ('gh', GH), ('ps', PS), ('osascript', '')):
            text = f'#!{sys.executable}\nimport contextlib{LOG}{code}'
            _write(self.path('bin', name), text, 0o755)
        self.when, self.wrong, self.asked = NIGHT, '', 0

        def ready():
            self.asked += 1
            return self.wrong

        for patch in (
            mock.patch.dict(os.environ, env),
            mock.patch.object(jobs, 'H', self.path('main')),
            mock.patch.object(jobs, 'HOME', self.path('queue')),
            mock.patch.object(jobs, '_now', lambda: self.when),
            mock.patch.object(measure, 'ready', ready),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)

    def calls(self, name):
        return [json.loads(x) for x in _read(self.path(name + '.log')).splitlines()]

    def state_file(self, *text):
        if text:
            _write(self.path('queue', 'state.json'), *text)
        return _read(self.path('queue', 'state.json'))

    def state(self):
        return json.loads(self.state_file())


class Queue(Home):
    """Also a main folder, a remote and GitHub."""

    def setUp(self):
        super().setUp()
        self.github = dict(down=False, prs=[], pushes={})
        self.save_github()
        self.main = self.path('main')
        self.git('init', '-q', '--bare', '-b', 'main', self.path('origin.git'), at=self.tmp)
        self.git('init', '-q', '-b', 'main', self.main, at=self.tmp)
        self.git('remote', 'add', 'origin', self.path('origin.git'))
        _write(os.path.join(self.main, 'README'), 'start')
        self.commit('start')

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

    def spec(self, name, lines, status='approved'):
        _write(os.path.join(self.main, 'specs', f'{name}.md'), _spec(name, lines, status))
        self.commit(f'spec {name}')

    def pr(self, number, name, lines, branch_files={}, **change):
        """A spec on main and a pull request that is ready to be measured. Its commit."""
        self.spec(name, lines)
        self.git('checkout', '-q', '-b', f'spec/{name}')
        for rel, text in {f'{name}.txt': 'built', **branch_files}.items():
            _write(os.path.join(self.main, rel), text, 0o755)
        head = self.commit('build')
        self.git('checkout', '-q', 'main')
        self.github['prs'].append(dict(ready_pr(number, name, head), **change))
        self.github['pushes'][f'spec/{name}'] = [push(head)]
        self.save_github()
        return head

    def wake(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(jobs._main(['wake']), 0)
        return out.getvalue().splitlines()

    def notes(self):
        return [x for x in self.calls('osascript') if any('display notification' in a for a in x)]


class Blocked(unittest.TestCase):
    head = 'ea8d519adcf1b5d14953303139c620fab3f1bcdd'

    def why(self, change={}, pushes=None, spec={}, owner=OWNER, **more):
        pr = dict(ready_pr(5, '013-x', self.head), **change, **more)
        found = dict(id='013-x', status='approved', jobs=[BENCH])
        spec = None if spec is None else dict(found, **spec)
        pushes = [push(self.head)] if pushes is None else pushes
        return jobs.blocked(pr, pushes, spec, owner)

    def test_good(self):
        self.assertEqual(self.why(), '')
        self.assertEqual(self.why(isDraft=True), '')
        self.assertEqual(self.why(title='Not BLOCKED', body=''), '')
        self.assertEqual(self.why(body=None), '')
        for kind in ('branch_creation', 'force_push'):
            found = dict(push(self.head), activity_type=kind)
            self.assertEqual(self.why(pushes=[found, push('0' * 40, 'other')]), '')
        status = dict(__typename='StatusContext', context='ci', state='SUCCESS')
        self.assertEqual(self.why(statusCheckRollup=[status]), '')

    def test_each_reason(self):
        head, other = self.head, dict(login='other')
        good = dict(status='COMPLETED', conclusion='SUCCESS')
        closed, base = 'it is not open', 'it is not against main'
        author, mine = 'someone else opened it', 'BLOCKED'
        fork, name = 'its branch is in a fork', 'its branch is not named spec/ID'
        last = 'the last push was not by the owner, or left another commit'
        lost = 'its spec is not on main'
        status, none = 'its spec is not approved', 'its spec names no job'
        checks = 'its checks have not all passed'
        mark = 'it has no review mark for this commit'
        # branches that must never reach a path, a question to GitHub or git
        names = (
            'docs/013-x',
            'spec/013-x/../y',
            'spec/013-x\n',
            'spec/013-X',
            'spec/013-x y',
            'spec/013-x&ref=main',
            'spec/13-x',
            'spec/013-',
            'spec/\u0660\u0661\u0663-x',
            'x/spec/013-x',
            '-spec/013-x',
            '',
            None,
        )
        cases = [
            (dict(change=dict(state='CLOSED')), closed),
            (dict(change=dict(state='MERGED')), closed),
            (dict(change=dict(state=None)), closed),
            (dict(change=dict(baseRefName='dev')), base),
            (dict(change=dict(baseRefName='main2')), base),
            (dict(change=dict(author=other)), author),
            (dict(change=dict(author=dict(login='OWN'))), author),
            (dict(change=dict(author=None)), author),
            (dict(change=dict(author=None), owner=None), author),
            (dict(change=dict(title='BLOCKED: spec 013')), 'it is ' + mine),
            (dict(change=dict(title='  BLOCKED')), 'it is ' + mine),
            (dict(change=dict(body='\nBLOCKED. See the note.')), 'it is ' + mine),
            (dict(change=dict(isCrossRepository=True)), fork),
            (dict(change=dict(isCrossRepository=None)), fork),
            (dict(change=dict(isCrossRepository=0)), fork),
            *[(dict(change=dict(headRefName=x)), name) for x in names],
            (dict(change=dict(headRefOid=None)), 'its commit is not known'),
            (dict(change=dict(headRefOid='main')), 'its commit is not known'),
            (dict(change=dict(headRefOid=head[:7])), 'its commit is not known'),
            (dict(change=dict(headRefOid=head + '\n')), 'its commit is not known'),
            (dict(pushes=[push(head, 'other'), push(head)]), last),
            (dict(pushes=[dict(push(head), actor=None)]), last),
            (dict(pushes=[push('0' * 40), push(head)]), last),
            (dict(pushes=[]), last),
            (dict(spec=None), lost),
            (dict(spec=dict(id='014-y')), lost),
            (dict(spec=dict(id='013-x-2')), lost),
            (dict(spec=dict(status='draft')), status),
            (dict(spec=dict(status='implemented')), status),
            (dict(spec=dict(status='not approved')), status),
            (dict(spec=dict(jobs=[])), none),
            (dict(change=dict(statusCheckRollup=[])), checks),
            (dict(change=dict(statusCheckRollup=None)), checks),
            (dict(change=dict(comments=[])), mark),
            (dict(change=dict(comments=None)), mark),
        ]
        for bad in (
            dict(status='COMPLETED', conclusion='FAILURE'),
            dict(status='COMPLETED', conclusion='SKIPPED'),
            dict(status='COMPLETED', conclusion='NEUTRAL'),
            dict(status='IN_PROGRESS', conclusion=''),
            dict(status='IN_PROGRESS', conclusion='SUCCESS'),
            dict(status='QUEUED', conclusion=''),
            dict(state='PENDING'),
            dict(state='ERROR'),
            dict(state='FAILURE'),
            dict(state='EXPECTED'),
            {},
        ):
            # one bad check is enough, wherever it is
            cases.append((dict(change=dict(statusCheckRollup=[good, bad])), checks))
            cases.append((dict(change=dict(statusCheckRollup=[bad, good])), checks))
        for case, reason in cases:
            with self.subTest(case=case):
                self.assertEqual(self.why(**case), reason)

    def test_review_mark(self):
        mark = f'Reviewed: {self.head}'

        def why(*comments):
            found = [dict(author=dict(login=who), body=body) for body, who in comments]
            return self.why(comments=found)

        for body in (mark, mark + '\n', mark + '\r\n'):
            self.assertEqual(why((body, OWNER)), '')
        self.assertEqual(why(('first', 'other'), (mark, OWNER), ('last', OWNER)), '')
        for body, who in (
            (mark, 'other'),
            (mark, 'own[bot]'),
            (mark, 'Own'),
            (f'Reviewed: {self.head[:7]}', OWNER),
            (f'Reviewed: {self.head[:-1]}', OWNER),
            (mark + '0', OWNER),
            (f'Reviewed: {"0" * 40}', OWNER),
            (f'reviewed: {self.head}', OWNER),
            (f'Reviewed:  {self.head}', OWNER),
            (mark + '\nbut see below', OWNER),
            ('I think:\n' + mark, OWNER),
            ('I think: ' + mark, OWNER),
            (mark + ' not', OWNER),
            (f'`{mark}`', OWNER),
            (f'> {mark}', OWNER),
            (None, OWNER),
        ):
            with self.subTest(body=body, who=who):
                self.assertNotEqual(why((body, who)), '')
        self.assertNotEqual(self.why(comments=[dict(author=None, body=mark)]), '')


class Night(unittest.TestCase):
    def test_edges(self):
        def at(h, m=0, hours=4, second=0):
            return jobs.tonight(datetime.datetime(2026, 12, 28, h, m, second), hours)

        self.assertEqual(jobs.NIGHT, (23, 7))
        self.assertFalse(at(22, 59))
        self.assertTrue(at(23, 0))
        self.assertTrue(at(0, 0))
        self.assertTrue(at(3, 0))
        self.assertFalse(at(3, 0, second=1))
        self.assertFalse(at(3, 1))
        self.assertFalse(at(12, 0))
        self.assertFalse(at(7, 0, 0))
        self.assertFalse(at(22, 0, 1))
        self.assertTrue(at(6, 0, 1))
        self.assertFalse(at(6, 1, 1))
        self.assertTrue(at(6, 59, 0))
        self.assertTrue(at(23, 30, 7))
        self.assertTrue(at(0, 0, 7))
        self.assertFalse(at(0, 30, 7))
        # the night on which the clocks go forward is an hour shorter, the other one longer
        try:
            with mock.patch.dict(os.environ, TZ='CET-1CEST,M3.5.0,M10.5.0/3'):
                time.tzset()
                spring = datetime.datetime(2026, 3, 29, 1, 0)
                self.assertTrue(jobs.tonight(spring, 5))
                self.assertFalse(jobs.tonight(spring, 6))
                self.assertTrue(jobs.tonight(datetime.datetime(2026, 3, 28, 23, 0), 7))
                self.assertFalse(jobs.tonight(datetime.datetime(2026, 3, 28, 23, 0), 8))
                autumn = datetime.datetime(2026, 10, 25, 1, 0)
                self.assertTrue(jobs.tonight(autumn, 7))
                self.assertTrue(jobs.tonight(datetime.datetime(2026, 10, 24, 23, 0), 9))
                # the half past two that comes a second time
                first = datetime.datetime(2026, 10, 25, 2, 30)
                self.assertTrue(jobs.tonight(first, 5))
                self.assertFalse(jobs.tonight(first.replace(fold=1), 5))
        finally:
            time.tzset()


class Games(Home):
    def test_processes(self):
        brew = (
            '/opt/homebrew/Cellar/python@3.14/3.14.0/Frameworks/Python.framework/Versions/3.14/'
            'Resources/Python.app/Contents/MacOS/Python'
        )
        duel = 'com.dnabusleyllc.magictable.Duel'
        guard = 'com.dnabusleyllc.magictable.app.Engine$Guard'
        java = '/opt/homebrew/opt/openjdk@21/bin/java -Xmx3g -Ddir=/a b/games/1 -cp a.jar:b.jar'
        tools = 'formats several advice attacks steps walkers target_first'.split()
        # spec 043 lets the app keep the one that lists models, which asks none
        for command in (
            f'{brew} play.py decks/red.txt decks/auras.txt --ada ai',
            f'{brew} /a/work/play.py decks/red.txt',
            *[f'{brew} tools/{t}.py --model x' for t in tools],
            f'{brew} /a/b c/pilot.py seat',
            'python3 pilot.py seat',
            'python3 pilot.py load',
            '/usr/bin/python3.9 -u /Users/A Name/q/work/play.py',
            '/usr/bin/python3 -u -I ./play.py',
            '/Users/A Name/venv/bin/python play.py',
            'python3 play.py',
            f'{java} {duel}',
            f'java -cp x {duel}',
            f'java {duel} 5000',
            f'{java} {guard} {duel} -Dx',
        ):
            with self.subTest(command):
                self.assertTrue(jobs.games(f'  10    20 {command}\n', None))
                self.assertTrue(jobs.games(f'10 20 {command}', 21))
                self.assertFalse(jobs.games(f'10 20 {command}', 20))
        for command in (
            '/bin/zsh -c python3 play.py decks/red.txt',
            f'/bin/sh -c {brew} play.py',
            '/bin/sh /usr/bin/python3 play.py',
            f'zsh -c java {duel}',
            f'/bin/bash -lc java -cp x {duel}',
            '-zsh python3 play.py',
            '/bin/zsh -c .venv/python3 play.py',
            'python3 server --open a/play.py',
            'vim play.py',
            '/usr/bin/vim tools/formats.py',
            "python3 -c print(open('play.py').read())",
            'python3 tools/jobs.py wake',
            'python3 other.py --like play.py',
            'python3 bench.py /a/play.py',
            'python3 replay.py',
            'python3 tools/autopilot.py',
            'python3 tools/autopilot.py seat',
            'python3 pilot.py',
            'python3 pilot.py models',
            f'{brew} /a/work/pilot.py models',
            'python3 pilot.py seats',
            'python3 pilot.py --seat',
            'python3 pilot.pyc seat',
            'python3 play.pyc',
            'python3 play_py',
            f'grep -r {duel} src',
            f'java -cp x {duel}Test',
            f'java -cp x {duel}$Inner',
            'java -cp x com/dnabusleyllc/magictable/Duel',
            f'javac {duel}',
            f'java -Dmain={duel}',
            'java -cp x com.dnabusleyllc.magictable-Duel',
            'pgrep -f play.py',
            'caffeinate -i python3 play.py',
        ):
            with self.subTest(command):
                self.assertFalse(jobs.games(f'10 20 {command}\n', None))
        self.assertFalse(jobs.games('', None))
        # any line of the whole list counts, also after the queue's own group
        lines = '  1 1 /sbin/launchd\n 10 20 python3 play.py\n 11 30 vim\n'
        self.assertTrue(jobs.games(lines, None))
        self.assertFalse(jobs.games(lines, 20))
        self.assertTrue(jobs.games(lines + ' 12 40 python3 play.py\n', 20))
        self.real_ps()

    def real_ps(self):
        """The real ps, with the arguments of the queue, on a program that a test started."""
        _write(self.path('long', 'x' * 100, 'play.py'), 'import time\ntime.sleep(60)\n')
        os.mkdir(self.path('main'))
        os.remove(self.path('bin', 'ps'))
        os.symlink(REAL['ps'], self.path('bin', 'ps'))
        args = [sys.executable, self.path('long', 'x' * 100, 'play.py'), 'y' * 300]
        proc = subprocess.Popen(args, start_new_session=True)
        try:
            end = time.monotonic() + 30
            while True:
                # only this test's process, so that a real game cannot change the answer
                ours = '\n'.join(x for x in jobs._ps().split('\n') if self.tmp in x)
                if 'y' * 300 in ours or time.monotonic() > end:
                    break
                time.sleep(0.05)
            self.assertIn('y' * 300, ours)
            self.assertTrue(jobs.games(ours, None))
            self.assertFalse(jobs.games(ours, proc.pid))
        finally:
            proc.kill()
            proc.wait()


class Round(Queue):
    def test_mark_from_main(self):
        theirs = _spec('001-a', [FORMAT, BENCH])
        self.pr(5, '001-a', [FORMAT], branch_files={'specs/001-a.md': theirs})
        would = 'Would run: format test for spec 001 (pull request 5)'
        self.assertEqual(self.wake(), [would])
        # the branch cannot add a job that main does not name, nor approve itself
        approved = _spec('002-b', [FORMAT])
        self.pr(6, '002-b', [], branch_files={'specs/002-b.md': approved})
        self.assertEqual(self.wake(), [would])
        # main is what origin says now, whatever this folder has
        other = self.path('other')
        self.git('clone', '-q', self.path('origin.git'), other, at=self.tmp)
        _write(os.path.join(other, 'specs', '001-a.md'), _spec('001-a', [FORMAT], 'draft'))
        self.git('commit', '-q', '-am', 'back to draft', at=other)
        self.git('push', '-q', 'origin', 'HEAD:main', at=other)
        line = 'format test for spec 001 (pull request 5): its spec is not approved'
        self.assertEqual(self.wake(), [line])
        # nor does a change in this folder that was not pushed
        _write(os.path.join(self.main, 'specs', '001-a.md'), _spec('001-a', [BENCH]))
        self.git('commit', '-q', '-am', 'only here')
        self.assertEqual(self.wake(), [line])

    def test_names_that_look_like_main(self):
        """A tag or a branch named like main cannot take its place (4.2)."""
        self.pr(5, '001-a', [FORMAT])
        would = 'Would run: format test for spec 001 (pull request 5)'
        # a commit that approves another job, as a branch would like it
        self.git('checkout', '-q', '-b', 'other')
        _write(os.path.join(self.main, 'specs', '001-a.md'), _spec('001-a', [BENCH]))
        self.git('commit', '-q', '-am', 'another mark')
        other = self.git('rev-parse', 'HEAD')
        self.git('checkout', '-q', 'main')
        for ref in (
            'refs/tags/origin/main',
            'refs/tags/main',
            'refs/heads/origin/main',
            'refs/origin/main',
            'refs/tags/refs/remotes/origin/main',
            'refs/heads/refs/remotes/origin/main',
        ):
            with self.subTest(ref):
                self.git('update-ref', ref, other)
                try:
                    self.assertEqual(self.wake(), [would])
                finally:
                    self.git('update-ref', '-d', ref)

    def another_mark(self):
        """A pull request, and a commit on the side whose spec names another job. Both commits."""
        self.pr(5, '001-a', [FORMAT])
        good = self.git('rev-parse', 'HEAD')
        self.git('checkout', '-q', '-b', 'other')
        _write(os.path.join(self.main, 'specs', '001-a.md'), _spec('001-a', [BENCH]))
        self.git('commit', '-q', '-am', 'another mark')
        other = self.git('rev-parse', 'HEAD')
        self.git('push', '-q', 'origin', 'other')
        self.git('checkout', '-q', 'main')
        return good, other

    def clone(self):
        folder = self.path('clone')
        self.git('clone', '-q', self.path('origin.git'), folder, at=self.tmp)
        return folder

    @contextlib.contextmanager
    def after_the_fetch(self, *args, at):
        """Somebody runs git between the queue's fetch and what it does next."""
        git = jobs._git

        def then(*queue):
            out = git(*queue)
            if queue[0] == 'fetch':
                self.git(*args, at=at)
            return out

        with mock.patch.object(jobs, '_git', then):
            yield

    def test_origin_main_is_not_read(self):
        good, other = self.another_mark()
        clone, would = self.clone(), ['Would run: format test for spec 001 (pull request 5)']
        move = ('update-ref', 'refs/remotes/origin/main', other)
        with mock.patch.object(jobs, 'H', clone):
            self.git(*move, at=clone)
            self.assertEqual(self.wake(), would)
            with self.after_the_fetch(*move, at=clone):
                self.assertEqual(self.wake(), would)
        self.assertEqual(self.git('rev-parse', 'refs/remotes/origin/main', at=clone), other)

    def test_a_branch_named_Main(self):
        """GitHub keeps Main and main apart. A disk that ignores case has one file for both."""
        _write(self.path('case'), '')
        if not os.path.exists(self.path('CASE')):
            self.skipTest('this disk keeps names that differ in case apart')
        good, other = self.another_mark()
        would = ['Would run: format test for spec 001 (pull request 5)']
        # a clone has origin/main in packed-refs only, a later fetch makes a file of it
        packed, loose = self.clone(), self.path('loose')
        self.git('clone', '-q', self.path('origin.git'), loose, at=self.tmp)
        self.git('update-ref', 'refs/remotes/origin/main', other, at=loose)
        self.git('fetch', '-q', 'origin', at=loose)
        # the remote holds both, as only packed refs can here
        origin = self.path('origin.git')
        self.git('pack-refs', '--all', at=origin)
        with open(os.path.join(origin, 'packed-refs'), 'a') as f:
            f.write(f'{other} refs/heads/Main\n')
        # without the line that says the list is sorted, which it is not now
        packed_refs = os.path.join(origin, 'packed-refs')
        _write(packed_refs, ''.join(x for x in _read(packed_refs).splitlines(True) if x[0] != '#'))
        with mock.patch.object(jobs, 'H', packed):
            self.assertEqual(self.wake(), would)
            self.git('fetch', '-q', 'origin', at=packed)
            # the premise: what git calls origin/main is now the other one
            self.assertEqual(self.git('rev-parse', 'refs/remotes/origin/main', at=packed), other)
            self.assertEqual(self.wake(), would)
            self.assertEqual(self.wake(), would)
        with mock.patch.object(jobs, 'H', loose), self.after_the_fetch('fetch', '-q', at=loose):
            self.assertEqual(self.wake(), would)
            self.assertEqual(self.git('rev-parse', 'refs/remotes/origin/main', at=loose), other)

    def test_only_what_origin_says_now(self):
        good, other = self.another_mark()
        clone, would = self.clone(), ['Would run: format test for spec 001 (pull request 5)']
        origin, tree = self.path('origin.git'), self.path('tree')
        self.git('worktree', 'add', '-q', '--detach', tree, at=clone)

        def owners():
            return [self.git(*x, at=clone) for x in (('status', '--porcelain'), ('branch', '-a'))]

        def wakes(folder=clone):
            with mock.patch.object(jobs, 'H', folder):
                return self.wake()

        before = owners()
        # the first time, with nothing new, in a worktree, packed and after a clean up
        for folder in (clone, clone, tree):
            self.assertEqual(wakes(folder), would)
        self.git('pack-refs', '--all', at=clone)
        self.assertEqual(wakes(), would)
        self.git('gc', '-q', '--prune=now', at=clone)
        self.assertEqual(wakes(tree), would)
        self.assertEqual(owners(), before)
        # nor does a replaced commit count
        self.git('replace', good, other, at=clone)
        self.assertEqual(wakes(), would)
        self.git('replace', '-d', good, at=clone)
        # a main that was rewritten
        self.git('push', '-q', '-f', 'origin', 'other:main')
        self.assertIn('benchmark', wakes()[-1])
        self.git('push', '-q', '-f', 'origin', 'main:main')
        self.assertEqual(wakes(tree), would)
        # a fetch that fails, and then a main that is gone: what was fetched before is not used
        no = 'GitHub does not answer. '
        self.git('remote', 'set-url', 'origin', self.path('gone.git'), at=clone)
        self.assertTrue(wakes()[0].startswith(no))
        self.git('remote', 'set-url', 'origin', origin, at=clone)
        self.git('update-ref', '-d', 'refs/heads/main', at=origin)
        said = wakes()
        self.assertEqual((len(said), said[0][: len(no)]), (1, no))
        # nor does git's next best name stand in for it
        names = ('refs/heads/refs/heads/main', 'refs/tags/refs/heads/main', 'refs/refs/heads/main')
        for ref in names:
            with self.subTest(ref):
                self.git('update-ref', ref, other, at=origin)
                said = wakes()
                self.assertEqual((len(said), said[0][: len(no)]), (1, no))
                self.git('update-ref', '-d', ref, at=origin)

    def test_a_fetch_that_fails_alone(self):
        self.another_mark()
        clone = self.clone()
        with mock.patch.object(jobs, 'H', clone):
            self.assertEqual(
                self.wake(), ['Would run: format test for spec 001 (pull request 5)']
            )
            # origin answers, but the fetch cannot write the queue's ref, which holds the old main
            self.spec('001-a', [FORMAT], 'draft')
            lock = os.path.join(clone, '.git', 'refs', 'magic-table', 'main.lock')
            _write(lock, '')
            said = self.wake()
            self.assertEqual(len(said), 1, said)
            self.assertTrue(said[0].startswith('GitHub does not answer. '), said)
            os.remove(lock)
            self.assertIn('its spec is not approved', self.wake()[0])

    def test_not_the_default_branch(self):
        self.another_mark()
        self.git('symbolic-ref', 'HEAD', 'refs/heads/other', at=self.path('origin.git'))
        with mock.patch.object(jobs, 'H', self.clone()):
            self.assertEqual(
                self.wake(), ['Would run: format test for spec 001 (pull request 5)']
            )

    def test_not_what_was_fetched_last(self):
        self.another_mark()
        clone = self.clone()
        with mock.patch.object(jobs, 'H', clone):
            with self.after_the_fetch('fetch', '-q', 'origin', 'other', at=clone):
                self.assertEqual(
                    self.wake(), ['Would run: format test for spec 001 (pull request 5)']
                )

    def test_fetch_brings_only_main(self):
        self.pr(5, '001-a', [FORMAT])
        # in a fresh clone, and in a worktree of it, as the builds have them
        clone, tree = self.path('clone'), self.path('tree')
        self.git('clone', '-q', self.path('origin.git'), clone, at=self.tmp)
        self.git('worktree', 'add', '-q', '--detach', tree, at=clone)
        # tags that a plain fetch would follow, on a main that has moved on
        _write(os.path.join(self.main, 'README'), 'more')
        head = self.commit('more')
        self.git('tag', 'origin/main', head)
        # at GitHub a tag named main goes before the branch, for a fetch that says only `main`
        self.git('checkout', '-q', '-b', 'other')
        _write(os.path.join(self.main, 'specs', '001-a.md'), _spec('001-a', [BENCH]))
        self.git('commit', '-q', '-am', 'another mark')
        self.git('tag', 'main')
        self.git('checkout', '-q', 'main')
        self.git('push', '-q', 'origin', '--tags')
        # settings of the owner that would bring in more, or move it
        for name, value in (
            ('remote.origin.fetch', '+refs/heads/main:refs/heads/moved'),
            ('remote.origin.tagOpt', '--tags'),
        ):
            self.git('config', '--add', name, value, at=clone)
        for folder in (clone, tree):
            with self.subTest(folder), mock.patch.object(jobs, 'H', folder):
                self.assertEqual(
                    self.wake(), ['Would run: format test for spec 001 (pull request 5)']
                )
                self.assertEqual(self.git('tag', at=folder), '')
                self.assertEqual(self.git('rev-parse', 'refs/magic-table/main', at=folder), head)
                # what the owner's git shows as origin/main is for the owner's fetch to move
                self.assertNotEqual(
                    self.git('rev-parse', 'refs/remotes/origin/main', at=folder), head
                )
                self.assertEqual(self.git('for-each-ref', 'refs/heads/moved', at=folder), '')
        fetched = [x for x in self.calls('git') if x[0] == 'fetch']
        self.assertIn('--no-recurse-submodules', fetched[0])
        # main as it is now, also when it was rewritten
        _write(os.path.join(self.main, 'specs', '001-a.md'), _spec('001-a', [FORMAT], 'draft'))
        self.git('commit', '-q', '-a', '--amend', '--no-edit')
        self.git('push', '-q', '-f', 'origin', 'refs/heads/main')
        with mock.patch.object(jobs, 'H', clone):
            self.assertIn('its spec is not approved', self.wake()[0])

    def test_order(self):
        self.pr(3, '001-a', [BENCH])
        self.pr(9, '002-b', [FORMAT])
        self.pr(7, '003-c', [FORMAT])
        self.pr(2, '004-d', [BENCH], statusCheckRollup=[])
        seen = []

        class Watched(io.StringIO):
            def write(out, text):
                if text.startswith('Would run'):
                    seen.append(self.state()['waiting'])
                return super().write(text)

        with contextlib.redirect_stdout(Watched()) as out:
            jobs._main(['wake'])
        waiting = [
            'format test for spec 002 (pull request 9): one job at a time',
            'benchmark for spec 001 (pull request 3): one job at a time',
        ]
        self.assertEqual(
            out.getvalue().splitlines(),
            [
                'benchmark for spec 004 (pull request 2): its checks have not all passed',
                *[f'Waiting: {x}' for x in waiting],
                'Would run: format test for spec 003 (pull request 7)',
            ],
        )
        # what the others wait for was in the state before the round named one
        self.assertEqual(seen, [waiting])
        self.assertEqual(self.state()['looked'], NIGHT.timestamp())
        # every round says it again, not only when it changed
        self.assertEqual(self.wake(), out.getvalue().splitlines())

    def test_one_that_waits_holds_up_nothing(self):
        self.pr(3, '001-a', [BENCH])
        self.pr(11, '002-b', [BENCH.replace('hours=5', 'hours=1')])
        self.when = NIGHT.replace(hour=6)
        self.assertEqual(
            self.wake(),
            [
                'Waiting: benchmark for spec 001 (pull request 3): '
                'it runs at night, and needs 5 hours before 07:00',
                'Would run: benchmark for spec 002 (pull request 11)',
            ],
        )
        self.when = NOON
        self.pr(12, '003-c', [FORMAT])
        said = self.wake()
        self.assertEqual(said[-1], 'Would run: format test for spec 003 (pull request 12)')
        self.assertEqual(len(said), 3)
        self.assertIn('needs 1 hours before 07:00', said[1])

    def test_game_by_hand(self):
        self.pr(3, '001-a', [BENCH])
        self.pr(5, '002-b', [FORMAT])
        _write(self.path('ps.more'), '50 60 python3 play.py decks/red.txt\n')
        busy = ': a game or a test is running that the queue did not start'
        for when in (NIGHT, NOON):
            self.when = when
            self.assertEqual(
                self.wake(),
                [
                    f'Waiting: format test for spec 002 (pull request 5){busy}',
                    f'Waiting: benchmark for spec 001 (pull request 3){busy}',
                ],
            )
        self.assertEqual(self.calls('ps')[0], ['-A', '-ww', '-o', 'pid=,pgid=,command='])
        # a name on a command line need not be UTF-8
        with open(self.path('ps.more'), 'wb') as f:
            f.write(b'50 60 vim caf\xe9\n51 61 python3 play.py decks/\xff.txt\n')
        self.assertTrue(self.wake()[0].endswith(busy))
        os.remove(self.path('ps.more'))
        self.assertIn('Would run', self.wake()[-1])
        # without ps a game would not be seen, so nothing would run
        _write(self.path('ps.fails'), '')
        before = self.state_file()
        said = self.wake()
        self.assertEqual(len(said), 1)
        self.assertTrue(said[0].startswith('ps does not answer. '))
        self.assertEqual(self.state_file(), before)

    def test_nothing_to_do(self):
        self.wrong = 'LM Studio does not answer at 127.0.0.1:1234.'
        self.assertEqual(self.wake(), [])
        self.assertEqual(self.state(), dict(waiting=[], looked=NIGHT.timestamp(), notified=''))
        # with no job nothing is asked of the model server or of ps
        self.pr(5, '001-a', [FORMAT], comments=[])
        self.assertEqual(len(self.wake()), 1)
        self.assertEqual(self.state()['waiting'], [])
        self.assertEqual((self.asked, self.calls('ps'), self.calls('osascript')), (0, [], []))
        # GitHub does not answer: one line, and the state keeps what it had
        self.state_file('{"waiting": ["x"], "looked": 7, "notified": "y"}')
        self.when = NOON
        self.github['down'] = True
        self.save_github()
        said = self.wake()
        self.assertEqual(len(said), 1)
        self.assertEqual(said[0], 'GitHub does not answer. gh failed: no[31m network try again')
        self.assertEqual(self.state(), dict(waiting=['x'], looked=7, notified='y'))
        # nor when git cannot fetch, or the answer is not what gh gives
        self.github['down'] = False
        self.save_github()
        self.git('remote', 'set-url', 'origin', self.path('gone.git'))
        self.assertTrue(self.wake()[0].startswith('GitHub does not answer. git failed'))
        self.git('remote', 'set-url', 'origin', self.path('origin.git'))
        good = self.github['prs']
        ready = good[0]
        for bad in (
            [dict(number=1, state='OPEN')],
            [dict(state='OPEN', headRefName=None)],
            # fields of another type than gh gives
            [dict(ready, author=OWNER)],
            [dict(ready, title=5)],
            [dict(ready, comments=['Reviewed'])],
            [dict(ready, number=float('inf'))],
            [dict(ready, number=float('nan'))],
            [dict(ready, number=None)],
            ['pull request'],
            5,
        ):
            with self.subTest(bad=bad):
                answer = dict(down=False, prs=bad, pushes=self.github['pushes'])
                _write(self.path('gh.json'), json.dumps(answer))
                said = self.wake()
                self.assertTrue(said[-1].startswith('GitHub does not answer. '), said)
        # nor is an answer that is not JSON
        self.save_github()
        _write(self.path('bin', 'gh'), '#!/bin/sh\necho "<html>Unavailable"\n', 0o755)
        self.assertTrue(self.wake()[0].startswith('GitHub does not answer. Expecting value'))
        self.github['prs'] = good
        os.remove(self.path('bin', 'gh'))
        self.assertTrue(self.wake()[0].startswith('GitHub does not answer. gh: '))
        self.assertEqual(self.state(), dict(waiting=['x'], looked=7, notified='y'))
        self.assertEqual((self.asked, self.calls('osascript')), (0, []))

    def test_not_ready(self):
        self.pr(5, '001-a', [FORMAT])
        self.pr(6, '002-b', [BENCH])
        first = 'google/gemma-3-4b is not loaded in LM Studio.'
        self.wrong = first
        # it is what both wait for, before the night and before a game
        self.when = NOON
        _write(self.path('ps.more'), '50 60 python3 play.py decks/red.txt\n')
        said = self.wake()
        self.assertEqual(
            said,
            [
                f'Waiting: format test for spec 001 (pull request 5): {first}',
                f'Waiting: benchmark for spec 002 (pull request 6): {first}',
            ],
        )
        self.assertEqual(self.wake(), said)
        self.assertEqual(len(self.notes()), 1)
        self.assertEqual(self.asked, 2)
        args = self.notes()[0]
        self.assertEqual(args[-1], first)
        self.assertFalse([a for a in args[:-1] if first in a])
        self.assertIn('on run argv', args)
        self.assertIn('display notification (item 1 of argv) with title "Magic Table"', args)
        self.assertEqual(self.state()['notified'], first)
        os.remove(self.path('ps.more'))
        second = 'Java 21 or newer was not found.'
        self.wrong = second
        self.wake()
        self.assertEqual(len(self.notes()), 2)
        # no job: the reason is not asked, and still counts as said
        self.github['prs'], kept = [], self.github['prs']
        self.save_github()
        self.wake()
        self.github['prs'] = kept
        self.save_github()
        self.wake()
        self.assertEqual(len(self.notes()), 2)
        self.wrong = ''
        self.assertIn('Would run', self.wake()[-1])
        self.assertEqual((len(self.notes()), self.state()['notified']), (2, ''))
        # it was right in between, so the same trouble is news again
        self.wrong = second
        self.wake()
        self.assertEqual(len(self.notes()), 3)
        # a notification that fails stops nothing
        os.remove(self.path('bin', 'osascript'))
        self.wrong = first
        self.assertEqual(len(self.wake()), 2)
        self.assertEqual(self.state()['notified'], first)

    def test_starts_nothing(self):
        marker = self.path('ran')
        code = f'#!{sys.executable}\nopen({marker!r}, "a").write("x")\n'
        files = ('play.py', 'pilot.py', 'tools/formats.py', 'tools/measure.py', 'tools/jobs.py')
        head = self.pr(5, '001-a', [FORMAT, BENCH], branch_files={f: code for f in files})
        before = self.git('ls-remote', 'origin'), self.git('rev-parse', 'HEAD')
        started = []

        class Watched(subprocess.Popen):
            def __init__(p, args, *a, **more):
                started.append(args[0])
                super().__init__(args, *a, **more)

        with mock.patch.object(subprocess, 'Popen', Watched):
            said = self.wake()
        self.assertEqual(said[-1], 'Would run: format test for spec 001 (pull request 5)')
        self.assertEqual(set(started), {'gh', 'git', 'ps'})
        self.assertFalse(os.path.exists(marker))
        # one question for the owner, one for the list, one for who pushed last
        activity = 'repos/{owner}/{repo}/activity?ref=refs/heads/spec/001-a&per_page=1'
        fields = (
            'number,state,title,body,author,baseRefName,headRefName,headRefOid,'
            'isCrossRepository,statusCheckRollup,comments'
        )
        self.assertEqual(
            self.calls('gh'),
            [
                ['repo', 'view', '--json', 'owner'],
                ['pr', 'list', '--state', 'open', '--limit', '100', '--json', fields],
                ['api', activity],
            ],
        )
        self.assertEqual({x[0] for x in self.calls('git')}, {'ls-remote', 'fetch', 'show'})
        self.assertFalse([x for x in self.calls('git') if '--upload-pack' in ' '.join(x)])
        self.assertEqual((self.git('ls-remote', 'origin'), self.git('rev-parse', 'HEAD')), before)
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(self.git('worktree', 'list').count('\n'), 0)
        self.assertNotEqual(head, before[1])

    def test_only_good_names_reach_git_and_gh(self):
        self.pr(5, '001-a', [FORMAT])
        for i, name in enumerate(('--upload-pack=x', 'spec/001-a..b', 'spec/001-a:x', 'main')):
            self.github['prs'].append(dict(ready_pr(20 + i, '001-a', 'a' * 40), headRefName=name))
        self.save_github()
        self.assertEqual(self.wake(), ['Would run: format test for spec 001 (pull request 5)'])
        self.assertEqual(len([x for x in self.calls('git') if x[0] == 'show']), 1)
        self.assertEqual(len([x for x in self.calls('gh') if x[0] == 'api']), 1)

    def test_from_a_fork(self):
        self.pr(5, '001-a', [FORMAT], isCrossRepository=True)
        line = 'format test for spec 001 (pull request 5): its branch is in a fork'
        self.assertEqual(self.wake(), [line])

    def test_specs_without_a_job(self):
        # no spec, no jobs, a job nobody can read: nothing to say and nothing to run
        self.pr(5, '001-a', [])
        self.pr(6, '002-b', ['benchmark --now'])
        for text in ('no frontmatter', '---\nid: "003-c"\njobs: 5\n---\n'):
            _write(os.path.join(self.main, 'specs', '003-c.md'), text)
            self.commit('broken')
            self.github['prs'].append(ready_pr(7, '003-c', 'a' * 40))
            self.save_github()
            self.assertEqual(self.wake(), [])
        self.github['prs'].append(ready_pr(8, '009-none', 'a' * 40))
        self.save_github()
        self.assertEqual(self.wake(), [])
        # a line that cannot be read does not hide the job after it
        self.pr(9, '004-d', ['benchmark --now', FORMAT])
        self.assertEqual(self.wake(), ['Would run: format test for spec 004 (pull request 9)'])

    def test_calls(self):
        """What 4.4 asks of every program the queue starts."""
        run, seen = subprocess.run, []

        def watched(args, **more):
            seen.append((args[0], more))
            return run(args, **more)

        self.pr(5, '001-a', [FORMAT])
        self.wrong = 'Java 21 or newer was not found.'
        with mock.patch.object(subprocess, 'run', watched):
            self.wake()
        self.assertEqual({a for a, _ in seen}, {'gh', 'git', 'ps', 'osascript'})
        for name, more in seen:
            self.assertEqual(more['timeout'], 300 if name == 'git' else 60, name)
            self.assertEqual(more['stdin'], subprocess.DEVNULL)
            self.assertTrue(more['start_new_session'])
            self.assertFalse(more.get('shell'))
            env = more['env']
            self.assertEqual(env['GIT_TERMINAL_PROMPT'], '0')
            self.assertEqual(env['GH_PROMPT_DISABLED'], '1')
            self.assertEqual((env['GIT_ASKPASS'], env['SSH_ASKPASS_REQUIRE']), ('', 'never'))
            self.assertEqual(env['GIT_NO_REPLACE_OBJECTS'], '1')
        # one that hangs is ended
        with self.assertRaises(jobs._Gone):
            jobs._call([sys.executable, '-c', 'import time; time.sleep(60)'], 0.2)


class State(Home):
    def quiet(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            with contextlib.redirect_stderr(io.StringIO()) as err:
                try:
                    code = jobs._main(list(args))
                except SystemExit as e:
                    print(e, file=sys.stderr)
                    code = 1 if isinstance(e.code, str) else e.code
        return code, out.getvalue(), err.getvalue()

    def test_broken(self):
        broken = ('', '{"waiting": [', '[]', '""', 'null', '3', '[' * 100000, 'NaN', '\udcff')
        for text in broken:
            with self.subTest(text[:20]):
                if text == '\udcff':
                    os.makedirs(self.path('queue'), exist_ok=True)
                    with open(self.path('queue', 'state.json'), 'wb') as f:
                        f.write(b'{"a": "\xff"}')
                    before = b'{"a": "\xff"}'
                else:
                    self.state_file(text)
                    before = text.encode()
                code, out, err = self.quiet('wake')
                self.assertEqual((code, out), (1, ''))
                self.assertIn('Move it away', err)
                self.assertIn('state.json', err)
                self.assertNotIn(self.tmp, err)
                self.assertNotIn('Traceback', err)
                with open(self.path('queue', 'state.json'), 'rb') as f:
                    self.assertEqual(f.read(), before)
        os.remove(self.path('queue', 'state.json'))
        os.mkdir(self.path('queue', 'state.json'))
        self.assertEqual(self.quiet('wake')[0], 1)
        self.assertEqual((self.calls('gh'), self.calls('git')), ([], []))
        # the program itself ends with 1, with the message and nothing else
        os.rmdir(self.path('queue', 'state.json'))
        _write(self.path('home', '.magic-table-jobs', 'state.json'), '[]')
        r = subprocess.run(
            [sys.executable, os.path.join(ROOT, 'tools', 'jobs.py'), 'wake'],
            capture_output=True, text=True, timeout=60,
        )  # fmt: skip
        self.assertEqual(r.returncode, 1)
        self.assertEqual(
            r.stderr,
            'state.json in ~/.magic-table-jobs cannot be read. Move it away to start afresh.\n',
        )

    def test_unusable_folder(self):
        """A folder that cannot be used ends the round with a message, without a path."""

        def fails():
            code, out, err = self.quiet('wake')
            self.assertEqual(code, 1)
            self.assertIn('~/.magic-table-jobs cannot be used', err)
            self.assertNotIn(self.tmp, out + err)

        # a folder where a lock file should be
        for name in ('wake.lock', 'state.lock'):
            with self.subTest(name), mock.patch.object(jobs, '_look', lambda: []):
                os.makedirs(self.path('queue', name))
                fails()
                os.rmdir(self.path('queue', name))
        # a full disk
        self.state_file('{"looked": 5}')

        def full(*args, **more):
            raise OSError(28, 'No space left on device', self.path('queue', 'state.tmp'))

        with mock.patch.object(jobs, '_look', lambda: []), mock.patch.object(json, 'dump', full):
            fails()
        self.assertEqual(self.state_file(), '{"looked": 5}')
        # a file in place of the folder
        shutil.rmtree(self.path('queue'))
        _write(self.path('queue'), '')
        fails()

    def test_fields(self):
        self.assertEqual(jobs._load(), dict(waiting=[], looked=0, notified=''))
        # later specs add fields, and a field that is missing has its first value
        self.state_file('{"paused": true, "looked": 5}')
        with jobs._state() as state:
            self.assertEqual((state['waiting'], state['notified']), ([], ''))
        self.assertEqual(self.state(), dict(waiting=[], looked=5, notified='', paused=True))

    def test_half_written(self):
        """A crash leaves the old state or the new one, never half of one."""
        self.state_file('{"looked": 5}')

        def crash(*args, **more):
            raise KeyboardInterrupt

        def half(state, f, **more):
            f.write('{"loo')
            raise KeyboardInterrupt

        done = []
        replace, fsync = os.replace, os.fsync
        for patch in (
            mock.patch.object(json, 'dump', half),
            mock.patch.object(os, 'replace', crash),
        ):
            with patch, self.assertRaises(KeyboardInterrupt):
                with jobs._state() as state:
                    state['looked'] = 6
            self.assertEqual(self.state_file(), '{"looked": 5}')
        with self.assertRaises(KeyError), jobs._state() as state:
            state['looked'] = 6
            raise KeyError
        self.assertEqual(self.state_file(), '{"looked": 5}')
        # it is on the disk before it takes the place of the old one
        with mock.patch.object(os, 'fsync', lambda n: done.append('sync') or fsync(n)):
            with mock.patch.object(os, 'replace', lambda *a: done.append('move') or replace(*a)):
                with jobs._state() as state:
                    state['looked'] = 6
        self.assertEqual((done, self.state()['looked']), (['sync', 'move'], 6))

    def test_one_round(self):
        inner = []

        def look():
            inner.append(self.quiet('wake'))
            return []

        with mock.patch.object(jobs, '_look', look):
            self.assertEqual(self.quiet('wake')[0], 0)
        # the second round ran while the first one held the lock, and did not look
        self.assertEqual(inner, [(0, '', '')])
        # nor does it read the state, which the first one may be writing
        with jobs._locked('wake.lock', fcntl.LOCK_EX):
            self.state_file('[]')
            self.assertEqual(self.quiet('wake'), (0, '', ''))
        self.assertEqual(self.calls('gh'), [])
        self.assertEqual(_read(self.path('queue', 'wake.lock')), '')

    def test_crash_leaves_no_lock(self):
        code = (
            'import fcntl, sys, time\n'
            'sys.path.insert(0, sys.argv[1])\n'
            'import jobs\n'
            'jobs.HOME = sys.argv[2]\n'
            'with jobs._locked("wake.lock", fcntl.LOCK_EX), jobs._state():\n'
            '    print("locked", flush=True)\n'
            '    time.sleep(60)\n'
        )
        args = [sys.executable, '-c', code, os.path.join(ROOT, 'tools'), jobs.HOME]
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(proc.stdout.readline(), 'locked\n')
            for name in ('wake.lock', 'state.lock'):
                with jobs._locked(name, fcntl.LOCK_EX | fcntl.LOCK_NB) as got:
                    self.assertFalse(got, name)
        finally:
            proc.kill()
            proc.wait()
            proc.stdout.close()
        for name in ('wake.lock', 'state.lock'):
            with jobs._locked(name, fcntl.LOCK_EX | fcntl.LOCK_NB) as got:
                self.assertTrue(got, name)

    def test_change_waits_for_the_lock(self):
        done = threading.Event()

        def change():
            with jobs._state() as state:
                state['looked'] = 9
            done.set()

        # a shared lock is enough to hold up a change, so two changes hold up each other
        with jobs._locked('state.lock', fcntl.LOCK_SH):
            thread = threading.Thread(target=change)
            thread.start()
            early = done.wait(0.5)
        thread.join(60)
        self.assertFalse(thread.is_alive())
        self.assertFalse(early)
        self.assertEqual(self.state()['looked'], 9)

    def test_wrong_command(self):
        for args in ((), ('stop',), ('status',), ('wake', 'now'), ('--help',), ('WAKE',)):
            code, out, err = self.quiet(*args)
            self.assertEqual((code, out), (2, ''), args)
            self.assertIn('jobs.py wake', err)
        self.assertFalse(os.path.exists(self.path('queue')))
        r = subprocess.run(
            [sys.executable, os.path.join(ROOT, 'tools', 'jobs.py'), 'turn'],
            capture_output=True, text=True, timeout=60,
        )  # fmt: skip
        self.assertEqual((r.returncode, r.stdout), (2, ''))


if __name__ == '__main__':
    unittest.main()
