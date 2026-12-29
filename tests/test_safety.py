"""Unpacking, the viewer's locks, and what a person playing is allowed to see. No network beyond this computer, no Java."""

import contextlib, http.client, io, os, re, sys, tempfile, unittest, warnings, zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import runtime, viewer
from tools import build_runtime

JAVA = os.path.join(ROOT, 'src', 'main', 'java')
CONTROLLER = os.path.join(JAVA, 'com', 'dnabusleyllc', 'magictable', 'ClaudeController.java')
VIEW = os.path.join(JAVA, 'com', 'dnabusleyllc', 'magictable', 'SeatView.java')


def archive(folder, entries, name='a.zip'):
    p = os.path.join(folder, name)
    with warnings.catch_warnings(), zipfile.ZipFile(p, 'w') as z:
        warnings.simplefilter('ignore')
        for e in entries:
            z.writestr(e, 'x')
    return p


class Unpacking(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='with space ')
        self.addCleanup(t.cleanup)
        self.d = t.name
        self.t = os.path.join(self.d, 'runtime')
        q = contextlib.redirect_stderr(io.StringIO())
        q.__enter__()
        self.addCleanup(q.__exit__, None, None, None)

    def test_unpacks_once_and_again_when_changed(self):
        runtime.unpack(archive(self.d, ['app/one']), self.t)
        keep = os.path.join(self.t, 'app', 'mine')
        open(keep, 'w').close()
        runtime.unpack(os.path.join(self.d, 'a.zip'), self.t)
        self.assertTrue(os.path.exists(keep))
        runtime.unpack(archive(self.d, ['app/two']), self.t)
        self.assertEqual(os.listdir(os.path.join(self.t, 'app')), ['two'])
        self.assertEqual(sorted(os.listdir(self.d)), ['a.zip', 'runtime'])

    def test_refuses_unsafe_names(self):
        link = zipfile.ZipInfo('link')
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        for bad in (
            '../evil',
            '/evil',
            'a/../../evil',
            'a//b',
            'C:/evil',
            'a\\..\\evil',
            './a',
            link,
        ):
            with self.assertRaises(ValueError, msg=str(bad)):
                runtime.unpack(archive(self.d, ['app/ok', bad]), self.t)
            self.assertEqual(os.listdir(self.d), ['a.zip'])

    def test_refuses_duplicates(self):
        with self.assertRaises(ValueError):
            runtime.unpack(archive(self.d, ['app/A', 'app/a']), self.t)

    def test_shipped_archive_is_safe(self):
        with zipfile.ZipFile(os.path.join(ROOT, 'runtime.zip')) as z:
            names = {i.filename for i in runtime.check(z)}
        for c in ('Duel', 'ClaudeController'):
            self.assertIn(f'app/com/dnabusleyllc/magictable/{c}.class', names)
        self.assertNotIn('app/Duel.class', names)
        self.assertNotIn('app/forge/ai/ClaudeController.class', names)
        self.assertIn('LICENSE', names)

    def test_shipped_formats(self):
        with zipfile.ZipFile(os.path.join(ROOT, 'runtime.zip')) as z:
            names = set(z.namelist())
        self.assertIn('app/com/dnabusleyllc/magictable/DeckCheck.class', names)
        for f in ('Sanctioned/Standard', 'Sanctioned/Pioneer', 'Sanctioned/Modern') + (
            'Sanctioned/Historic',
            'Casual/Brawl',
            'Casual/Commander',
        ):
            self.assertIn(f'res/formats/{f}.txt', names)

    def test_shipped_jars(self):
        with zipfile.ZipFile(os.path.join(ROOT, 'runtime.zip')) as z:
            names = set(z.namelist())
        self.assertEqual(
            sorted(n for n in names if n.startswith('lib/')),
            ['lib/' + j for j in build_runtime.JARS],
        )
        self.assertNotIn('app/org/apache/commons/lang3/Strings.class', names)


