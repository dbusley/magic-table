"""Asking for the target of an attack first, in games (spec 079), with stand-ins for the model and
the table."""

import contextlib, io, json, os, re, socket, sys, types, unittest, warnings
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import attacks, play, steps, target_first
import test_bench

# nothing listens here
DEAD = 'http://127.0.0.1:1'
BEAR = 'Grizzly Bear 2/2 [mine] id1'
OGRE = 'Gray Ogre 3/3 [mine] id2'
BIRD = 'Storm Crow 1/2 [mine] id3'
JACE = 'Jace loyalty 3 [theirs] id8'
LILIANA = 'Liliana loyalty 5 [theirs] id9'
THEM = 'your opponent (17 life)'
# the crow cannot attack Liliana
ATTACKS = [
    f'{BEAR} -> player',
    f'{BEAR} -> {JACE}',
    f'{BEAR} -> {LILIANA}',
    f'{OGRE} -> player',
    f'{OGRE} -> {JACE}',
    f'{OGRE} -> {LILIANA}',
    f'{BIRD} -> player',
    f'{BIRD} -> {JACE}',
]
NAMES = {'bear': 'Grizzly Bear 2/2', 'ogre': 'Gray Ogre 3/3', 'bird': 'Storm Crow 1/2'}
BOARD = (
    '== Turn 5 (MINE) COMBAT_DECLARE_ATTACKERS | me 20 life | them 17 life\n'
    '  MINE {}\n  THEIRS {}'
)


def answer(choice, reason='r', plan='p'):
    return json.dumps({'reason': reason, 'choice': choice, 'plan': plan})


class Stand:
    """Gives the replies in order, and the last one again after that."""

    name = 'stand-in'
    ollama = False

    def __init__(self, *replies):
        self.replies, self.asked = replies or (answer([1]),), []

    def ask(self, messages, temp=0.3):
        self.asked.append((messages, temp))
        return self.replies[min(len(self.asked), len(self.replies)) - 1]

    def prompts(self):
        return [messages[1]['content'] for messages, _ in self.asked]


def seat(model, switch=True, coach=True, votes=1):
    s = play.Seat(0, 'key', 'Ada', model, False, coach, votes, switch)
    s.decktext, s.state, s.count = '40 Mountain', BOARD, {}
    s.cards = dict.fromkeys(['Jace', 'Liliana'], '')
    return s


def attack(labels=ATTACKS):
    question = dict(kind='pick', q='ATTACK with', opts=list(labels), lo=0, hi=len(labels))
    return question, [(label, f'#{i}') for i, label in enumerate(labels)]


def printout(labels):
    options = ''.join(f'\n    #{i} {label}' for i, label in enumerate(labels))
    return f'{BOARD}\n? ATTACK with  [choose 0..{len(labels)}]{options}\n'


class Table(play.Seat):
    """The real loop of a seat, at a table with one attack."""

    labels = ATTACKS

    def send(self, *commands):
        if not commands:
            return printout(self.labels)
        if commands[0] in ('deck', 'facts') or commands[0].startswith('card '):
            return ''
        self.sent.append(commands)
        return 'GAME OVER'


def played(model, switch=True):
    """A seat that has played the one attack."""
    s = Table(0, 'key', 'Ada', model, False, True, 1, switch)
    s.sent = []
    s.play()
    return s


