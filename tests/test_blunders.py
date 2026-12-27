"""Blunder counts (spec 025), from made-up transcripts and saved ones. No model and no table."""

import contextlib, io, json, os, re, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import advice, blunders, prompts

BEAR = 'Test Bear | {1}{G} | Creature - Bear | 2/2 | Sample rules text.'
BOLT = 'Test Bolt | {R} | Instant | Sample rules text.'
FIELD = 'Test Field | no cost | Basic Land - Forest | ({T}: Add {G}.)'
ZAP = 'Test Zap | {R} | Instant | Test Zap deals 1 damage to any target.'
BRAND = (
    'Fanatical Firebrand | {R} | Creature - Goblin Pirate | 1/1 | Haste\\n{T}, Sacrifice '
    'Fanatical Firebrand: It deals 1 damage to any target.'
)
# the other cards with damage in their text that the rules of spec 018 know
KNOWN = (
    'Burst Lightning',
    'Chandra, Torch of Defiance',
    'Hired Claw',
    'Lightning Strike',
    'Nova Hellkite',
    'Plasma Bolt',
    'Tomik, Izzet Sparkmage',
)
PLAIN_DECK = (BEAR, BOLT, FIELD)
BRAND_DECK = (BRAND, BEAR, FIELD)

PLAY_FIELD = 'play Test Field  id8'
CAST_BEAR = 'cast Test Bear {{1}{G}}  id2'
CAST_BOLT = 'cast Test Bolt {{R}}  id5'
USE_BRAND = (
    'activate Fanatical Firebrand {{T}, Sacrifice CARDNAME} {T}, Sacrifice Fanatical '
    'Firebrand: It deals 1 damage to any target.  id13'
)
USE_RELIC = 'activate Test Relic {{T}} {T}: Draw a card.  id14'
AUTO, FALLBACK = 'automatic', 'FALLBACK: no usable answer'


def board(turn, side='MINE', phase='MAIN1', theirs='', mine='', stack=''):
    lines = [
        f'== Turn {turn} ({side}) {phase} | me 20 life, lib 50 | them 20 life, hand 4 | pool 0',
        '  THEIRS {Island=1}' + theirs,
        '  MINE {Test Field=3}' + mine,
        '  MY GY {}',
        '  THEIR GY {}',
        '  MY HAND: Test Field, ',
    ]
    return '\n'.join(lines + ([f'  STACK: {stack}'] if stack else []))


def act(turn, picked, *offered, why='a reason', **where):
    """One priority decision: the question, what was picked, and why as the log has it."""
    options = ''.join(f'\n    #{i} {o}' for i, o in enumerate(offered))
    return board(turn, **where) + options, picked, why


def damage(picked, *targets, choose='1', why='a reason'):
    """One question about damage."""
    options = ''.join(f'\n    #{i} {o}' for i, o in enumerate(targets))
    return (
        '  HARMFUL\n  BURN 2 0 20\n? TARGET for Test Bolt: CARDNAME deals 2 damage to any '
        f'target.  [choose {choose}]{options}',
        picked,
        why,
    )


ADA_BOTH = ('Ada', 'Ben', 'Test Bear 2/2 [mine] id2', 'Test Bear 2/2 [theirs] id90')


def game_files(folder, steps, deck=PLAIN_DECK, seat='Ada', facts='', extra=''):
    """A transcript and a log for these decisions, as a game leaves them."""
    cards = '\n'.join(f'4 {card}' for card in deck)
    text = ''
    log = []
    for i, (question, picked, why) in enumerate(steps):
        text += question + '\n'
        if not i:
            # the table is asked for the text of every card the pilot reads about
            looked = ''.join(f'  > card {c.split(" | ")[0]}\n{c}\n' for c in (BEAR, BOLT, BRAND))
            text += f'  > deck\n{cards}\n  > card Island\nno such card\n{looked}'
        text += f'  > facts\n{facts}{extra}  > {picked}\n'
        log.append(f'T1 {seat}: something  [{why}]')
        log.append("   bad reply (No JSON answer found.): 'x'")
    text += 'GAME OVER. Winner: Ada on turn 9 | Ben lost\n'
    os.makedirs(folder, exist_ok=True)
    write(folder, f'seat{1 if seat == "Ada" else 2}.txt', text)
    write(folder, f'decisions-{seat}.txt', '\n'.join(log) + '\n')


