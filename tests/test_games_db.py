"""The index of the saved games (spec 047). Every game here is made up."""

import ast, contextlib, fcntl, gzip, io, json, os, signal, sqlite3, subprocess, sys, tempfile
import threading, unittest
from unittest import mock

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, 'tools'))
import games_db


def cards(*names, **more):
    return [dict(i=i, n=n, **more) for i, n in enumerate(names)]


def player(name, life=20, lib=53, hand=(), gy=(), ex=(), bf=()):
    return dict(
        name=name,
        life=life,
        lib=lib,
        hand=cards(*hand),
        gy=cards(*gy),
        ex=cards(*ex),
        bf=list(bf),
    )


def picture(turn, phase='MAIN1', active='Ada', ada=None, ben=None):
    players = [ada or player('Ada'), ben or player('Ben')]
    return dict(turn=turn, phase=phase, active=active, players=players, stack=[], nlog=0, log=[])


def game(
    games,
    name,
    frames=None,
    summary={},
    replay={},
    seed='seed 7\nGAME OVER.\n',
    log='HAND Ada []\nTurn: Turn 1 (Ada)\nTurn: Turn 2 (Ben)\n',
    seat1=None,
    seat2=None,
):
    """A folder like the ones a game leaves. None leaves a file out."""
    folder = os.path.join(games, name)
    os.makedirs(folder)
    if summary is not None:
        s = dict(label='Red vs Auras', game=1, winner='Ada', turns=2, detail='Ben life 0')
        write(folder, 'summary.json', json.dumps(dict(s, **summary)))
    if replay is not None:
        r = dict(decks=['Red', 'Auras'], pilots=["Forge's AI", "Forge's AI"])
        r['frames'] = [picture(1), picture(2, active='Ben')] if frames is None else frames
        write(folder, 'replay.json.gz', gzip.compress(json.dumps(dict(r, **replay)).encode()))
    for file, text in (
        ('result.txt', seed),
        ('gamelog.txt', log),
        ('seat1.txt', seat1),
        ('seat2.txt', seat2),
    ):
        if text is not None:
            write(folder, file, text)
    return folder


def write(folder, file, data):
    with open(os.path.join(folder, file), 'wb') as f:
        f.write(data.encode() if isinstance(data, str) else data)


def contents(path):
    with open(path, 'rb') as f:
        return f.read()


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.games = os.path.join(self.tmp, 'games')
        self.db = os.path.join(self.tmp, 'build', 'games.sqlite')
        os.mkdir(self.games)
        # here a lock that is still held is a fault: fail, where a run would wait for ever
        flock = fcntl.flock
        patch = mock.patch('fcntl.flock', lambda fd, how: flock(fd, how | fcntl.LOCK_NB))
        patch.start()
        self.addCleanup(patch.stop)

    def build(self):
        said = games_db.build(self.games, self.db)
        return (said, *games_db.read(self.db))