class TargetInGames(unittest.TestCase):
    def setUp(self):
        # no test may reach a server on this computer, whatever the code does
        for target, name in ((play, 'fetch'), (socket, 'create_connection')):
            patch = mock.patch.object(target, name, side_effect=AssertionError('the network'))
            patch.start()
            self.addCleanup(patch.stop)

    def saved_attacks(self, switch):
        """(case of tools/target_first.py, a seat at that attack, question, menu) for each attack
        with help and a planeswalker."""
        real, build, seen = play.Seat, attacks._case, []

        class Switched(real):
            def __init__(self, *a):
                super().__init__(*a, target_first=switch)

        def spy(s, raw, mode):
            facts = list(s.facts)
            case = build(s, raw, mode)
            s.facts = facts  # it adds facts for formats of its own
            seen.append((s, raw, mode))
            return case

        with mock.patch.object(play, 'Seat', Switched), mock.patch.object(attacks, '_case', spy):
            cases = target_first.cases()
        self.assertEqual(len(cases), len(seen))
        found = []
        for case, (s, raw, mode) in zip(cases, seen):
            if mode == 'help' and len(case.steps.targets) > 1:
                p = raw['question']
                found.append((case.steps, s, p, s.guard(p, s.menu(p))))
        self.assertGreater(len(found), 30)
        return found

    def test_questions(self):
        for case, s, p, m in self.saved_attacks(True):
            self.assertIsNone(s.automatic(p, m), case.name)
            for number, target in enumerate(case.targets, 1):
                s.model, s.plan = Stand(answer([number]), answer([])), ''
                s.decide(p, m)
                first, second = s.model.prompts()
                self.assertEqual(first, steps.target_prompt(case), case.name)
                # the second is asked with the same plan as the first, which was none
                self.assertEqual(second, steps.creatures_prompt(case, target), case.name)

    def test_all_else_as_today(self):
        for case, s, p, m in self.saved_attacks(False):
            s.model, s.plan = Stand(), ''
            self.assertEqual(s.decide(p, m), ([0], 'r'), case.name)
            self.assertEqual(s.model.prompts(), [case.prompts['today']], case.name)
            self.assertNotIn('target_first', s.n)
        s = played(Stand(answer([2])), False)
        self.assertEqual((s.sent, len(s.model.asked)), ([('#1',)], 1))

        def decided(switch, p, m, coach=True, lethal=()):
            model = Stand()
            s = seat(model, switch, coach)
            s.lethal = set(lethal)
            result = s.decide(p, m)
            if switch:
                self.assertEqual(s.n['target_first'], dict(attacks=0, walker=0, failed=0))
            return result, model.asked

        no_walker = attack([label for label in ATTACKS if label.endswith('-> player')])
        other = []
        for q, labels in (
            ('BLOCKS with', [f'{BEAR} blocks {OGRE}', f'{OGRE} blocks {BIRD}']),
            ('TARGET for Shock: x', [f'{BEAR} -> {JACE}', 'Ben']),
        ):
            p = dict(kind='pick', q=q, opts=labels, lo=1, hi=1, harm=False, good=False, burn=None)
            other.append((p, [(label, f'#{i}') for i, label in enumerate(labels)]))
        act = dict(kind='act', q='', opts=['play Mountain', 'pass'], lo=1, hi=1)
        other.append((act, [('play Mountain', 'play Mountain'), ('pass', 'pass')]))
        for p, m in [no_walker, *other]:
            off = decided(False, p, m)
            self.assertTrue(off[1], p['q'])
            self.assertEqual(decided(True, p, m), off, p['q'])
        p, m = attack()
        # a sure win, and a seat without help
        self.assertEqual(decided(True, p, m, lethal={'id1'}), decided(False, p, m, lethal={'id1'}))
        self.assertEqual(decided(True, p, m, lethal={'id1'})[1], [])
        self.assertEqual(decided(True, p, m, coach=False), decided(False, p, m, coach=False))
        self.assertEqual(len(decided(True, p, m, coach=False)[1]), 1)

    def test_commands(self):
        def command(target, sent):
            """The target by its number, and the creatures by their numbers."""
            s = played(Stand(answer([target]), answer(sent)))
            return s.sent, s.model.prompts()

        self.assertEqual(command(1, [1, 2, 3])[0], [('#0;#3;#6',)])  # the opponent
        self.assertEqual(command(2, [1, 2, 3])[0], [('#1;#4;#7',)])  # Jace
        self.assertEqual(command(3, [2])[0], [('#5',)])  # Liliana, with one of them
        self.assertEqual(command(2, [3, 1])[0], [('#1;#7',)])
        self.assertEqual(command(2, [])[0], [('none',)])
        self.assertEqual(command(2, [0])[0], [('none',)])
        asked = command(3, [])[1][1]
        self.assertIn('attack Liliana (loyalty 5).', asked)
        self.assertNotIn(NAMES['bird'], asked.split('\n\n')[-1])
        self.assertEqual(
            asked.split('\n\n')[-1].split('\n')[1:],
            ['Choose from 0 to 2 (use [] for none).', f'1. {NAMES["bear"]}', f'2. {NAMES["ogre"]}'],
        )

    def test_votes_and_failures(self):
        p, m = attack()
        votes = [answer([1], 'face'), answer([2], 'jace'), answer([2], 'jace')]
        model = Stand(*votes, answer([2], 'ogre'), answer([1], 'bear'), answer([2], 'ogre'))
        s = seat(model, votes=3)
        self.assertEqual(
            s.decide(p, m), ([4], 'target: 2 of 3 votes: jace | creatures: 2 of 3 votes: ogre')
        )
        self.assertEqual([temp for _, temp in model.asked], [0.8] * 6)

        # asked again, with today's message
        model = Stand('no', answer([1, 2]), answer([2]), answer([9]), answer([1]))
        s = seat(model)
        self.assertEqual(s.decide(p, m)[0], [1])
        again = [messages[-1]['content'] for messages, _ in model.asked if len(messages) > 2]
        self.assertEqual(
            again,
            [
                'No JSON answer found. Reply again with only the JSON.',
                'You chose 2 options, but must choose exactly 1. Reply again with only the JSON.',
                '[9] is not on the menu. Use numbers from 1 to 3. Reply again with only the JSON.',
            ],
        )
        self.assertEqual(s.n['bad'], 3)

        for replies, calls, walker in (
            (['no'], 3, 0),  # none to the first, so the second is not asked
            ([answer([2]), 'no'], 4, 1),
            ([answer([1]), 'no'], 4, 0),
        ):
            model = Stand(*replies)
            s = seat(model)
            s.plan = 'before'
            self.assertEqual(s.decide(p, m), ([], 'FALLBACK: no usable answer'), replies)
            self.assertEqual(len(model.asked), calls, replies)
            self.assertEqual(s.n['fallback'], 1, replies)
            self.assertEqual(s.n['target_first'], dict(attacks=1, walker=walker, failed=1))
            self.assertEqual(s.plan, 'before')
        self.assertEqual(played(Stand('no')).sent, [('none',)])

    def test_counts_and_log(self):
        model = Stand('no', answer([2], 'kill him', 'first'), 'no', answer([1], 'safe', 'second'))
        s = played(model)
        self.assertEqual(s.plan, 'second')
        counted = [s.n[k] for k in ('decisions', 'asked', 'bad', 'fallback')]
        self.assertEqual(counted, [1, 4, 2, 0])
        self.assertEqual(s.n['target_first'], dict(attacks=1, walker=1, failed=0))
        lines = [line for line in s.log if line.startswith('T5 ')]
        self.assertEqual(
            lines,
            [f'T5 Ada: ATTACK with -> {BEAR} -> {JACE}  [target: kill him | creatures: safe]'],
        )

        p, m = attack()
        model = Stand(answer([2], plan='first'), answer([1], plan='second'))
        s = seat(model)
        s.plan = 'old plan'
        s.decide(p, m)
        for prompt in model.prompts():
            self.assertIn('Your plan from last time: old plan', prompt)
        self.assertEqual(s.plan, 'second')

    def test_cannot_read(self):
        unreadable = [f'{BEAR} -> player', f'{BEAR} -> Jace [theirs] id8']
        for labels, state, why in (
            (unreadable, BOARD, 'not an attack on a player or a planeswalker: '),
            (ATTACKS, BOARD.replace(' | them 17 life', ''), "does not show the opponent's life"),
        ):
            p, m = attack(labels)
            on, off = seat(Stand()), seat(Stand(), False)
            on.state = off.state = state
            self.assertEqual(on.decide(p, m), off.decide(p, m))
            self.assertEqual(on.model.asked, off.model.asked)
            self.assertEqual(len(on.log), 1)
            self.assertTrue(on.log[0].startswith('   target first: not asked ('), on.log)
            self.assertIn(why, on.log[0])
            self.assertEqual(on.n['target_first'], dict(attacks=0, walker=0, failed=0))

        with mock.patch.dict(sys.modules, steps=None):
            run = test_bench.run(self, '--target-first')
        self.assertIn('tools/steps.py cannot be loaded', str(run.exit))
        self.assertEqual(run.calls, [])

        # loaded before the first game, and only with the switch
        order = []

        def game():
            order.append('game')
            return test_bench.game()

        with mock.patch.object(play, '_steps', lambda: order.append('loaded')):
            test_bench.run(self, '--target-first', games=[game])
            test_bench.run(self, games=[game])
        self.assertEqual(order, ['loaded', 'game', 'game'])

    def test_refusals(self):
        def model(*a):
            raise AssertionError('a model server was asked')

        for argv, said in (
            (['--plain'], '--target-first needs help, so it cannot be used with --plain.'),
            (
                ['--compare'],
                '--target-first cannot be used with --compare. Play two runs and compare them '
                'with bench.py.',
            ),
            (['--ada', 'ai'], '--target-first needs a model in one of the seats.'),
            (['--ada', 'me'], '--target-first needs a model in one of the seats.'),
        ):
            run = test_bench.run(self, '--target-first', *argv, model=model)
            self.assertEqual(run.exit, said, argv)
            self.assertEqual((run.calls, run.out), ([], ''), argv)

        # a model in either seat is enough, on this computer or a cloud one
        cloud = ['--url', DEAD, '--key-env', 'TEST_KEY_VARIABLE']
        for argv in (
            ['--ada', 'ai', '--ben', 'local'],
            ['--ada', 'cloud:NAME', *cloud],
            ['--ada', 'ai', '--ben', 'cloud:NAME', *cloud],
        ):
            with mock.patch.dict(os.environ, TEST_KEY_VARIABLE='12345678'):
                run = test_bench.run(self, '--target-first', *argv)
            self.assertEqual((run.exit, len(run.calls)), (None, 1), argv)

    def run_games(self, *argv, replies, void=()):
        """play.main() with real games and seats, but no Java and no table. Each seat of a model
        gets one attack a game. replies has, for each model's name, what it says in turn. The games
        whose numbers are in void have no winner."""
        home, engine = test_bench.folder(self), test_bench.folder(self)
        os.mkdir(os.path.join(engine, 'lib'))
        replies = {name: iter(said) for name, said in replies.items()}
        tables = []

        class Model(test_bench.Model):
            def ask(self, messages, temp=0.3):
                return next(replies[self.name])

        class Seat(Table):
            def __init__(self, *a):
                super().__init__(*a)
                self.sent = []

        def popen(cmd, stdin, stdout, stderr):
            stderr.close()
            stdout.write('ready\n')
            stdout.close()
            tables.append(cmd)
            end = 'the table stopped' if len(tables) in void else 'GAME OVER. Winner: Ada on turn 5'
            with open(os.path.join(os.path.dirname(stdout.name), 'result.txt'), 'w') as f:
                f.write(f'seed 1\n{end}\n')
            return types.SimpleNamespace(stdin=io.BytesIO(), poll=lambda: None, kill=lambda: None)

        class Recorder:
            def __init__(self, show, port, admin, out, meta, hide=None):
                self.meta = meta

            def start(self):
                pass

            def say(self, **kw):
                pass

            def finish(self, ended):
                pass

        real = play.one_game

        def one_game(*a):
            # the table writes its result at once, so wait for the seats before it is read
            with mock.patch.object(play.threading, 'Thread', Now):
                return real(*a)

        class Now:
            def __init__(self, target, args, daemon):
                self.target, self.args = target, args

            def start(self):
                self.target(*self.args)

        out = io.StringIO()
        with (
            mock.patch.object(sys, 'argv', ['play.py', test_bench.DECK, test_bench.DECK, *argv]),
            mock.patch.object(play, 'H', home),
            mock.patch.object(play, 'Model', Model),
            mock.patch.object(play, 'Seat', Seat),
            mock.patch.object(play, 'one_game', one_game),
            mock.patch.object(play.runtime, 'ready', lambda: engine),
            mock.patch.object(play.subprocess, 'Popen', popen),
            mock.patch.object(play.viewer, 'Recorder', Recorder),
            mock.patch.object(play.time, 'sleep', lambda s: None),
            mock.patch.dict(os.environ, JAVA='no-such-java'),
            warnings.catch_warnings(),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
        ):
            warnings.simplefilter('ignore', ResourceWarning)
            play.main()
        summaries = []
        for name in sorted(os.listdir(os.path.join(home, 'games'))):
            with open(os.path.join(home, 'games', name, 'summary.json')) as f:
                summaries.append(json.load(f))
        (record,) = test_bench.bench.load(os.path.join(home, 'benchmarks'))
        return record, summaries, out.getvalue()

    def test_record(self):
        saved = ('--save', '--no-view', '--target-first')
        walker, face, nothing = [answer([2]), answer([1])], [answer([1]), answer([])], ['no'] * 3
        # the second game is void, and its attack counts too
        replies = {'stand-in/tiny': walker + nothing + face}
        record, _, out = self.run_games(*saved, '--games', '3', replies=replies, void=(2,))
        (arm,) = record['arms']
        self.assertEqual(arm['void'], 1, out)
        self.assertEqual(arm['target_first'], dict(attacks=3, walker=1, failed=1), out)
        self.assertEqual((arm['decisions'], arm['fallback']), (3, 1))
        self.assertIn(', target first: ', out)

        # the model in Ben's seat
        seats = ('--ada', 'ai', '--ben', 'local')
        replies = {'stand-in/tiny': walker}
        record, _, out = self.run_games(*saved, *seats, replies=replies)
        (arm,) = record['arms']
        self.assertEqual(arm['seat'], 'Ben')
        self.assertEqual(arm['target_first'], dict(attacks=1, walker=1, failed=0), out)

        # a model in both seats: only the reported one counts
        seats = ('--ada', 'local:one', '--ben', 'local:two')
        replies = {'one': face, 'two': walker}
        record, summaries, out = self.run_games(*saved, *seats, replies=replies)
        self.assertEqual(summaries[0]['seats']['Ben']['target_first']['walker'], 1)
        (arm,) = record['arms']
        self.assertEqual(arm['target_first'], dict(attacks=1, walker=0, failed=0), out)

        replies = {'stand-in/tiny': [answer([2])]}
        record, summaries, out = self.run_games('--save', '--no-view', replies=replies)
        self.assertNotIn('target_first', record['arms'][0])
        self.assertNotIn('target_first', summaries[0]['seats']['Ada'])
        self.assertNotIn('target', out)

if __name__ == '__main__':
    unittest.main()