def write(folder, name, text):
    with open(os.path.join(folder, name), 'w', encoding='utf-8') as f:
        f.write(text)


def temp(test):
    t = tempfile.TemporaryDirectory(prefix='with space ')
    test.addCleanup(t.cleanup)
    return t.name


class Made(unittest.TestCase):
    def counted(self, steps, coach=False, seat='Ada', **more):
        folder = temp(self)
        game_files(folder, steps, seat=seat, **more)
        return blunders.game(folder, seat, coach)


DAMAGE = [
    damage('#2', *ADA_BOTH),  # its own creature
    damage('#1', *ADA_BOTH),  # the opponent
    damage('#0;#2', *ADA_BOTH, choose='2'),
    damage('#1', 'Ben', 'Test Bear 2/2 [theirs] id90'),  # one side only
    damage('#0', *ADA_BOTH),  # itself
    damage('#0', 'Ada', 'Test Bear 2/2 [mine] id2'),  # only its own side
]


class Counts(Made):
    def test_own_side(self):
        self.assertEqual(blunders.COUNTS, ('own_side', 'ended', 'wasted'))
        self.assertEqual(self.counted(DAMAGE), dict(own_side=[2, 3], ended=[0, 0], wasted=None))

    def test_own_side_with_help(self):
        self.assertEqual(self.counted(DAMAGE)['own_side'], [2, 3])
        # help takes its own side off the menu, so the same game cannot be followed
        steps = [damage('#1', *ADA_BOTH), damage('#3', *ADA_BOTH)]
        self.assertEqual(self.counted(steps, coach=True)['own_side'], [0, 0])

    def test_ended(self):
        both = (PLAY_FIELD, CAST_BOLT, CAST_BEAR)
        steps = [
            # three decisions, one turn
            act(3, PLAY_FIELD, *both),
            act(3, CAST_BOLT, *both[1:]),
            act(3, 'turn', CAST_BEAR),
            # cast, and nothing left to cast at the end
            act(5, CAST_BEAR, CAST_BEAR),
            act(5, 'turn', CAST_BOLT),
            # no creature at all, their turn, a spell on the stack, not a main phase
            act(7, 'turn', CAST_BOLT),
            act(8, 'pass', CAST_BEAR, side='THEIRS'),
            act(9, 'ok', CAST_BEAR, stack='Test Bolt by Ben - Test Bolt'),
            act(11, 'pass', CAST_BEAR, phase='UPKEEP'),
            # the turn ended when no creature was on the menu any more
            act(13, 'next', CAST_BEAR),
            act(13, 'turn', CAST_BOLT, phase='MAIN2'),
        ]
        self.assertEqual(self.counted(steps)['ended'], [1, 3])
        self.assertEqual(self.counted([act(3, 'turn', CAST_BEAR, phase='MAIN2')])['ended'], [1, 1])
        # the pick can come twice in one turn, and the turn is still one
        twice = [act(3, 'turn', CAST_BEAR, phase='MAIN2') for _ in range(2)]
        self.assertEqual(self.counted(twice)['ended'], [1, 1])

    def test_ended_with_help(self):
        steps = [
            act(3, 'next', CAST_BEAR),
            act(3, 'turn', CAST_BOLT, phase='MAIN2'),
        ]
        self.assertEqual(self.counted(steps, coach=True)['ended'], [0, 1])
        # help puts the land first, so the creature is not on the pilot's menu
        steps = [act(3, PLAY_FIELD, PLAY_FIELD, CAST_BEAR, CAST_BOLT)]
        self.assertEqual(self.counted(steps, coach=True)['ended'], [0, 0])
        self.assertEqual(self.counted(steps)['ended'], [0, 1])

    def test_wasted(self):
        killable = ' | Test Bear 2/1 [theirs] id90'
        steps = [
            act(3, USE_BRAND, USE_BRAND),  # for nothing
            act(5, 'next', USE_BRAND),  # could have
            act(7, USE_BRAND, USE_BRAND, theirs=killable),  # it kills something
            act(9, 'pass', USE_BRAND, side='THEIRS'),  # it may be a good response
            act(11, 'next', CAST_BEAR),  # no ability
        ]
        with mock.patch.object(advice, 'judge', wraps=advice.judge) as judge:
            counts = self.counted(steps, coach=True, deck=BRAND_DECK)
        self.assertEqual(counts['wasted'], [1, 2])
        self.assertEqual(judge.call_count, 4)
        # another ability is not the Firebrand's
        other = [act(3, USE_RELIC, USE_BRAND, USE_RELIC)]
        self.assertEqual(self.counted(other, coach=True, deck=BRAND_DECK)['wasted'], [0, 1])
        # the facts of the table are judged with: the attack and the ability together can win
        facts = '  FACT Attacking with everything deals 19 if nothing blocks. They have 20 life.\n'
        counts = self.counted(steps[:1], coach=True, deck=BRAND_DECK, facts=facts)
        self.assertEqual(counts['wasted'], [0, 0])

    def test_wasted_not_counted(self):
        steps = [act(3, USE_BRAND, USE_BRAND)]
        with mock.patch.object(advice, 'judge', wraps=advice.judge) as judge:
            self.assertIsNone(self.counted(steps, deck=BRAND_DECK)['wasted'])
            for deck in (
                PLAIN_DECK,
                (*BRAND_DECK, ZAP),
                (*BRAND_DECK, ZAP.replace('deals 1 damage', 'Damage')),
            ):
                self.assertIsNone(self.counted(steps, coach=True, deck=deck)['wasted'], deck)
            judge.assert_not_called()
        known = [f'{name} | {{R}} | Instant | It deals 2 damage.' for name in KNOWN]
        counts = self.counted(steps, coach=True, deck=(*BRAND_DECK, *known))
        self.assertEqual(counts['wasted'], [1, 1])

    def test_only_asked(self):
        def steps(why):
            return [
                damage('#2', *ADA_BOTH, why=why),
                act(3, 'turn', CAST_BEAR, why=why),
                act(5, USE_BRAND, USE_BRAND, why=why),
            ]

        counts = self.counted(steps('a reason'), coach=False, deck=BRAND_DECK)
        self.assertEqual((counts['own_side'], counts['ended']), ([1, 1], [1, 1]))
        self.assertEqual(
            self.counted(steps('2 of 3 votes: x'), coach=False, deck=BRAND_DECK)['ended'], [1, 1]
        )
        for why in (AUTO, FALLBACK):
            counts = self.counted(steps(why), coach=False, deck=BRAND_DECK)
            self.assertEqual((counts['own_side'], counts['ended']), ([0, 0], [0, 0]), why)
            counts = self.counted(steps(why)[2:], coach=True, deck=BRAND_DECK)
            self.assertEqual(counts['wasted'], [0, 0], why)

    def test_ben(self):
        # one pick in each game, so that Ada's side cannot stand in for Ben's
        for picked, expected in (('#1', [1, 1]), ('#0', [0, 1])):
            folder = temp(self)
            game_files(folder, [damage(picked, 'Ada', 'Ben')], seat='Ben')
            self.assertEqual(sorted(os.listdir(folder)), ['decisions-Ben.txt', 'seat2.txt'])
            self.assertEqual(blunders.game(folder, 'Ben', False)['own_side'], expected, picked)
            self.assertEqual(blunders.arm([folder], 'Ben', False)['own_side'], expected, picked)

    def test_saved_games(self):
        """A saved transcript with the moves of its game, each as if the model was asked."""
        for name, coach, expected in (
            ('red-lantern', False, dict(own_side=[0, 7], ended=[1, 7], wasted=None)),
            ('red-mirror', True, dict(own_side=[0, 0], ended=[2, 5], wasted=[3, 3])),
        ):
            folder = temp(self)
            shutil.copy(
                os.path.join(ROOT, 'tests', 'prompts', name + '.txt'),
                os.path.join(folder, 'seat1.txt'),
            )
            saved = prompts.read(
                os.path.join(ROOT, 'tests', 'prompts', f'{name}.{"help" if coach else "plain"}.txt')
            )
            asked = re.findall(r'^asked: (\w+)', saved, re.M)
            log = [f'T1 Ada: x  [{"a reason" if x == "yes" else "automatic"}]' for x in asked]
            write(folder, 'decisions-Ada.txt', '\n'.join(log))
            self.assertEqual(blunders.game(folder, 'Ada', coach), expected, coach)