class Viewer(unittest.TestCase):
    def setUp(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.s = viewer.serve(viewer.Show(), False)
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)

    def get(self, path, **h):
        c = http.client.HTTPConnection('127.0.0.1', self.s.server_port, timeout=5)
        c.request('GET', path, headers={k.replace('_', '-'): v for k, v in h.items()})
        r = c.getresponse()
        r.text = r.read().decode()
        c.close()
        return r

    def test_this_computer_only(self):
        self.assertEqual(self.s.server_address[0], '127.0.0.1')

    def test_other_host_names_refused(self):
        self.assertEqual(self.get('/').status, 200)
        self.assertEqual(self.get('/', Host='evil.example').status, 403)

    def test_other_sites_refused(self):
        self.assertEqual(self.get('/game?id=live', Sec_Fetch_Site='cross-site').status, 403)

    def test_no_files_outside(self):
        for p in ('/../play.py', '/play.py', '/%2e%2e/play.py'):
            self.assertEqual(self.get(p).status, 404, p)
        for g in ('../..', '..%2f..%2fdecks', '/etc', '%00'):
            self.assertEqual(
                self.get('/game?id=' + g).text,
                '{"id": "", "frames": [], "feed": [], "cards": {}, "live": false}',
                g,
            )

    def test_script_is_pinned(self):
        r = self.get('/')
        self.assertRegex(r.getheader('Content-Security-Policy'), r"script-src 'sha256-")
        self.assertIsNone(r.getheader('Access-Control-Allow-Origin'))

    def test_page_never_builds_html_from_text(self):
        with open(os.path.join(ROOT, 'viewer.html'), encoding='utf-8') as f:
            self.assertIsNone(
                re.search(
                    r'innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function',
                    f.read(),
                )
            )


class Hidden(unittest.TestCase):
    def test_a_person_does_not_see_the_opponents_thoughts(self):
        w = viewer.Show()
        r = viewer.Recorder(w, 0, 'k', 'games/x', {}, hide=['Ben'])
        r.say(who='Ben', pick='yes', why='secret')
        r.say(who='Ada', pick='no', why='mine')
        self.assertEqual([x['who'] for x in w.fetch('live', 0, 0)['feed']], ['Ada'])
        self.assertEqual(len(r.feed), 2)


    def test_controller_reads_only_its_own_hand(self):
        for path in (CONTROLLER, VIEW):
            with open(path, encoding='utf-8') as f:
                src = f.read()
            reads = re.findall(
                r'([\w()]*)\s*\.getCardsIn\(\s*ZoneType\.Hand\s*\)(\s*\.size\(\))?', src
            )
            # a hand reached any other way would slip past the check below
            self.assertEqual(len(reads), src.count('ZoneType.Hand'), path)
            self.assertTrue(reads, path)
            for who, size in reads:
                self.assertTrue(who == 'player' or size, f'{who} reads the cards in another hand')
        # of a library the view takes the size alone, and there is no other way in
        with open(VIEW, encoding='utf-8') as f:
            src = f.read()
        sized = re.findall(r'\.getCardsIn\(\s*ZoneType\.Library\s*\)\s*\.size\(\)', src)
        self.assertEqual(len(sized), src.count('ZoneType.Library'))
        for way in ('getAllCards', 'getCardsInGame', 'getZone(ZoneType', 'ZoneType.values'):
            self.assertNotIn(way, src)