class Build(Case):
    def test_every_column(self):
        bear = dict(i=1, n='Bear', pt='2/2')
        ada = player(
            'Ada',
            life=17,
            lib=40,
            hand=('Shock', 'Mountain', 'Shock'),
            gy=('a', 'b', 'c'),
            ex=('d',),
            bf=[
                bear,
                dict(i=2, n='Mountain', l=1),
                dict(i=8, n='Mountain', l=1),
                dict(i=3, n='Wall', pt='-3/4'),
                dict(i=4, n='Dryad Arbor', l=1, pt='1/-1'),
                dict(i=5, n='Gideon', pt='5/5', lo=0),
            ],
        )
        ben = player(
            'Ben',
            life=-2,
            lib=31,
            hand=('Plains',),
            gy=(),
            ex=('e', 'f'),
            bf=[dict(i=6, n='Jace', lo=4), dict(i=7, n='Séance')],
        )
        frames = [
            picture(1, 'MAIN1', 'Ben', ada, ben),
            picture(2, 'MAIN2', 'Ada'),
        ]
        # Ben first in the picture
        frames[0]['players'].reverse()
        game(
            self.games,
            'g1',
            frames,
            summary=dict(label='Red vs Auras, with help', game=4, winner='Ben', turns=9),
            replay=dict(pilots=['model-a', 'model-b']),
            seed='seed 42\nGAME OVER.\n',
            log='Turn: Turn 1 (Ben)\n',
        )
        said, games, turns = self.build()
        self.assertEqual(said, dict(games=1, turns=2, missing=0, unreadable=[]))
        self.assertEqual(
            games,
            [
                dict(
                    id='g1',
                    label='Red vs Auras, with help',
                    round=4,
                    deck_a='Red',
                    deck_b='Auras',
                    pilot_a='model-a',
                    pilot_b='model-b',
                    help_a=1,
                    help_b=1,
                    coach_a=None,
                    coach_b=None,
                    seed=42,
                    starter='Ben',
                    winner='Ben',
                    turns=9,
                    detail='Ben life 0',
                )
            ],
        )
        self.assertEqual(
            turns[0],
            dict(
                game='g1',
                turn=1,
                phase='MAIN1',
                active='Ben',
                life_a=17,
                life_b=-2,
                library_a=40,
                library_b=31,
                hand_a=3,
                hand_b=1,
                graveyard_a=3,
                graveyard_b=0,
                exile_a=1,
                exile_b=2,
                lands_a=3,
                lands_b=0,
                creatures_a=4,
                creatures_b=0,
                walkers_a=1,
                walkers_b=1,
                power_a=8,
                power_b=0,
                board_a=['Bear', 'Dryad Arbor', 'Gideon', 'Mountain', 'Mountain', 'Wall'],
                board_b=['Jace', 'Séance'],
                hand_cards_a=['Mountain', 'Shock', 'Shock'],
                hand_cards_b=['Plains'],
            ),
        )
        self.assertEqual((turns[1]['turn'], turns[1]['phase'], len(turns)), (2, 'MAIN2', 2))

    def test_the_tables(self):
        """The types of section 3, which Postgres would hold to."""
        game(self.games, 'g1')
        self.build()
        with contextlib.closing(sqlite3.connect(self.db)) as con:
            of = lambda t: {r[1]: (r[2], r[5]) for r in con.execute(f'PRAGMA table_info({t})')}
            games, turns = of('games'), of('turns')
            refers = [r[2:5] for r in con.execute('PRAGMA foreign_key_list(turns)')]
        texts = 'label deck_a deck_b pilot_a pilot_b starter winner detail'.split()
        want = {k: ('TEXT', 0) for k in texts}
        want.update({k: ('INTEGER', 0) for k in ('round', 'help_a', 'help_b', 'turns')})
        want.update(id=('TEXT', 1), seed=('BIGINT', 0))
        want.update(coach_a=('TEXT', 0), coach_b=('TEXT', 0))
        self.assertEqual(games, want)
        want = dict(game=('TEXT', 1), turn=('INTEGER', 2), phase=('TEXT', 0), active=('TEXT', 0))
        for side in 'ab':
            for k in 'life library hand graveyard exile lands creatures walkers power'.split():
                want[f'{k}_{side}'] = ('INTEGER', 0)
            want[f'board_{side}'] = want[f'hand_cards_{side}'] = ('TEXT', 0)
        self.assertEqual(turns, want)
        self.assertEqual(refers, [('games', 'game', 'id')])

    def test_which_picture(self):
        life = lambda turn, phase, n: picture(turn, phase, ada=player('Ada', life=n))
        game(
            self.games,
            'g1',
            [
                life(0, 'null', 1),
                life(1, 'UNTAP', 2),
                life(1, 'UPKEEP', 3),
                life(1, 'DRAW', 4),
                life(1, 'MAIN1', 5),
                life(1, 'MAIN2', 6),
                # nothing after the draw: the last one counts
                life(2, 'UNTAP', 7),
                life(2, 'DRAW', 8),
                life(2, 'UPKEEP', 9),
                # turn 3 was missed, and turn 4 starts late
                life(4, 'COMBAT_DAMAGE', 0),
                life(4, 'CLEANUP', 10),
            ],
        )
        said, _, turns = self.build()
        self.assertEqual(
            [(t['turn'], t['phase'], t['life_a']) for t in turns],
            [(1, 'MAIN1', 5), (2, 'UPKEEP', 9), (4, 'COMBAT_DAMAGE', 0)],
        )
        self.assertEqual(said['turns'], 3)

    def test_help(self):
        facts, none = 'You are Ada.\n  > facts\nok\n', '  > facts you\n> facts\n  > fact\n'
        model = dict(pilots=['m', 'm'])

        def one(name, label='Red vs Auras', **more):
            game(self.games, name, summary=dict(label=label), **more)

        one('a-plain', 'x, plain', replay=model, seat1=facts, seat2=facts)
        one('b-helped', 'x, with help', replay=model, seat1=none, seat2=none)
        one('c-ada', replay=model, seat1=facts, seat2=none)
        one('d-ben', replay=model, seat1=none, seat2=facts.replace('\n', '\r\n'))
        one('e-silent', replay=model, seat2=facts)
        one('f-ai', 'x, with help', replay=dict(pilots=["Forge's AI", 'm']), seat1=facts)
        one('g-person', 'x, plain', replay=dict(pilots=['m', 'you']), seat2=facts)
        one('h-bytes', replay=model, seat1=b'\xff\xfe\n  > facts\n', seat2=b'\xff  > facts\n')
        one('i-labelled', 'x, plain', replay=model)
        one('j-inside', 'x, plain and more', replay=model, seat1=facts, seat2=facts)
        _, games, _ = self.build()
        self.assertEqual(
            {g['id']: (g['help_a'], g['help_b']) for g in games},
            {
                'a-plain': (0, 0),
                'b-helped': (1, 1),
                'c-ada': (1, 0),
                'd-ben': (0, 1),
                'e-silent': (None, 1),
                'f-ai': (None, 1),
                'g-person': (0, None),
                'h-bytes': (1, 0),
                'i-labelled': (0, 0),
                'j-inside': (1, 1),
            },
        )

    def test_coached_games(self):
        def coach(*models):
            return dict(models=list(models), decisions=4, advised=3, followed=2)

        game(self.games, 'none')
        game(self.games, 'one', summary=dict(coach=dict(Ada=coach('google/gemma-3-4b'))))
        game(self.games, 'two', summary=dict(coach=dict(Ben=coach('b-model', 'a-model'))))
        good = coach('m')
        wrong = [None, [], {}, 'x', dict(Cy=good), dict(Ada=None), dict(Ada={})]
        wrong += [dict(Ada=dict(good, models=v)) for v in (None, 'm', [], [1], [''])]
        for key in ('decisions', 'advised', 'followed'):
            wrong += [dict(Ada=dict(good, **{key: v})) for v in (None, -1, '1', True)]
            wrong.append(dict(Ada={k: v for k, v in good.items() if k != key}))
        for i, value in enumerate(wrong):
            game(self.games, f'wrong-{i:02}', summary=dict(coach=value))
        said, games, _ = self.build()
        self.assertEqual(
            [(g['id'], g['coach_a'], g['coach_b']) for g in games],
            [
                ('none', None, None),
                ('one', 'google/gemma-3-4b', None),
                ('two', None, 'b-model, a-model'),
            ],
        )
        self.assertEqual(len(said['unreadable']), len(wrong))
        for _, reason in said['unreadable']:
            self.assertIn('summary.json: coach', reason)

    def test_games_that_cannot_be_used(self):
        game(self.games, 'good')
        game(self.games, 'drawn', summary=dict(winner='draw'))
        game(self.games, 'void', summary=dict(winner='void', turns=0), frames=[picture(0)])
        game(self.games, 'no-replay', replay=None)
        game(self.games, 'no-summary', summary=None)
        game(self.games, 'neither', summary=None, replay=None)
        cut = game(self.games, 'cut')
        whole = contents(os.path.join(cut, 'replay.json.gz'))
        write(cut, 'replay.json.gz', whole[: len(whole) // 2])
        write(game(self.games, 'not-json'), 'summary.json', '{"label": ')
        folder = game(self.games, 'no-winner')
        write(folder, 'summary.json', '{"label": "x", "game": 1, "turns": 2, "detail": ""}')
        write(self.games, 'formats-012.txt', 'not a game\n')
        said, games, turns = self.build()
        self.assertEqual(
            [(g['id'], g['winner']) for g in games],
            [('drawn', 'draw'), ('good', 'Ada'), ('void', 'void')],
        )
        self.assertEqual({t['game'] for t in turns}, {'drawn', 'good'})
        self.assertEqual((said['games'], said['turns'], said['missing']), (3, 4, 3))
        self.assertEqual(
            said['unreadable'],
            [
                ('cut', 'replay.json.gz is cut off'),
                ('no-winner', 'summary.json: winner is missing or wrong'),
                ('not-json', 'summary.json is not JSON'),
            ],
        )

    def test_wrong_shapes(self):
        """Valid JSON of the wrong shape, and files that are not what they should be."""
        game(self.games, 'good')
        bad = []

        def left_out(name, **more):
            bad.append(name)
            return game(self.games, name, **more)

        for i, value in enumerate(([], 5, None, 'x', True)):
            write(left_out(f'summary-{i}'), 'summary.json', json.dumps(value))
            write(
                left_out(f'replay-{i}'), 'replay.json.gz', gzip.compress(json.dumps(value).encode())
            )
        for key, values in dict(
            label=(None, 1, '\ud800'),
            game=('1', True, 1.0, 2**63),
            turns=('2', False, -1, 2**63),
            detail=(None, []),
            winner=('Cy', None, ['Ada']),
        ).items():
            for i, value in enumerate(values):
                left_out(f'summary-{key}-{i}', summary={key: value})
        for key, values in dict(
            decks=(None, 'ab', ['a'], ['a', 'b', 'c'], ['a', 1], {'a': 1, 'b': 2}),
            pilots=(None, ['a'], ['a', None]),
            frames=(None, {}, '', [5], [None]),
        ).items():
            for i, value in enumerate(values):
                left_out(f'replay-{key}-{i}', replay={key: value})

        def frame(name, change):
            f = picture(1, ada=player('Ada', hand=('x',), bf=[dict(n='y', pt='1/1')]))
            change(f)
            left_out(name, frames=[picture(2), f])

        for key, values in dict(
            turn=(None, '1', True, 1.5, -1, 2**63),
            phase=(None, 1),
            active=(None, '', 'Cy', 1),
            players=(None, {}, [], [player('Ada')], [player('Ada'), player('Ada')]),
        ).items():
            frame(f'gone-{key}', lambda f: f.pop(key))
            for i, value in enumerate(values):
                frame(f'frame-{key}-{i}', lambda f: f.update({key: value}))
        three = [player('Ada'), player('Ben'), player('Ben')]
        frame('three', lambda f: f.update(players=three))
        frame('not-a-player', lambda f: f.update(players=[5, player('Ben')]))
        for side in (0, 1):
            for key in ('name', 'life', 'lib', 'hand', 'gy', 'ex', 'bf'):
                frame(f'p{side}-gone-{key}', lambda f: f['players'][side].pop(key))
                for i, value in enumerate((None, '20', True, {}, [5])):
                    frame(f'p{side}-{key}-{i}', lambda f: f['players'][side].update({key: value}))
        mine = lambda zone: lambda f: f['players'][0][zone][0]
        for zone in ('hand', 'bf'):
            frame(f'{zone}-no-name', lambda f: mine(zone)(f).pop('n'))
            frame(f'{zone}-number', lambda f: mine(zone)(f).update(n=1))
            frame(f'{zone}-surrogate', lambda f: mine(zone)(f).update(n='\ud800'))
        for i, value in enumerate((None, 1, '', '1', 'x/1', '1/1/1', ' 1/1', f'{2**63}/1')):
            frame(f'pt-{i}', lambda f: mine('bf')(f).update(pt=value))
        big = dict(n='y', pt=f'{2**62}/1')
        frame('sum', lambda f: f['players'][0].update(bf=[big, big]))

        for file in ('summary.json', 'replay.json.gz', 'result.txt', 'gamelog.txt', 'seat1.txt'):
            folder = left_out(f'folder-{file}', replay=dict(pilots=['m', 'm']), seat1='', seat2='')
            os.remove(os.path.join(folder, file))
            os.mkdir(os.path.join(folder, file))
            folder = left_out(f'fifo-{file}', replay=dict(pilots=['m', 'm']), seat1='', seat2='')
            os.remove(os.path.join(folder, file))
            os.mkfifo(os.path.join(folder, file))
        folder = left_out('latin')
        whole = contents(os.path.join(folder, 'summary.json'))
        write(folder, 'summary.json', whole.replace(b'Red', b'R\xe9d'))
        write(left_out('not-gzip'), 'replay.json.gz', '{}')
        folder = left_out('bad-gzip')
        whole = contents(os.path.join(folder, 'replay.json.gz'))
        write(folder, 'replay.json.gz', whole[:10] + b'\xff' * 8 + whole[18:])
        write(left_out('deep'), 'summary.json', '[' * 100000)
        said, games, turns = self.build()
        self.assertEqual([g['id'] for g in games], ['good'])
        self.assertEqual({t['game'] for t in turns}, {'good'})
        self.assertEqual([n for n, _ in said['unreadable']], sorted(bad))
        self.assertEqual(said['missing'], 0)
        reasons = dict(said['unreadable'])
        self.assertEqual(reasons['bad-gzip'], 'replay.json.gz is cut off')
        self.assertEqual(reasons['deep'], 'summary.json is not JSON')
        self.assertEqual(reasons['fifo-result.txt'], 'result.txt is not a file')
        for name, reason in said['unreadable']:
            self.assertNotIn(self.tmp, reason, name)

    def test_a_fault_nobody_thought_of(self):
        game(self.games, 'a')
        game(self.games, 'b')
        game(self.games, 'c')
        starter = games_db._starter

        def fails(folder):
            if folder.endswith('b'):
                raise MemoryError
            return starter(folder)

        with mock.patch.object(games_db, '_starter', fails):
            said, games, turns = self.build()
        self.assertEqual([g['id'] for g in games], ['a', 'c'])
        self.assertEqual({t['game'] for t in turns}, {'a', 'c'})
        self.assertEqual(said['unreadable'], [('b', 'it cannot be read (MemoryError)')])

    def test_no_permission(self):
        game(self.games, 'good')
        closed = game(self.games, 'closed')
        shut = os.path.join(game(self.games, 'shut'), 'summary.json')
        for path in (closed, shut):
            os.chmod(path, 0)
            self.addCleanup(os.chmod, path, 0o700)
        if os.access(shut, os.R_OK):
            self.skipTest('this user may read anything')
        said, games, _ = self.build()
        self.assertEqual([g['id'] for g in games], ['good'])
        self.assertEqual([n for n, _ in said['unreadable']], ['closed', 'shut'])

    def test_odd_names(self):
        game(self.games, 'good')
        loop = os.path.join(self.games, 'loop')
        os.symlink(loop, loop)
        said, games, _ = self.build()
        self.assertEqual([g['id'] for g in games], ['good'])
        self.assertEqual((said['missing'], said['unreadable']), (0, []))
        try:
            game(self.games, os.fsdecode(b'bad\xff'))
        except OSError:
            self.skipTest('this file system takes only UTF-8 names')
        said, games, _ = self.build()
        self.assertEqual([g['id'] for g in games], ['good'])
        self.assertEqual(
            said['unreadable'],
            [(os.fsdecode(b'bad\xff'), 'the name of the folder is missing or wrong')],
        )
        self.assertEqual(games_db._shown(said['unreadable'][0][0]), 'bad\\udcff')

    def test_seed_and_starter(self):
        big = 9223372036854775807
        game(
            self.games,
            'a',
            seed=f'seed {big}\nrest\n',
            log='Turn: Turn 1 (Ben)\r\nTurn: Turn 1 (Ada)\n',
        )
        game(self.games, 'b', seed=None, log=None)
        game(self.games, 'c', seed=f'seed {-big - 1}', log='Turn: Turn 2 (Ben)\n')
        game(self.games, 'd', seed=f'seed {big + 1}\n', log='x Turn: Turn 1 (Ben)\n')
        game(self.games, 'e', seed='GAME CRASHED\nseed 5\n', log='Turn: Turn 1 (Cy)\n')
        game(self.games, 'f', seed='seed five\n', log=b'\xff\nTurn: Turn 1 (Ada)\n')
        game(self.games, 'g', seed='', log='Turn: Turn 1 (Ben) more\nTurn: Turn 1 (Ada)\n')
        game(self.games, 'h', seed=b'\xff\n', log='')
        said, games, _ = self.build()
        self.assertEqual(said['unreadable'], [])
        self.assertEqual(
            [(g['seed'], g['starter']) for g in games],
            [
                (big, 'Ben'),
                (None, None),
                (-big - 1, None),
                (None, None),
                (None, None),
                (None, 'Ada'),
                (None, 'Ada'),
                (None, None),
            ],
        )

    def test_rebuilt_whole(self):
        game(self.games, 'a')
        game(self.games, 'b')
        _, games, turns = self.build()
        old = contents(self.db)
        self.assertEqual(self.build()[1:], (games, turns))
        game(self.games, 'c')
        add = games_db._add

        def halfway(error):
            done = []

            def one(*args):
                if done:
                    raise error
                done.append(add(*args))

            return mock.patch.object(games_db, '_add', one)

        for error in (OSError('the disk is full'), KeyboardInterrupt()):
            with halfway(error), self.assertRaises(type(error)):
                games_db.build(self.games, self.db)
            self.assertEqual(contents(self.db), old)
            self.assertEqual(os.listdir(os.path.dirname(self.db)), ['games.sqlite'])
        with mock.patch('os.replace', side_effect=OSError('no')), self.assertRaises(OSError):
            games_db.build(self.games, self.db)
        self.assertEqual(contents(self.db), old)
        self.assertEqual(os.listdir(os.path.dirname(self.db)), ['games.sqlite'])

        # killed outright, halfway: what it leaves behind does not spoil the next run
        code = (
            'import os, signal, sys; sys.path.insert(0, sys.argv[1]); import games_db\n'
            'add = games_db._add\n'
            'def one(con, table, row):\n'
            '    add(con, table, row)\n'
            '    if row.get("id") == "b": os.kill(os.getpid(), signal.SIGKILL)\n'
            'games_db._add = one\n'
            'games_db.build(sys.argv[2], sys.argv[3])\n'
        )
        tools = os.path.join(H, 'tools')
        run = subprocess.run([sys.executable, '-c', code, tools, self.games, self.db])
        self.assertEqual(run.returncode, -signal.SIGKILL)
        self.assertEqual(contents(self.db), old)
        self.assertTrue(os.path.exists(self.db + '.part'))
        write(os.path.dirname(self.db), 'games.sqlite.part', 'rubbish')

        for file in os.listdir(os.path.join(self.games, 'a')):
            os.remove(os.path.join(self.games, 'a', file))
        os.rmdir(os.path.join(self.games, 'a'))
        _, games, turns = self.build()
        self.assertEqual([g['id'] for g in games], ['b', 'c'])
        self.assertEqual([t['game'] for t in turns], ['b', 'b', 'c', 'c'])
        self.assertEqual(os.listdir(os.path.dirname(self.db)), ['games.sqlite'])

    def test_two_runs_at_once(self):
        """A second run waits, so no run can put the other's unfinished file in place."""
        game(self.games, 'a')
        self.build()
        old = contents(self.db)
        game(self.games, 'b')
        # says when it has to wait for the lock, and stops with its first row written
        code = (
            'import fcntl, sys; sys.path.insert(0, sys.argv[1]); import games_db\n'
            'add, flock = games_db._add, fcntl.flock\n'
            'def one(*args):\n'
            '    add(*args)\n'
            '    games_db._add = add\n'
            '    print("inside", flush=True)\n'
            '    sys.stdin.readline()\n'
            'def lock(fd, how):\n'
            '    try: flock(fd, how | fcntl.LOCK_NB)\n'
            '    except BlockingIOError:\n'
            '        print("waiting", flush=True)\n'
            '        flock(fd, how)\n'
            'games_db._add, fcntl.flock = one, lock\n'
            'games_db.build(sys.argv[2], sys.argv[3])\n'
        )
        args = [sys.executable, '-c', code, os.path.join(H, 'tools'), self.games, self.db]

        def start():
            run = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            # only so that a fault cannot hang the tests
            guard = threading.Timer(20, run.kill)
            guard.start()
            self.addCleanup(run.communicate)
            self.addCleanup(run.kill)
            self.addCleanup(guard.cancel)
            return run

        first = start()
        self.assertEqual(first.stdout.readline(), 'inside\n')
        second = start()
        said = second.stdout.readline()
        self.assertEqual(contents(self.db), old)
        first.stdin.write('\n')
        first.stdin.flush()
        self.assertEqual(first.wait(), 0)
        if said == 'waiting\n':
            self.assertEqual(second.stdout.readline(), 'inside\n')
        second.kill()
        second.wait()
        self.assertEqual([g['id'] for g in games_db.read(self.db)[0]], ['a', 'b'])
        self.assertEqual(said, 'waiting\n')
        # the killed run holds nothing any more
        self.assertEqual(self.build()[0]['games'], 2)

    def test_the_lock_is_let_go(self):
        def free():
            fd = os.open(os.path.dirname(self.db), os.O_RDONLY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)

        game(self.games, 'a')
        replace = os.replace

        def held(*args):
            # still locked while the new file takes the old one's place
            self.assertRaises(BlockingIOError, free)
            # and finished: a commit that fails after this would have cost the old file
            self.assertEqual([g['id'] for g in games_db.read(args[0])[0]], ['a'])
            replace(*args)

        with mock.patch('os.replace', side_effect=held) as replaced:
            games_db.build(self.games, self.db)
        replaced.assert_called_once()
        free()
        for error in (OSError('the disk is full'), KeyboardInterrupt()):
            with mock.patch.object(games_db, '_add', side_effect=error):
                with self.assertRaises(type(error)):
                    games_db.build(self.games, self.db)
            free()

    def test_no_folder(self):
        game(self.games, 'a')
        self.build()
        old = contents(self.db)
        with self.assertRaises(FileNotFoundError):
            games_db.build(os.path.join(self.tmp, 'none'), self.db)
        self.assertEqual(contents(self.db), old)
        with self.assertRaises(FileNotFoundError):
            games_db.build(os.path.join(self.tmp, 'none'), os.path.join(self.tmp, 'new', 'x'))
        self.assertEqual(sorted(os.listdir(self.tmp)), ['build', 'games'])

    def test_games_are_only_read(self):
        game(self.games, 'a', replay=dict(pilots=['m', 'm']), seat1='', seat2='')

        def state():
            return [
                (path, sorted(dirs), {f: contents(os.path.join(path, f)) for f in files})
                for path, dirs, files in os.walk(self.games)
            ]

        before = state()
        self.build()
        self.assertEqual(state(), before)


class Read(Case):
    def test_read(self):
        for name in ('b', 'a', 'C'):
            game(self.games, name, [picture(10), picture(2), picture(1)])
        games_db.build(self.games, self.db)
        # stored out of order
        with contextlib.closing(sqlite3.connect(self.db)) as con, con:
            con.execute("UPDATE games SET rowid = 9 WHERE id = 'C'")
        games, turns = games_db.read(self.db)
        self.assertEqual([g['id'] for g in games], ['C', 'a', 'b'])
        self.assertEqual(
            [(t['game'], t['turn']) for t in turns],
            [(g, t) for g in ('C', 'a', 'b') for t in (1, 2, 10)],
        )
        for key in ('board_a', 'board_b', 'hand_cards_a', 'hand_cards_b'):
            self.assertEqual(turns[0][key], [])
        for path in (os.path.join(self.tmp, 'none.sqlite'), self.games):
            with self.assertRaises(FileNotFoundError):
                games_db.read(path)
        self.assertEqual(sorted(os.listdir(self.tmp)), ['build', 'games'])

    def test_a_name_with_marks(self):
        game(self.games, 'a')
        db = os.path.join(self.tmp, 'what? #1 %41.sqlite')
        games_db.build(self.games, db)
        self.assertEqual([g['id'] for g in games_db.read(db)[0]], ['a'])


class Command(Case):
    def run_it(self, *args, cwd=None):
        script = os.path.join(H, 'tools', 'games_db.py')
        run = subprocess.run(
            [sys.executable, script, *args], cwd=cwd or self.tmp, capture_output=True, text=True
        )
        return run.returncode, run.stdout, run.stderr

    def test_output(self):
        game(self.games, 'a')
        game(self.games, 'b', replay=None)
        game(self.games, 'c', summary=dict(winner='x'))
        write(game(self.games, 'd\ne'), 'summary.json', '5')
        self.assertEqual(
            self.run_it('--games', 'games', '--db', 'new/x.sqlite'),
            (
                0,
                '1 games and 2 turns in new/x.sqlite.\n'
                'Left out 3 folders: 1 without summary.json or replay.json.gz, 2 that cannot be read.\n'
                'Cannot read c: summary.json: winner is missing or wrong\n'
                'Cannot read d\\ne: summary.json: label is missing or wrong\n',
                '',
            ),
        )
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, 'new', 'x.sqlite')))
        code, out, err = self.run_it('--games', 'none', '--db', 'y.sqlite')
        self.assertEqual((code, out, err), (1, '', 'There is no folder none.\n'))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'y.sqlite')))
        # a folder where the file should be, and a file where its folder should be
        for db in ('games', 'games/a/summary.json/z.sqlite'):
            code, out, err = self.run_it('--games', 'games', '--db', db)
            self.assertEqual((code, out), (1, ''), db)
            self.assertTrue(err.startswith(f'Cannot write {db}: '), err)
            self.assertNotIn('Traceback', err)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'games.part')))

    def test_the_database_fails(self):
        full = sqlite3.OperationalError('database or disk is full')
        err = io.StringIO()
        with mock.patch('sqlite3.connect', side_effect=full), contextlib.redirect_stderr(err):
            self.assertEqual(games_db._main(['--games', self.games, '--db', self.db]), 1)
        self.assertEqual(err.getvalue(), f'Cannot write {self.db}: database or disk is full\n')

    def test_a_folder_that_cannot_be_opened(self):
        denied = PermissionError(13, 'Permission denied')
        err = io.StringIO()
        with mock.patch('os.open', side_effect=denied), contextlib.redirect_stderr(err):
            self.assertEqual(games_db._main(['--games', self.games, '--db', self.db]), 1)
        self.assertEqual(err.getvalue(), f'Cannot write {self.db}: Permission denied\n')

    def test_defaults(self):
        self.assertEqual(games_db.DB, os.path.join(H, 'build', 'games.sqlite'))
        said = dict(games=1020, turns=17209, missing=6, unreadable=[])
        out = io.StringIO()
        with mock.patch.object(games_db, 'build', return_value=said) as build:
            with mock.patch('os.listdir'), contextlib.redirect_stdout(out):
                self.assertEqual(games_db._main([]), 0)
        build.assert_called_once_with(os.path.join(H, 'games'), games_db.DB)
        self.assertEqual(
            out.getvalue(),
            '1020 games and 17209 turns in build/games.sqlite.\n'
            'Left out 6 folders: 6 without summary.json or replay.json.gz, 0 that cannot be read.\n',
        )

    def test_only_place_with_sql(self):
        files = subprocess.run(
            ['git', 'ls-files', '-z', '*.py'], cwd=H, capture_output=True, check=True
        ).stdout.decode()
        found = []
        for name in files.split('\0'):
            if not name or name.startswith('tests/') or name == 'tools/games_db.py':
                continue
            with open(os.path.join(H, name), encoding='utf-8') as f:
                for node in ast.walk(ast.parse(f.read())):
                    names = []
                    if isinstance(node, ast.Import):
                        names = [a.name for a in node.names]
                    elif isinstance(node, ast.ImportFrom):
                        names = [node.module or '']
                    if any(n.split('.')[0] in ('sqlite3', '_sqlite3') for n in names):
                        found.append(name)
        self.assertEqual(found, [])


if __name__ == '__main__':
    unittest.main()