class Arm(Made):
    def test_skipped(self):
        top = temp(self)

        def made(name, steps, **more):
            folder = os.path.join(top, name)
            game_files(folder, steps, **more)
            return folder

        steps = [damage('#2', *ADA_BOTH), act(3, 'turn', CAST_BEAR)]
        good = made('good', steps)
        bad = {}
        for name in ('no seat', 'no log', 'more', 'fewer', 'bytes'):
            bad[name] = made(name, steps)
        os.remove(os.path.join(bad['no seat'], 'seat1.txt'))
        os.remove(os.path.join(bad['no log'], 'decisions-Ada.txt'))
        write(bad['more'], 'decisions-Ada.txt', 'T1 Ada: x  [r]\n' * 3)
        write(bad['fewer'], 'decisions-Ada.txt', 'T1 Ada: x  [r]\n')
        with open(os.path.join(bad['bytes'], 'seat1.txt'), 'ab') as f:
            f.write(b'\xff\n')
        # the deck names a card whose rules text the transcript does not have
        bad['card'] = made('card', [act(3, 'turn', 'cast Test Ghost {{B}}  id3', CAST_BEAR)])
        bad['menu'] = made('menu', [act(3, CAST_BOLT, CAST_BEAR)])
        bad['move'] = made('move', steps)
        text = prompts.read(os.path.join(bad['move'], 'seat1.txt'))
        write(bad['move'], 'seat1.txt', text[: text.rindex('  > turn')])
        # a question that never comes: the same view would be asked for again and again
        bad['round'] = made('round', steps)
        write(bad['round'], 'seat1.txt', 'nothing here\n  > deck\n  > view\nstill nothing\n')
        reasons = {
            'no seat': r'^cannot read seat1\.txt \(',
            'no log': r'^cannot read decisions-Ada\.txt \(',
            'more': r'^the replay has 2 decisions and the decisions file has 3$',
            'fewer': r'^the replay has 2 decisions and the decisions file has 1$',
            'bytes': r'^cannot read seat1\.txt \(it is not UTF-8\)$',
            'card': r'"card Test Ghost", which is not in the transcript$',
            'menu': r'^decision 1: the pick is not on the replayed menu: cast Test Bolt',
            'move': r'needs "a move", which is not in the transcript$',
            'round': r'^the replay goes round without reaching a question$',
        }
        self.assertEqual(sorted(reasons), sorted(bad))
        # so that a replay that goes round fails the test and does not hang it
        calls, send = [], prompts.Replay.send

        def limited(replay, *commands):
            calls.append(1)
            if len(calls) > 2000:
                raise RuntimeError('the replay never ends')
            return send(replay, *commands)

        patch = mock.patch.object(prompts.Replay, 'send', limited)
        patch.start()
        self.addCleanup(patch.stop)
        for name, folder in bad.items():
            with self.subTest(name):
                with self.assertRaisesRegex(ValueError, reasons[name]) as e:
                    blunders.game(folder, 'Ada', False)
                self.assertNotIn(top, str(e.exception))
        for error in (KeyError, RuntimeError, IndexError):
            with mock.patch.object(blunders.formats, 'own_side', side_effect=error('x')):
                with self.assertRaisesRegex(ValueError, rf'^the replay failed \({error.__name__}'):
                    blunders.game(good, 'Ada', False)
                self.assertIsNone(blunders.arm([good], 'Ada', False))
        with self.assertRaisesRegex(ValueError, 'no seat "Cy"'):
            blunders.game(good, 'Cy', False)
        self.assertEqual(
            blunders.arm([good, *bad.values(), good], 'Ada', False),
            dict(games=2, skipped=len(bad), own_side=[2, 2], ended=[2, 2], wasted=None),
        )
        self.assertIsNone(blunders.arm(list(bad.values()), 'Ada', False))
        self.assertIsNone(blunders.arm([], 'Ada', False))
        # with help the facts are needed too
        folder = made('facts', [act(3, CAST_BEAR, CAST_BEAR)])
        text = prompts.read(os.path.join(folder, 'seat1.txt'))
        write(folder, 'seat1.txt', text.replace('  > facts\n', ''))
        with self.assertRaisesRegex(ValueError, 'needs "facts"'):
            blunders.game(folder, 'Ada', True)
        # one game that cannot judge the Firebrand leaves the whole arm without the count
        one = made('brand', [act(3, USE_BRAND, USE_BRAND)], deck=BRAND_DECK)
        two = made('zap', [act(3, USE_BRAND, USE_BRAND)], deck=(*BRAND_DECK, ZAP))
        self.assertEqual(blunders.arm([one, one], 'Ada', True)['wasted'], [2, 2])
        self.assertIsNone(blunders.arm([one, two], 'Ada', True)['wasted'])