class Sources(unittest.TestCase):
    def test_packages_match_folders(self):
        files = [
            os.path.join(d, f) for d, _, fs in os.walk(JAVA) for f in fs if f.endswith('.java')
        ]
        self.assertTrue(files)
        for p in files:
            with open(p, encoding='utf-8') as f:
                declared = re.search(r'(?m)^package ([\w.]+);', f.read())
            folder = os.path.relpath(os.path.dirname(p), JAVA).replace(os.sep, '.')
            self.assertEqual(declared and declared[1], folder, p)

    def test_main_class(self):
        with tempfile.TemporaryDirectory() as r:
            os.mkdir(os.path.join(r, 'lib'))
            with mock.patch.object(runtime, 'ready', lambda: r):
                self.assertEqual(
                    runtime.command('out', 1)[-1], 'com.dnabusleyllc.magictable.Duel'
                )

    def test_archive_gets_every_class(self):
        ours = [os.path.normpath(os.path.join(ROOT, f)) for f in build_runtime.OURS]
        for d, _, fs in os.walk(JAVA):
            for p in (os.path.join(d, f) for f in fs if f.endswith('.java')):
                self.assertIn(os.path.normpath(p), ours + [CONTROLLER], p)

    def test_one_rule_for_the_log(self):
        has = []
        for top in (JAVA, os.path.join(ROOT, 'app', 'src', 'main')):
            for d, _, fs in os.walk(top):
                for p in (os.path.join(d, f) for f in fs if f.endswith('.java')):
                    with open(p, encoding='utf-8') as f:
                        if 'Add To Stack' in f.read():
                            has.append(os.path.basename(p))
        self.assertEqual(has, ['OpenLog.java'])

    def test_patch_holds_the_same_controller(self):
        with open(os.path.join(ROOT, 'src', 'forge-changes.patch'), encoding='utf-8') as f:
            p = f.read()
        part = next(
            x for x in p.split('diff --git ') if 'ClaudeController.java b/' in x.split('\n')[0]
        )
        new = 'forge-ai/src/main/java/com/dnabusleyllc/magictable/ClaudeController.java'
        self.assertEqual(part.split('\n')[0], f'a/{new} b/{new}')
        self.assertIn(f'\n+++ b/{new}\n', part)
        body = part.split('\n@@', 1)[1].split('\n')[1:]
        with open(CONTROLLER, encoding='utf-8') as f:
            self.assertEqual(
                [l[1:] for l in body if l.startswith('+')], f.read().rstrip('\n').split('\n')
            )