def summary(folder, label, winner='Ada', **seats):
    seats = seats or dict(Ada='stand-in/tiny')
    seats = {name: dict(model=model) for name, model in seats.items()}
    write(folder, 'summary.json', json.dumps(dict(label=label, winner=winner, seats=seats)))


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = blunders.main(list(args))
    return code, out.getvalue().splitlines()


def snapshot(top):
    found = {}
    for path, folders, files in os.walk(top):
        found[path] = sorted(folders)
        for name in files:
            full = os.path.join(path, name)
            with open(full, 'rb') as f:
                found[full] = f.read(), os.stat(full).st_mtime_ns
    return found


CLOSING = [
    'These counts describe. They do not say whether the play was good, and they change no verdict.',
    'With help, damage at its own side has no chances. Fanatical Firebrand is judged only with help.',
    "The menus are worked out with today's play.py. Compare only games played by similar code.",
]


class Command(Made):
    def games(self):
        top = temp(self)

        def made(name, label, steps, winner='Ada', deck=PLAIN_DECK, **seats):
            folder = os.path.join(top, name)
            game_files(folder, steps, deck=deck)
            summary(folder, label, winner, **seats)
            return folder

        plain = [damage('#2', *ADA_BOTH), act(3, 'turn', CAST_BEAR)]
        helped = [act(3, USE_BRAND, USE_BRAND)]
        made('a-0', 'A vs B, plain', plain)  # before the range
        made('a-1', 'A vs B, with help', helped, deck=BRAND_DECK)
        made('a-2', 'A vs B, plain', plain, winner='Ben')
        made('a-3', 'A vs B, plain', plain, winner='draw')
        made('a-4', 'A vs B, plain', plain, winner='void')
        os.remove(os.path.join(made('a-5', 'A vs B, plain', plain), 'seat1.txt'))
        made('a-6', 'A vs B, plain', plain, Ada='you')  # a person
        os.mkdir(os.path.join(top, 'a-7'))
        # without plain or with help in the label, a facts command says which it was
        made('b-1', 'A vs B', helped, deck=BRAND_DECK, Ada='other')
        folder = made('b-2', 'A vs B', plain, Ada='other')
        text = prompts.read(os.path.join(folder, 'seat1.txt'))
        write(folder, 'seat1.txt', text.replace('  > facts\n', ''))
        made('b-3', 'A vs\x1b B, plain', plain, Ada='other')
        os.remove(os.path.join(top, 'b-3', 'decisions-Ada.txt'))
        made('b-4', 'A vs B, plain', plain)  # after the range
        write(top, 'a-8', 'not a folder')
        return top

    def test_range(self):
        top = self.games()
        before = snapshot(top)
        code, out = run('a-1', 'b-3', '--games', top)
        self.assertEqual(snapshot(top), before)
        skipped = [re.sub(r' \(No such.*', '', line) for line in out[10:13]]
        self.assertEqual(
            out[:10] + skipped + out[13:],
            [
                'A vs B, with help | Ada | stand-in/tiny | with help',
                '    blunders in 1 games: own side 0 of 0, ended turn with castable creature '
                '0 of 0, Firebrand wasted 1 of 1 (100%)',
                'A vs B, plain | Ada | stand-in/tiny | plain',
                '    blunders in 2 games, 1 skipped: own side 2 of 2 (100%), ended turn with '
                'castable creature 2 of 2 (100%), Firebrand wasted not counted',
                'A vs B | Ada | other | with help',
                '    blunders in 1 games: own side 0 of 0, ended turn with castable creature '
                '0 of 0, Firebrand wasted 1 of 1 (100%)',
                'A vs B | Ada | other | plain',
                '    blunders in 1 games: own side 1 of 1 (100%), ended turn with castable '
                'creature 1 of 1 (100%), Firebrand wasted not counted',
                'A vs  B, plain | Ada | other | plain',
                '    no game could be counted',
                'Skipped a-5: cannot read seat1.txt',
                'Skipped a-7: cannot read summary.json',
                'Skipped b-3: cannot read decisions-Ada.txt',
                'Void games left out: 1',
                *CLOSING,
            ],
        )
        self.assertEqual(code, 0)
        self.assertEqual(snapshot(top), before)
        # one name is one game, and the folders of this repository are the default
        code, out = run('a-2', '--games', top)
        self.assertEqual((code, len(out)), (0, 6))
        self.assertIn('blunders in 1 games:', out[1])
        repository = temp(self)
        shutil.copytree(top, os.path.join(repository, 'games'))
        with mock.patch.object(blunders, 'H', repository):
            self.assertEqual(run('a-2'), (code, out))

    def test_broken_games(self):
        top = temp(self)
        broken = [
            '{',
            '[]',
            '{}',
            '{"label": "x", "winner": "Ada", "seats": []}',
            '{"label": 3, "winner": "Ada", "seats": {}}',
        ]
        for i, text in enumerate(broken):
            folder = os.path.join(top, f'a{i}')
            game_files(folder, [damage('#1', *ADA_BOTH)])
            write(folder, 'summary.json', text)
        # no transcript, and nothing in the label to say whether it had help
        folder = os.path.join(top, 'b')
        game_files(folder, [damage('#1', *ADA_BOTH)])
        summary(folder, 'A vs B')
        os.remove(os.path.join(folder, 'seat1.txt'))
        code, out = run('a0', 'b', '--games', top)
        self.assertEqual(code, 1)
        self.assertEqual(
            out[: len(broken) + 2],
            ['A vs B | Ada | stand-in/tiny | plain', '    no game could be counted']
            + [f'Skipped a{i}: summary.json is broken' for i in range(len(broken))],
        )
        self.assertTrue(out[len(broken) + 2].startswith('Skipped b: cannot read seat1.txt'))
        # JSON that is nested too deeply, which not every Python reports in the same way
        with mock.patch.object(blunders.json, 'loads', side_effect=RecursionError):
            code, out = run('a0', '--games', top)
        self.assertEqual((code, out[0]), (1, 'Skipped a0: summary.json is broken'))

    def test_blocks(self):
        top = temp(self)
        for name, label, model in (
            ('a', 'A vs B, plain', 'one'),
            ('b', 'A vs C, plain', 'one'),
            ('c', 'A vs B, plain', 'two'),
            ('d', 'A vs B, plain', 'one'),
        ):
            folder = os.path.join(top, name)
            game_files(folder, [damage('#1', *ADA_BOTH)])
            summary(folder, label, Ada=model)
        code, out = run('a', 'd', '--games', top)
        self.assertEqual(
            [(out[i], out[i + 1].split(':')[0].strip()) for i in (0, 2, 4)],
            [
                ('A vs B, plain | Ada | one | plain', 'blunders in 2 games'),
                ('A vs C, plain | Ada | one | plain', 'blunders in 1 games'),
                ('A vs B, plain | Ada | two | plain', 'blunders in 1 games'),
            ],
        )

    def test_two_models(self):
        top = temp(self)
        folder = os.path.join(top, 'g')
        game_files(folder, [damage('#1', *ADA_BOTH)])
        summary(folder, 'A vs B, plain', Ada='one', Ben='two')
        code, out = run('g', '--games', top)
        self.assertEqual(out[0], 'A vs B, plain | Ada | one | plain')
        self.assertEqual(
            out[2:4], ['A vs B, plain | Ben | two | plain', '    no game could be counted']
        )
        self.assertTrue(out[4].startswith('Skipped g (Ben): cannot read seat2.txt'))
        self.assertEqual(code, 0)
        # without plain or with help in the label, Ben's own transcript says which it was
        os.remove(os.path.join(folder, 'seat1.txt'))
        game_files(folder, [damage('#0', *ADA_BOTH)], seat='Ben')
        summary(folder, 'A vs B', Ben='two')
        code, out = run('g', '--games', top)
        self.assertEqual(out[0], 'A vs B | Ben | two | with help')

    def test_errors(self):
        top = self.games()

        def command(name):
            script = os.path.join(ROOT, 'tools', 'blunders.py')
            return subprocess.run(
                [sys.executable, '-B', script, name, '--games', top], capture_output=True, text=True
            )

        done = command('a-9')
        self.assertEqual(
            (done.returncode, done.stdout, done.stderr),
            (1, f'There is no folder a-9 in {top}.\n', ''),
        )
        done = command('a-2')
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        for args, message in (
            (('a-9',), f'There is no folder a-9 in {top}.'),
            (('a-9', 'b-1'), f'There is no folder a-9 in {top}.'),
            (('a-1', 'z'), f'There is no folder z in {top}.'),
            (('a-8',), f'There is no folder a-8 in {top}.'),
            (('b-1', 'a-1'), 'a-1 sorts before b-1.'),
        ):
            self.assertEqual(run(*args, '--games', top), (1, [message]), args)
        nowhere = os.path.join(top, 'nowhere')
        self.assertEqual(run('a', '--games', nowhere), (1, [f'There is no folder a in {nowhere}.']))
        # only a void game, then only a game that cannot be counted
        for name, void, more in (('a-4', 1, 0), ('a-5', 0, 3)):
            code, out = run(name, '--games', top)
            self.assertEqual(code, 1)
            self.assertEqual(
                out[more:][:1] if not more else out[1:2],
                [f'Void games left out: {void}'] if not more else ['    no game could be counted'],
            )
            self.assertEqual(out[-4:], [*CLOSING[:], 'No game could be counted.'][-4:])
            self.assertEqual(out[-5], f'Void games left out: {void}')


if __name__ == '__main__':
    unittest.main()