class Menu(unittest.TestCase):
    """The launch menu accepts only what it offered."""

    def ask(self, **change):
        import app

        with (
            mock.patch.object(app.play.Model, 'available', staticmethod(lambda url=None: ['tiny'])),
            mock.patch.object(app.Launcher, 'work', lambda self, a: self.got.append(a)),
        ):
            l = app.Launcher(viewer.Show())
            l.got = []
            e = l.start(
                dict(
                    dict(
                        deck_a='red',
                        deck_b='auras',
                        ada='local:tiny',
                        ben='ai',
                        games=1,
                        votes=5,
                        help=True,
                    ),
                    **change,
                )
            )
            if l.thread:
                l.thread.join()
        return e, l.got

    def test_good_request_starts(self):
        e, got = self.ask()
        self.assertEqual(e, '')
        self.assertEqual((got[0].ada, got[0].votes, got[0].plain), ('local:tiny', 5, False))

    def test_time_limit(self):
        import app

        e, got = self.ask()
        self.assertIsNone(got[0].minutes)
        self.assertEqual(app.play.minutes(got[0]), 150)

        # the set goes on after a game that ran out of time
        played = []

        def one_game(a, k, models, show, label=''):
            played.append(k)
            winner, detail = ('void', 'time limit of 150 minutes') if k == 1 else ('Ada', 'x')
            return dict(winner=winner, turns=0, detail=detail)

        got[0].games = 2
        with (
            mock.patch.object(app.play, 'one_game', one_game),
            mock.patch.object(app.play, 'Model'),
            mock.patch.object(app.runtime, 'ready'),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            l = app.Launcher(viewer.Show())
            l.work(got[0])
        self.assertEqual(played, [1, 2])
        self.assertEqual(l.show.record, 'Ada 1, Ben 0')

    def test_result_line(self):
        import app

        log = 'Turn: Turn 1 (Ada)\nTurn: Turn 2 (Ben)\nTurn: Turn 3 (Ben)\n'
        games = [
            ('Ben', 'won', log, 'x'),
            ('Ben', 'lost', None, 'x'),
            ('draw', 'drawn', log, 'x'),
            ('draw', 'gone', None, 'x'),
            ('void', 'void', log, 'stopped'),
        ]
        todo = list(games)

        def one_game(a, k, models, show, label=''):
            winner, folder, _, detail = todo.pop(0)
            return dict(winner=winner, turns=3, detail=detail, folder=folder)

        out = io.StringIO()
        with tempfile.TemporaryDirectory() as root:
            for _, folder, text, _ in games:
                os.makedirs(os.path.join(root, 'games', folder))
                if text:
                    with open(os.path.join(root, 'games', folder, 'gamelog.txt'), 'w') as f:
                        f.write(text)
            _, got = self.ask(ada='ai', games=5)
            with (
                mock.patch.object(app.play, 'H', root),
                mock.patch.object(app.play, 'one_game', one_game),
                mock.patch.object(app.runtime, 'ready'),
                contextlib.redirect_stdout(out),
            ):
                app.Launcher(viewer.Show()).work(got[0])
        self.assertEqual(
            out.getvalue().splitlines(),
            [
                "Game 1: Ben, Ben's turn 2 (x)",
                'Game 2: Ben (x)',
                "Game 3: draw, Ben's turn 2 (x)",
                'Game 4: draw (x)',
                'Game 5: void (stopped)',
            ],
        )

    def test_end_of_set(self):
        import app

        def play_set(*results, games=3, ready=lambda: None):
            """results: a winner or an exception for each game. 'stop' presses Stop during it."""
            show, todo, seen = viewer.Show(), list(results), []
            show.over = 'the last set'

            def one_game(a, k, models, show, label=''):
                seen.append(show.over)
                r = todo.pop(0)
                if isinstance(r, Exception):
                    raise r
                if r.startswith('stop'):
                    show.stop = True
                winner = {'stop': 'void', 'stop late': 'Ben'}.get(r, r)
                return dict(winner=winner, turns=1, detail='x')

            with (
                mock.patch.object(app.play.Model, 'available', staticmethod(lambda url=None: [])),
                mock.patch.object(app.play, 'one_game', one_game),
                mock.patch.object(app.runtime, 'ready', ready),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                l = app.Launcher(show)
                q = dict(deck_a='red', deck_b='red', ada='ai', ben='ai', games=games, votes=1)
                self.assertEqual(l.start(q), '')
                l.thread.join()
            self.assertEqual(todo, [])
            self.assertEqual(seen, [''] * len(results))
            return show.over

        self.assertEqual(
            play_set('Ada', 'draw', 'void'),
            'Finished: 3 of 3 games. Final score: Ada 1, Ben 0, draws 1, not counted 1.',
        )
        one = 'Stopped early: 1 of 3 games. Final score: Ada 1, Ben 0.'
        self.assertEqual(play_set('Ada', ValueError('boom')), one)
        self.assertEqual(play_set('Ada', 'stop'), one)
        # a game that was over when Stop was pressed was played
        self.assertEqual(
            play_set('stop late'), 'Stopped early: 1 of 3 games. Final score: Ada 0, Ben 1.'
        )
        self.assertEqual(play_set('stop'), '')
        self.assertEqual(play_set('void', games=1), '')
        self.assertEqual(
            play_set('draw', games=1),
            'Finished: 1 of 1 games. Final score: Ada 0, Ben 0, draws 1.',
        )

        def broken():
            raise OSError('no card data')

        self.assertEqual(play_set(ready=broken), '')

    def test_bad_requests_do_not(self):
        for c in (
            dict(deck_a='../LICENSE'),
            dict(ada='local:other'),
            dict(ben='me'),
            dict(games=0),
            dict(games='1'),
            dict(games=True),
            dict(votes=99),
        ):
            e, got = self.ask(**c)
            self.assertTrue(e, c)
            self.assertEqual(got, [], c)


if __name__ == '__main__':
    unittest.main()
